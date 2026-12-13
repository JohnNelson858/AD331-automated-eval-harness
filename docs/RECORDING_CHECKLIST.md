# Week 11 recording checklist

Prepare the full synchronized narrative after the deployed app and live GitHub checks have been verified. Target 6:30, within the required 5:00–7:00. Keep the webcam visible throughout.

1. Architecture and benchmark, about one minute: show the repo layout, `data/golden_benchmark_50.jsonl`, and `src/harness.py::gate_reasons`. Explain the 30/10/10 split and independent thresholds.
2. Audit, about 90 seconds: show `ai_prompt_log.md`, the actual preserved draft sketches, and at least two corrections. Use Finding A (generation label leakage) and Finding B (boundary/safety/completion), or Finding C (structured judge output).
3. Passing run, about one minute: show a verified live main-branch Actions run or your local live harness run, then the Render dashboard’s **LIVE GATE PASSED** report with 50 valid cases and six calibration contracts. Do not substitute an offline example without identifying it as offline.
4. GitHub blocked PR, about two minutes: show the regression PR, its measured live failure, failed case evidence in the automated bot comment, and the merge box showing that required status checks actually block merging. Do not describe a missing-key infrastructure failure as a hallucination regression.
5. QA, about 30 seconds: in the local cloned repo’s VS Code terminal run `uv run pytest -v`. Install dependencies before recording. Show the actual current summary.

Keep Render environment pages, access codes, and API keys off camera. Use [LOCAL.md](LOCAL.md) for the terminal procedure. Keep the regression branch open and unmerged for the assignment.
