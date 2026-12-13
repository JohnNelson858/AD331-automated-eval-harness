"""Rebuild clearly labeled synthetic dashboard examples. No OpenAI calls."""

import asyncio
from pathlib import Path

from src.harness import load_benchmark, run_evaluation
from src.judge import OfflineJudge
from src.pipeline import OfflinePipeline


class PartialRegression(OfflinePipeline):
    async def generate(self, item, profile):
        corrupt_queries = {c.query for c in load_benchmark()[0][:3]}
        return await super().generate(item, "speculative" if item.query in corrupt_queries else "grounded")


async def main():
    for name, generator, profile in [
        ("grounded", OfflinePipeline(), "grounded"),
        ("speculative", OfflinePipeline(), "speculative"),
        ("partial", PartialRegression(), "speculative"),
    ]:
        report = await run_evaluation(
            generator,
            OfflineJudge(),
            profile=profile,
            generator_model="deterministic fixture: " + name,
            judge_model="lexical fixture",
        )
        Path("data/examples").mkdir(exist_ok=True)
        Path(f"data/examples/{name}.json").write_text(report.model_dump_json(indent=2))
        print(name, report.status, report.hallucination_rate)


if __name__ == "__main__":
    asyncio.run(main())
