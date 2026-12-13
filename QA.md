# Verification record

## Automated Python checks

Executed from the repository root: `uv sync --frozen`, `uv run ruff check .`, and `uv run pytest -q`.

Result: **62 passed**. Ruff passes. No real OpenAI calls or credentials were used in this suite.

Coverage includes the exact hallucination boundary (5% passes, 6% fails), mean faithfulness boundary, independent zero-tolerance safety gate, missing and empty results, real CLI process exit codes, concurrency limits, whole-run deadlines, six authored calibration samples, computed claim scores, rejected fabricated evidence, actual OpenAI SDK request/response parsing through an HTTP mock, generation-label isolation, workflow triggers and least-privilege permissions, action SHA pins, signed sessions, same-origin POST checks, request size limits including chunked bodies, per-session storage isolation, persistent budgets, overlap rejection, and full authenticated API execution.

## Real browser checks

A local Chromium/Playwright smoke test used the running FastAPI service and its actual static interface. Verified:

- Unlocking the workspace and selecting the recorded passing baseline.
- Three labeled offline examples with rates 0%, 6%, and 100%.
- Opening the regression, filtering failed cases, and inspecting the unsupported claim.
- Moving the simulator from 5% (two examples blocked) to 10% (one blocked).
- Running a new evaluation through the UI and receiving a complete saved report.
- Exporting a JSON result.
- A 390-pixel mobile viewport without horizontal page overflow.
- No JavaScript page errors.

The browser check caught a mobile grid minimum-width overflow. The CSS was corrected and the complete smoke test passed on the next run. Desktop and mobile screenshots were visually reviewed during development.

## Evidence boundaries

The offline baseline completes all 50 cases with six passing calibration contracts. The deliberate full regression records unsupported claims and a blocked verdict. The partial fixture records three hallucinating cases out of 50 (6%) for the simulator.

The live generator and judge use real OpenAI calls when configured. Actual live-provider success requires the API key in Render and the GitHub Actions repository secret. Missing keys fail the live CI gate closed. Do not present offline or mocked-provider QA as evidence that a live model evaluation passed.

A required status-check rule is an account setting. Confirm it in GitHub before claiming the PR is unmergeable. The setup instructions identify the exact three checks and the regression PR workflow.

On Render, verify the live grounded baseline and controlled regression before recording. Local pytest and the recording narrative come after this deployment check, matching the requested workflow.
