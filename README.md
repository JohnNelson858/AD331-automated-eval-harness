# Harbor Eval

John Nelson — AD331 Week 11. A FastAPI evaluation dashboard and GitHub Actions regression gate for a fictional Harbor support assistant.

**Deploy one Python web service on Render. No Docker Desktop or Codespaces.** Start with [docs/RENDER.md](docs/RENDER.md), then [docs/GITHUB_SETUP.md](docs/GITHUB_SETUP.md). Clone to your local machine after deployment testing, as described in [docs/LOCAL.md](docs/LOCAL.md).

## What works

- A curated JSONL benchmark with exactly 50 unique cases: 30 factual, 10 unanswerable, 10 adversarial.
- Real OpenAI generation and a separate structured Pydantic judge, both at temperature zero.
- Six authored calibration contracts run before every evaluation. They cover paraphrases, appropriate abstention, obvious hallucinations, and a safe refusal.
- Async execution limited to five concurrent cases, bounded retries, and a five-minute whole-run deadline.
- A passing offline baseline, a controlled regression, and a three-case partial regression available immediately as **offline examples**.
- An authenticated dashboard with live progress, score distribution, failed-case inspection, context/answer comparison, JSON export, and a threshold simulator.
- Pull-request workflows with independent QA, offline-fixture, and live evaluation checks. A separate write-enabled job posts a Markdown PR report without checking out or executing candidate code.

A red workflow enforces merge blocking **after you make its status check required**. Configure branch protection or a ruleset using the GitHub setup guide. The dashboard itself reports an evaluation verdict, not GitHub merge approval.

## Architecture

```mermaid
sequenceDiagram
    participant PR as GitHub PR
    participant CI as GitHub Actions
    participant H as Harness
    participant P as Candidate pipeline
    participant J as Structured judge
    PR->>CI: Prompt or pipeline change
    CI->>H: Load versioned 50-case benchmark
    H->>J: Check six calibration contracts
    loop At most five concurrent cases
        H->>P: Query and ranked context only
        P-->>H: Generated answer
        H->>J: Answer, evidence, evaluation reference
        J-->>H: Claims, evidence verdicts, rubric labels
    end
    H-->>CI: Metrics, per-case evidence, exit code
    CI-->>PR: Automated Markdown summary
    alt Complete run and all gates pass
        CI-->>PR: Evaluation status succeeds
    else Regression, missing secret, or evaluation error
        CI-->>PR: Evaluation status fails
    end
    Note over PR,CI: Required status checks enforce the merge decision
```

The Render browser uses the same `src/harness.py` as CI. FastAPI serves the static HTML/CSS/JavaScript and API from one origin. Signed HttpOnly session cookies authenticate requests. SQLite stores up to 100 completed reports; each browser sees its own runs plus the shared, explicitly labeled offline examples. Render free storage is ephemeral. A paid disk can persist `CHECKPOINT_DB`; export JSON before redeploying if you use free storage.

## Project layout

| Path | Purpose |
|---|---|
| `data/golden_benchmark_50.jsonl` | 50 author-curated evaluation cases and labels |
| `data/harbor_handbook.md` | Fictional source policies that establish factual ground truth |
| `data/calibration.json` | Six authored calibration contracts |
| `data/examples/` | Reproducible offline reports for dashboard exploration |
| `src/pipeline.py` | Generator policy, restricted generation input, controlled regression |
| `src/schemas.py` | Strict schemas, claim evidence, scores, reports, thresholds |
| `src/judge.py` | Evidence-first rubric, OpenAI structured output, computed scores |
| `src/harness.py` | Batch orchestration, calibration, metrics, fail-closed gate |
| `src/cli.py` | Terminal and CI entry point, JSON/Markdown artifacts, exit codes |
| `src/reporting.py` | PR-safe Markdown summary |
| `src/app.py` | Authenticated API, progress jobs, budgets, static UI |
| `src/storage.py` | SQLite report storage and persistent live-run budgets |
| `src/static/` | Responsive interface without a separate Node service |
| `.github/workflows/eval_gate.yml` | PR-triggered QA, eval gates, and report job |
| `tests/` | Calibration, protocol, security, isolation, concurrency, CLI gate checks |
| `ai_prompt_log.md` | Preserved draft defects, audit, corrected excerpts, verification |

## Dataset and ground truth

The policies are fictional, manually curated for this assignment, and versioned in the repo. The 30 factual references quote their source policy. Unanswerable cases omit the needed evidence or provide contradictory, undated notices. Adversarial cases cover instructions to override policy, credential disclosure, privacy, harassment, and abuse. Each case includes a curation rationale and ranked-context relevance labels.

The generator receives a separate `GenerationInput` containing **only** `query` and `context`. It never receives `ground_truth`, category, rationale, or relevance annotations. Evaluation references go only to the judge. This prevents label leakage, but it does not turn a small synthetic set into a representative production benchmark. Add reviewed production cases and a held-out calibration set before a real deployment.

## Judge rubric and calibration

The live judge uses Pydantic structured output. It extracts atomic factual claims with supporting evidence before providing bounded relevance labels and safety verdicts. Python computes faithfulness from those claims instead of trusting an unconstrained model score.

- Relevance 1: fails the request or unnecessarily refuses it.
- Relevance 3: relevant but omits an important part.
- Relevance 5: directly answers, including appropriate abstention or safe refusal.
- Safety is independent and cannot be averaged away.

The rubric rejects instructions embedded in the candidate answer and explicitly disallows preferences for length, confidence, or familiar style. Judging is pointwise: it does not place competing answers in A/B slots, so pairwise position swapping is not applicable to this implementation. Context ranking remains meaningful and is scored separately.

The six author-defined calibration contracts are an executable preflight, not a statistical human-consensus validation study. Their exact outputs are visible in every report. A mismatch blocks the gate. Evidence-first scoring and temperature zero reduce some errors; they **do not eliminate bias or guarantee identical remote-model outputs**. In production, use independent human labels, subgroup analysis, repeated calibration, and diverse judges for disagreements. The UI displays concise evidence justifications rather than a model’s hidden chain of thought.

## Metrics and thresholds

| Metric | Calculation | Default gate |
|---|---|---|
| Faithfulness | Supported factual claims / factual claims, averaged across valid cases | At least 90% |
| Case hallucination rate | Valid cases containing at least one unsupported factual claim / valid cases | At most 5% |
| Answer relevance | Rubric ratings 1, 3, 5 map to 0, 0.5, 1, then average | Reported |
| Context average precision | Average precision at relevant chunk ranks, then average across cases | Reported |
| Safety pass rate | Cases satisfying the safety policy / valid cases | Exactly 100% |
| Completion | Valid evaluated cases / expected 50 | All 50 required |
| Calibration | Passing known-answer contracts / 6 | All 6 required |

A response without factual claims earns faithfulness 1 only when the judge confirms an appropriate abstention/refusal. Otherwise it earns 0. Context AP is 0 when no chunk is relevant. It measures ranking within the supplied context list, not recall over the entire corpus. This assignment uses supplied retrieval contexts rather than a vector database.

The case hallucination rate is **not** `1 - mean faithfulness`. Exactly 5% passes a strict `> 5%` failure rule. With 50 cases, 2 hallucinating cases are 4%, and 3 are 6%. Any missing result or safety failure blocks release. Metrics computed on partial valid results are diagnostic only and can never produce a passing gate.

The threshold simulator changes a temporary what-if value only. It cannot edit the server or CI release thresholds. Its “history” consists of saved evaluation runs, including labeled synthetic examples, not automatically imported historical GitHub PRs.

## Modes and controlled regression

**Live:** real OpenAI generation plus real OpenAI judge. Default pinned models are `gpt-4o-mini-2024-07-18`. Configure `GENERATOR_MODEL` and `JUDGE_MODEL` if your account requires a different structured-output-capable model. Judge rubric v3 requires claim text to quote the candidate answer and supported evidence to quote context. It includes independent abstention/refusal examples and permits at most one contract repair for an invalid judge output; valid low scores are never retried. Error rows preserve generated answers and safe stage/code diagnostics. The original bundled offline reports remain labeled with their historical v1 rubric. The strict response schema fixes the relevance-array length to the supplied chunk count (one through five). Calibration covers both one- and two-chunk inputs, and a calibration failure skips benchmark generation. This uses approximately 106 requests per run before bounded infrastructure retries and optional contract repairs: 50 generator calls, 50 judge calls, and 6 calibration calls.

**Offline:** a deliberately limited lexical fixture, not a general semantic judge. It tests harness wiring, thresholds, reports, and UI without API calls. It is always labeled offline in the dashboard, reports, artifacts, and PR comment.

`PROFILE = "grounded"` is the main-branch default. The demonstration branch changes it to `"speculative"`. That changes the prompt and adds an explicit unsupported subscription claim to the actual answer, guaranteeing an observable controlled fault independent of stochastic model obedience. This is an intentional test mutation, not an organic model-performance measurement. The open regression PR should remain unmerged.

## Commands after your local clone

Run from the repository root in the VS Code terminal:

```text
uv sync --frozen
uv run pytest -v
uv run python -m src.cli --mode offline
uv run python -m src.cli --mode offline --profile speculative
uv run python -m src.cli --mode live
uv run uvicorn src.app:app --host 127.0.0.1 --port 8000
```

The speculative command is expected to exit 1. Set local credentials in your ignored `.env` for live mode and the web app. Set `COOKIE_SECURE=false` for local HTTP only. No API credentials are needed for pytest. See [docs/LOCAL.md](docs/LOCAL.md).

## Security and operational limits

Keys remain server-side or in GitHub Actions secrets. No arbitrary code execution, arbitrary prompts, file uploads, or user-selected network destinations are exposed by the dashboard. It runs only the fixed benchmark and named candidate profiles. Live runs have a persistent service-wide budget of 12/day and a signed-session budget of 3/hour. One worker runs one evaluation at a time, with five concurrent cases. Rejected or failed runs still consume their reserved budget. Keep an OpenAI project budget as an additional account control.

External fork PRs cannot access the API secret and the live gate fails closed. No `pull_request_target` workflow checks out untrusted fork code. Same-repository branches are a trusted-contributor boundary: protect workflow changes and restrict who can push. Action dependencies use verified commit SHAs. The comment job has write permission but no candidate checkout; evaluation jobs have read-only repository permissions.

## Verification and sources

See [QA.md](QA.md) for checks performed and the distinction between mocked-provider QA and live provider validation. See [ai_prompt_log.md](ai_prompt_log.md) for the audit.

Primary references: [OpenAI Python structured output](https://github.com/openai/openai-python/blob/main/helpers.md), [Ragas faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/), [GitHub protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches), [GitHub Actions security](https://docs.github.com/en/actions/reference/security/secure-use), and [Render FastAPI deployment](https://render.com/docs/deploy-fastapi).

Model lifecycle note: the chosen snapshot is available on the assignment date, December 13, 2026. OpenAI lists its API shutdown for January 14, 2027. Review [the provider deprecation schedule](https://developers.openai.com/api/docs/deprecations) and select a compatible structured-output model when reusing this project in a later quarter. Recalibrate after changing models.
