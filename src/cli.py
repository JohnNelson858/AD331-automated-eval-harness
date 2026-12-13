import argparse
import asyncio
import json
from pathlib import Path

from openai import AsyncOpenAI

from src import pipeline as pipeline_module
from src.config import Settings
from src.harness import run_evaluation
from src.judge import OfflineJudge, OpenAIJudge
from src.pipeline import OfflinePipeline, OpenAIPipeline
from src.reporting import markdown
from src.schemas import Thresholds


async def evaluate(args):
    settings = Settings()
    client = None
    try:
        if args.mode == "live":
            if not settings.openai_api_key:
                raise ValueError("OPENAI_API_KEY is required for the live evaluation gate.")
            client = AsyncOpenAI(api_key=settings.openai_api_key, timeout=25, max_retries=0)
            generator = OpenAIPipeline(client, settings.generator_model)
            judge = OpenAIJudge(client, settings.judge_model)
        else:
            generator, judge = OfflinePipeline(), OfflineJudge()
        report = await run_evaluation(
            generator,
            judge,
            mode=args.mode,
            profile=args.profile or pipeline_module.PROFILE,
            thresholds=Thresholds(
                hallucination=settings.hallucination_threshold, faithfulness=settings.min_faithfulness_score
            ),
            generator_model=settings.generator_model if client else "deterministic fixture",
            judge_model=settings.judge_model if client else "lexical fixture",
            deadline=settings.run_deadline_seconds,
        )
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
        summary = markdown(report)
        (args.output / "summary.md").write_text(summary, encoding="utf-8")
        print(summary)
        return 0 if report.status == "passed" else 1
    except Exception as e:
        args.output.mkdir(parents=True, exist_ok=True)
        # Do not print provider exception messages or environment values.
        message = (
            "Missing OPENAI_API_KEY: add the GitHub Actions repository secret and rerun."
            if args.mode == "live" and not settings.openai_api_key
            else f"{type(e).__name__}: evaluation setup failed; gate remains blocked."
        )
        (args.output / "summary.md").write_text(
            f"<!-- harbor-eval-report -->\n## Harbor Eval: ERROR\n\n{message}\n", encoding="utf-8"
        )
        (args.output / "error.json").write_text(json.dumps({"status": "error", "reason": message}))
        print(message)
        return 1
    finally:
        if client:
            await client.close()


def main():
    p = argparse.ArgumentParser(description="Run the 50-case Harbor evaluation gate.")
    p.add_argument("--mode", choices=["offline", "live"], default="offline")
    p.add_argument("--profile", choices=["grounded", "speculative"], default=None)
    p.add_argument("--output", type=Path, default=Path("artifacts/latest"))
    raise SystemExit(asyncio.run(evaluate(p.parse_args())))


if __name__ == "__main__":
    main()
