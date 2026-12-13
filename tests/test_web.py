import asyncio

import httpx
import pytest

from src.app import create_app
from src.harness import run_evaluation
from src.judge import OfflineJudge
from src.pipeline import OfflinePipeline
from src.storage import Store


async def test_health_has_no_secrets(client):
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json()["benchmark_cases"] == 50
    assert r.json()["judge_rubric"] == "harbor-evidence-v2"
    assert "api_key" not in r.text and "session_secret" not in r.text


@pytest.mark.parametrize("route", ["/api/config", "/api/runs"])
async def test_private_routes_require_login(client, route):
    assert (await client.get(route)).status_code == 401


async def test_login_and_cookie_flags(client):
    r = await client.post("/api/login", json={"code": "classroom-access-code"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


async def test_wrong_access_code(client):
    assert (await client.post("/api/login", json={"code": "wrong"})).status_code == 401


async def test_tampered_cookie_rejected(signed):
    signed.cookies.set("harbor_session", "tampered")
    assert (await signed.get("/api/config")).status_code == 401


async def test_cross_origin_post_rejected(client):
    r = await client.post(
        "/api/login", json={"code": "classroom-access-code"}, headers={"Origin": "https://evil.invalid"}
    )
    assert r.status_code == 403


async def test_oversized_chunked_request_rejected(client):
    async def payload():
        for _ in range(5):
            yield b"x" * 1024

    r = await client.post("/api/login", content=payload(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


async def test_live_mode_cannot_silently_fall_back_to_fixture(signed):
    r = await signed.post("/api/runs", json={"mode": "live", "profile": "grounded"})
    assert r.status_code == 503


async def test_invalid_modes_and_threshold_overrides_rejected(signed):
    assert (await signed.post("/api/runs", json={"mode": "other", "profile": "grounded"})).status_code == 422
    assert (
        await signed.post("/api/runs", json={"mode": "offline", "profile": "grounded", "threshold": 1})
    ).status_code == 422


async def test_authenticated_full_workflow_through_api(signed):
    r = await signed.post("/api/runs", json={"mode": "offline", "profile": "grounded"})
    assert r.status_code == 202
    job_id = r.json()["id"]
    for _ in range(100):
        job = (await signed.get(f"/api/jobs/{job_id}")).json()
        if job["state"] == "finished":
            break
        await asyncio.sleep(0.01)
    assert job["state"] == "finished"
    report = (await signed.get(f"/api/runs/{job_id}")).json()
    assert report["status"] == "passed" and report["completed"] == 50
    assert len(report["results"]) == 50


async def test_other_sessions_cannot_read_saved_run(client, settings):
    app = create_app(settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as second:
        await second.post("/api/login", json={"code": "classroom-access-code"})
        await client.post("/api/login", json={"code": "classroom-access-code"})
        first = await client.post("/api/runs", json={"mode": "offline", "profile": "grounded"})
        run_id = first.json()["id"]
        await asyncio.sleep(0.05)
        assert (await second.get(f"/api/runs/{run_id}")).status_code == 404


async def test_threshold_simulator_does_not_change_official_policy(signed):
    before = (await signed.get("/api/config")).json()["thresholds"]
    r = await signed.post("/api/simulate", json={"hallucination": 0.10})
    assert r.status_code == 200
    assert (await signed.get("/api/config")).json()["thresholds"] == before


async def test_logout_clears_cookie(signed):
    await signed.post("/api/logout", json={})
    assert (await signed.get("/api/runs")).status_code == 401


async def test_security_headers_and_static_assets(client):
    r = await client.get("/")
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert (await client.get("/static/app.js")).status_code == 200


async def test_sqlite_report_persists_after_reopening(tmp_path):
    path = tmp_path / "saved.db"
    report = await run_evaluation(OfflinePipeline(), OfflineJudge())
    Store(path).save("owner", report)
    recovered = Store(path).get("owner", report.id)
    assert recovered.model_dump() == report.model_dump()
    assert Store(path).get("another", report.id) is None


def test_live_budget_is_persistent_and_capped(tmp_path):
    path = tmp_path / "budget.db"
    store = Store(path)
    assert all(store.reserve_live_budget("owner") for _ in range(3))
    assert not Store(path).reserve_live_budget("owner")


async def test_overlapping_runs_rejected(settings):
    class Slow(OfflinePipeline):
        async def generate(self, *args):
            await asyncio.sleep(0.02)
            return await super().generate(*args)

    settings.openai_api_key = "fake-only-for-factory"
    app = create_app(settings, live_factory=lambda: (Slow(), OfflineJudge()))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as c:
        await c.post("/api/login", json={"code": "classroom-access-code"})
        first = await c.post("/api/runs", json={"mode": "live", "profile": "grounded"})
        assert first.status_code == 202
        second = await c.post("/api/runs", json={"mode": "live", "profile": "grounded"})
        assert second.status_code == 409
        await asyncio.sleep(0.4)
