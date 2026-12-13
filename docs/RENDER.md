# Deploy Harbor Eval to Render

Deploy this repo as **one Python Web Service**. No Docker Desktop, Codespaces, or local installation is required for deployment.

1. In Render choose **New → Web Service**, then connect `JohnNelson858/AD331-automated-eval-harness`.
2. Use the settings below. Keep Root Directory blank.

| Setting | Value |
|---|---|
| Branch | `main` |
| Language / Runtime | Python 3 |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn src.app:app --host 0.0.0.0 --port $PORT --workers 1` |
| Health check path | `/api/health` |
| Auto-deploy | On Commit |

The repo’s `.python-version` pins Python 3.11. Remove a conflicting pre-existing `PYTHON_VERSION` environment variable. Render supports a major/minor version in `.python-version` and selects the corresponding patch release.

3. Add these environment variables in Render. Use **Environment Variables**, not a secret file.

| Variable | Value to enter |
|---|---|
| `OPENAI_API_KEY` | Your OpenAI API project key, for live generation and judging |
| `APP_ACCESS_CODE` | A new private access code at least 12 characters long |
| `SESSION_SECRET` | A different random secret at least 32 characters long |
| `COOKIE_SECURE` | `true` |
| `CHECKPOINT_DB` | `data/runs.db` |

Optional model overrides: `GENERATOR_MODEL` and `JUDGE_MODEL`. Defaults are `gpt-4o-mini-2024-07-18`. Keep the default threshold settings: hallucination 0.05, faithfulness 0.90, safety 1.00. Do not enter placeholders as real keys. Keep keys and environment pages off your recording.

4. Deploy. Open your Render service URL, such as `https://your-service-name.onrender.com`. The root URL is the frontend and backend in this single-service design.
5. To check health, append `/api/health` to **your actual URL**. For example, if your Render URL is `https://harbor-example.onrender.com`, open `https://harbor-example.onrender.com/api/health`. That example hostname is not your deployment.
6. Expect `status: ok`, `benchmark_cases: 50`, `live_available: true`, and `judge_rubric: harbor-evidence-v3`. The rubric value confirms the current correction is deployed. If status says `setup_required`, check the access code and session secret. If live_available is false, check the API key.
7. Enter your access code. Three bundled **offline** examples are immediately visible. They do not mean live mode is broken.
8. Select **Live OpenAI generator + judge**, select **Grounded baseline**, and click **Run evaluation**. Allow up to five minutes. Calibration runs first; if it fails, benchmark generation is skipped and the report explains the block. Confirm the completed result says **LIVE GATE PASSED**, 50/50 valid, and 6/6 calibration. If it blocks, inspect the exact case evidence before recording.
9. Run the **Speculative regression — controlled fault** candidate. Expect a blocked verdict and unsupported subscription claims. Inspect a failed case. Move the threshold simulator from 5% to 10%; the bundled 6% partial regression changes its what-if result without altering the official policy.
10. Export useful run JSON before redeploying. Free Render storage is ephemeral. For durable history, attach a persistent disk and set `CHECKPOINT_DB` to a file under its mount path. Keep one worker.

Finish GitHub setup separately in [GITHUB_SETUP.md](GITHUB_SETUP.md): Render environment variables do not automatically become GitHub Actions secrets.
