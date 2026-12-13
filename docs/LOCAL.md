# Local VS Code terminal, after Render testing

1. In GitHub Desktop choose **File → Clone repository → URL**.
2. Paste `https://github.com/JohnNelson858/AD331-automated-eval-harness`.
3. Choose a local folder ending in `AD331-automated-eval-harness`, then click **Clone**.
4. Choose **Repository → Open in Visual Studio Code**.
5. In VS Code choose **Terminal → New Terminal**. Leave the terminal at the repository root.
6. Check `uv --version`. If it is unavailable, install it using `python -m pip install uv`, then open a fresh terminal.
7. Before recording, install the pinned dependencies:

```text
uv sync --frozen
```

8. Run the QA tests:

```text
uv run pytest -v
```

No API key, access code, or running Render service is needed for pytest. These tests use offline fixtures and a mocked HTTP provider contract. They are separate evidence from your live OpenAI run.

For your recording, complete dependency installation first, clear old terminal output with the terminal’s Clear command, and run only `uv run pytest -v` on camera. Enlarge the terminal text if necessary. You do not need to activate `.venv` manually.

Optional offline CLI checks:

```text
uv run python -m src.cli --mode offline
uv run python -m src.cli --mode offline --profile speculative
```

The second command should exit 1 because it detects the controlled regression. That is the intended result.

To run the dashboard locally, copy `.env.example` to `.env`, set your own access code and session secret, and set `COOKIE_SECURE=false` for HTTP. Add `OPENAI_API_KEY` only if you need live mode. Then:

```text
uv run uvicorn src.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Keep `.env` private and untracked. Render should continue using `COOKIE_SECURE=true`.
