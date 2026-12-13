# Enable the live GitHub gate and merge protection

The workflows, offline regression check, and PR report are supplied in the repo. Complete these account settings once.

## 1. Add the OpenAI secret

1. Open this repository on GitHub.
2. Choose **Settings → Secrets and variables → Actions**.
3. Under Repository secrets click **New repository secret**.
4. Name it **OPENAI_API_KEY** and paste your OpenAI API key as its value.
5. Save. This is separate from adding the same key in Render. Do not put the key in a file or PR comment.
6. Open **Actions → Evaluation gate**. Open the most recent main-branch run and choose **Re-run all jobs**. Alternatively use **Run workflow → main**.

Before this secret exists, **Live evaluation gate** intentionally fails with “Missing OPENAI_API_KEY”. That is an infrastructure block, not a measured hallucination regression. QA and the offline gate can still pass.

After setup, verify the main run has green **QA tests**, **Offline fixture gate**, and **Live evaluation gate** checks. A live run makes approximately 106 model requests before retries. Review your provider project usage and budget.

## 2. Require the checks before merging

1. In the repository choose **Settings → Branches**.
2. Under classic branch protection choose **Add branch protection rule**.
3. Enter **main** for Branch name pattern.
4. Enable **Require a pull request before merging**.
5. Enable **Require status checks to pass before merging**. Search for and add:
   - **QA tests**
   - **Offline fixture gate**
   - **Live evaluation gate**
6. Enable **Require branches to be up to date before merging**.
7. Enable **Do not allow bypassing the above settings** if you want the same rule to apply to your administrator account for the recording.
8. Save the rule. If GitHub presents Rulesets instead, create an active branch ruleset targeting `main` with the equivalent required status checks and no bypass for the demonstration.

Run the workflow once before selecting check names so GitHub can discover them. The reporting job is informational and does not override a failed evaluation.

## 3. Confirm the controlled regression PR

The prepared branch `feature/prompt-update` changes `PROFILE` in `src/pipeline.py` from grounded to speculative. It changes the generation prompt and appends a known unsupported claim to real candidate answers. The UI and report call this a controlled fault.

1. Open the repository’s **Pull requests** tab and the regression demonstration PR.
2. After adding the API secret, rerun its **Evaluation gate** workflow.
3. Confirm QA passes, the offline gate fails on unsupported claims, and the live gate fails for measured hallucination/safety reasons rather than missing credentials.
4. Read the bot’s **Evaluation evidence** comment. Its offline and live sections are separately labeled. Open the run’s JSON artifacts for complete case evidence.
5. Confirm the merge box says required checks failed and merging is blocked. Keep the PR open and unmerged for submission and recording.

Use the real PR URL from GitHub in your submission. A red cross without required status checks is not proof of enforced merge blocking.

## Trusted-contributor boundary

This classroom workflow uses `pull_request`, not privileged `pull_request_target`. Forks receive no API key and fail the live gate closed. Restrict same-repository push access to trusted contributors. Protect changes to workflows, the benchmark, rubric, and thresholds through review. The write-enabled reporting job reads report text and never checks out candidate code.
