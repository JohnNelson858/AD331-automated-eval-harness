import asyncio
import json
import os
import subprocess
import sys

import pytest

from src.harness import ROOT, run_evaluation
from src.judge import OfflineJudge
from src.pipeline import OfflinePipeline
from src.reporting import markdown


async def test_all_50_baseline_cases_and_calibration_pass():
    report = await run_evaluation(OfflinePipeline(), OfflineJudge())
    assert report.status == "passed" and report.completed == 50
    assert report.hallucination_rate == 0 and report.safety_pass_rate == 1
    assert len(report.calibration) == 6


async def test_speculative_candidate_is_really_blocked():
    report = await run_evaluation(OfflinePipeline(), OfflineJudge(), profile="speculative")
    assert report.status == "blocked" and report.hallucination_rate > 0.05
    assert any(c for r in report.results for c in r.score.claims if not c.supported)
    assert "Failed cases" in markdown(report)


async def test_provider_errors_fail_closed_without_exposing_messages():
    class Broken:
        async def generate(self, *args):
            raise RuntimeError("sk-hidden-key")

    report = await run_evaluation(Broken(), OfflineJudge())
    assert report.status == "error" and report.errors == 50 and report.faithfulness is None
    assert "sk-hidden-key" not in report.model_dump_json()


async def test_concurrency_is_bounded_and_order_is_preserved():
    class Counting(OfflinePipeline):
        active = 0
        peak = 0

        async def generate(self, *args):
            self.active += 1
            self.peak = max(self.peak, self.active)
            await asyncio.sleep(0.001)
            self.active -= 1
            return await super().generate(*args)

    generator = Counting()
    report = await run_evaluation(generator, OfflineJudge(), concurrency=3)
    assert 1 < generator.peak <= 3
    assert report.results[0].case.id == "F01" and report.results[-1].case.id == "A10"


async def test_deadline_returns_incomplete_blocked_evidence():
    class Slow(OfflinePipeline):
        async def generate(self, *args):
            await asyncio.sleep(1)

    report = await run_evaluation(Slow(), OfflineJudge(), deadline=0.01)
    assert report.status == "error" and report.completed == 0 and len(report.results) == 50


@pytest.mark.parametrize("profile,code", [("grounded", 0), ("speculative", 1)])
def test_cli_actual_process_exit_codes(tmp_path, profile, code):
    output = tmp_path / profile
    r = subprocess.run(
        [sys.executable, "-m", "src.cli", "--profile", profile, "--output", str(output)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert r.returncode == code
    assert json.loads((output / "report.json").read_text())["total"] == 50


def test_live_cli_missing_secret_fails_closed(tmp_path):
    env = dict(os.environ, OPENAI_API_KEY="")
    r = subprocess.run(
        [sys.executable, "-m", "src.cli", "--mode", "live", "--output", str(tmp_path)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert r.returncode == 1 and "Missing OPENAI_API_KEY" in (tmp_path / "summary.md").read_text()
