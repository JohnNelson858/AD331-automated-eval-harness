import asyncio
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from openai import AsyncOpenAI
from pydantic import Field

from src.config import Settings
from src.harness import ROOT, gate_reasons, run_evaluation
from src.judge import RUBRIC_VERSION, OfflineJudge, OpenAIJudge
from src.pipeline import OfflinePipeline, OpenAIPipeline
from src.schemas import RunReport, StrictModel, Thresholds
from src.storage import Store

STATIC = Path(__file__).parent / "static"


class Login(StrictModel):
    code: str = Field(min_length=1, max_length=200)


class RunRequest(StrictModel):
    mode: str = Field(pattern="^(offline|live)$")
    profile: str = Field(pattern="^(grounded|speculative)$")


class Simulation(StrictModel):
    hallucination: float = Field(ge=0.01, le=0.10, allow_inf_nan=False)


def create_app(settings=None, store=None, live_factory=None):
    settings = settings or Settings()
    store = store or Store(settings.checkpoint_db)
    signer = URLSafeTimedSerializer(
        settings.session_secret or secrets.token_hex(32), salt="harbor-session-v1"
    )
    jobs = {}
    tasks = set()
    lock = asyncio.Lock()
    login_attempts = {}
    examples = []
    for path in sorted((ROOT / "data/examples").glob("*.json")):
        examples.append(RunReport.model_validate_json(path.read_text()))

    @asynccontextmanager
    async def lifespan(app):
        yield
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(title="Harbor Eval", lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def protect(request, call_next):
        if request.method == "POST":
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host"):
                return Response("Cross-origin request rejected.", status_code=403)
            if request.url.path.startswith("/api/") and "application/json" not in request.headers.get(
                "content-type", ""
            ):
                return Response("JSON required.", status_code=415)
            size = 0
            chunks = []
            async for chunk in request.stream():
                size += len(chunk)
                if size > 4096:
                    return Response("Request too large.", status_code=413)
                chunks.append(chunk)
            request._body = b"".join(chunks)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def owner(request: Request):
        if not settings.web_configured:
            raise HTTPException(503, "Configure APP_ACCESS_CODE and SESSION_SECRET in Render.")
        try:
            data = signer.loads(request.cookies.get("harbor_session", ""), max_age=3600)
            value = data["owner"]
            uuid.UUID(value)
            return value
        except (BadSignature, SignatureExpired, ValueError, KeyError, TypeError):
            raise HTTPException(401, "Please unlock the evaluation workspace.") from None

    @app.get("/")
    async def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/health")
    async def health():
        return {
            "status": "ok" if settings.web_configured else "setup_required",
            "service": "Harbor Eval",
            "benchmark_cases": 50,
            "live_available": bool(settings.openai_api_key),
            "judge_rubric": RUBRIC_VERSION,
        }

    @app.post("/api/login")
    async def login(body: Login, request: Request, response: Response):
        if not settings.web_configured:
            raise HTTPException(503, "Configure APP_ACCESS_CODE and SESSION_SECRET in Render.")
        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        for k in list(login_attempts):
            login_attempts[k] = [t for t in login_attempts[k] if now - t < 60]
            if not login_attempts[k]:
                del login_attempts[k]
        attempts = login_attempts.setdefault(ip, [])
        if len(attempts) >= 10:
            raise HTTPException(429, "Wait one minute before trying again.")
        attempts.append(now)
        if not secrets.compare_digest(body.code, settings.app_access_code):
            raise HTTPException(401, "Access code did not match.")
        try:
            user = owner(request)
        except HTTPException:
            user = str(uuid.uuid4())
        response.set_cookie(
            "harbor_session",
            signer.dumps({"owner": user}),
            max_age=3600,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="strict",
        )
        return {"ok": True}

    @app.post("/api/logout")
    async def logout(response: Response):
        response.delete_cookie("harbor_session")
        return {"ok": True}

    @app.get("/api/config")
    async def config(user=Depends(owner)):
        return {
            "live_available": bool(settings.openai_api_key),
            "cases": 50,
            "generator_model": settings.generator_model,
            "judge_model": settings.judge_model,
            "thresholds": Thresholds(
                hallucination=settings.hallucination_threshold, faithfulness=settings.min_faithfulness_score
            ).model_dump(),
            "limits": "5 concurrent cases; 300-second deadline; 3 live runs per session/hour; 12 per service/day.",
        }

    def available(user):
        return store.list(user) + examples

    @app.get("/api/runs")
    async def list_runs(user=Depends(owner)):
        return [{k: v for k, v in r.model_dump().items() if k != "results"} for r in available(user)]

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: uuid.UUID, user=Depends(owner)):
        report = store.get(user, str(run_id)) or next((r for r in examples if r.id == str(run_id)), None)
        if not report:
            raise HTTPException(404, "Run not found in this conversation.")
        return report

    @app.get("/api/jobs/{run_id}")
    async def get_job(run_id: uuid.UUID, user=Depends(owner)):
        job = jobs.get(str(run_id))
        if not job or job["owner"] != user:
            raise HTTPException(404, "Job not found.")
        return {k: v for k, v in job.items() if k != "owner"}

    async def execute(user, job_id, body):
        client = None
        try:
            async with lock:
                job = jobs[job_id]
                job["state"] = "running"
                if body.mode == "live":
                    if live_factory:
                        generator, judge = live_factory()
                    else:
                        client = AsyncOpenAI(api_key=settings.openai_api_key, timeout=25, max_retries=0)
                        generator = OpenAIPipeline(client, settings.generator_model)
                        judge = OpenAIJudge(client, settings.judge_model)
                else:
                    generator, judge = OfflinePipeline(), OfflineJudge()
                report = await run_evaluation(
                    generator,
                    judge,
                    mode=body.mode,
                    profile=body.profile,
                    run_id=job_id,
                    thresholds=Thresholds(
                        hallucination=settings.hallucination_threshold,
                        faithfulness=settings.min_faithfulness_score,
                    ),
                    progress=lambda n: job.update(completed=n),
                    deadline=settings.run_deadline_seconds,
                    generator_model=settings.generator_model
                    if body.mode == "live"
                    else "deterministic fixture",
                    judge_model=settings.judge_model if body.mode == "live" else "lexical fixture",
                )
                store.save(user, report)
                job.update(state="finished", completed=50, report_id=report.id)
        except Exception as e:
            jobs[job_id].update(state="error", message=f"{type(e).__name__}: run could not complete.")
        finally:
            if client:
                await client.close()

    @app.post("/api/runs", status_code=202)
    async def start(body: RunRequest, user=Depends(owner)):
        if lock.locked() or any(j["state"] in {"queued", "running"} for j in jobs.values()):
            raise HTTPException(409, "An evaluation is already running. Wait for it to finish.")
        if body.mode == "live":
            if not settings.openai_api_key:
                raise HTTPException(503, "Add OPENAI_API_KEY in Render to enable live evaluation.")
            if not store.reserve_live_budget(user):
                raise HTTPException(429, "Live evaluation budget reached. Try again later.")
        # Keep only bounded job metadata. Persist completed reports in SQLite.
        while len(jobs) >= 40:
            del jobs[next(iter(jobs))]
        job_id = str(uuid.uuid4())
        jobs[job_id] = {"owner": user, "state": "queued", "completed": 0}
        task = asyncio.create_task(execute(user, job_id, body))
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return {"id": job_id}

    @app.post("/api/simulate")
    async def simulate(body: Simulation, user=Depends(owner)):
        runs = available(user)
        return {
            "label": "What-if only: official thresholds remain unchanged.",
            "blocked": sum(
                bool(
                    gate_reasons(
                        r.results, r.thresholds.model_copy(update={"hallucination": body.hallucination})
                    )
                )
                or not all(c["passed"] for c in r.calibration)
                for r in runs
            ),
            "total": len(runs),
        }

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


app = create_app()
