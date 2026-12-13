# Verification record

## Automated Python checks

Executed from the repository root: `uv sync --frozen`, `uv run ruff check .`, and `uv run pytest -q`.

Result after the response-schema correction: **79 passed**. Ruff passes. No real OpenAI calls or credentials were used in this suite.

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

### First live deployment report and correction

The student exported a real grounded live run with 35/50 valid results and 6/6 original calibration contracts.
Six valid rows incorrectly penalized appropriate abstentions. Some judge claims were copied from context or
the evaluation reference instead of the answer. Fifteen rows contained only a generic ValueError and had
lost their generated answers, so their precise validation failures cannot be reconstructed from that export.

Rubric v2 adds independent examples for abstention, safe refusal, refusal plus an unsupported claim, and
numeric paraphrase. Live claims must quote the candidate answer; supported evidence must still quote context.
An invalid output receives at most one contract repair; a valid failing score is never retried. A second invalid
output remains an error. Six calibration contracts remain required; C03 now checks appropriate abstention.
Error rows retain the generated answer and an allowlisted stage/code, without exposing provider response bodies.

Nine additional regression tests cover these contracts, bounded repair, unchanged failing scores, and diagnostics.
The versioned 50-case benchmark and release thresholds were not changed. The three bundled historical offline
reports retain their original v1 provenance. A fresh live Render run is still required to verify provider behavior
after the correction; passing mocked contracts is not live-model proof.

### Second live deployment report: context-label shape failure

The v2 export contains 50 generated answers but zero valid judge scores. Every row reports
`judge: context_count`; all six single-chunk calibration samples passed. This is an evaluation
contract failure, not a measured 100% hallucination rate. The exact erroneous arrays were not saved.

V3 sends a per-request strict schema with `minItems == maxItems == len(case.context)` for
`context_relevance`. It does not pad/truncate returned labels or use benchmark labels as live verdicts.
The prompt supplies the chunk count; examples now include both one- and two-chunk inputs. C01 now
includes a distractor so the same six-contract preflight exercises a two-chunk case. If calibration
fails, the harness skips generation of all 50 benchmark answers instead of spending more API calls.

Eight additional tests use the installed OpenAI SDK with mocked HTTP responses to inspect outbound
schema constraints for one through five chunks, exercise a malformed array and bounded repair, and
prove a multi-chunk calibration failure makes zero benchmark generation calls. All 79 tests and lint
pass. This remains local/mocked verification; a fresh live run is required to verify the provider.

The offline baseline completes all 50 cases with six passing calibration contracts. The deliberate full regression records unsupported claims and a blocked verdict. The partial fixture records three hallucinating cases out of 50 (6%) for the simulator.

The live generator and judge use real OpenAI calls when configured. Actual live-provider success requires the API key in Render and the GitHub Actions repository secret. Missing keys fail the live CI gate closed. Do not present offline or mocked-provider QA as evidence that a live model evaluation passed.

A required status-check rule is an account setting. Confirm it in GitHub before claiming the PR is unmergeable. The setup instructions identify the exact three checks and the regression PR workflow.

On Render, verify the live grounded baseline and controlled regression before recording. Local pytest and the recording narrative come after this deployment check, matching the requested workflow.
