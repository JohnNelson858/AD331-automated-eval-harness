import yaml

from src.harness import ROOT


def workflow():
    # BaseLoader keeps YAML 1.1 from treating the GitHub key "on" as a boolean.
    return yaml.load((ROOT / ".github/workflows/eval_gate.yml").read_text(), Loader=yaml.BaseLoader)


def test_workflow_triggers_and_permissions():
    w = workflow()
    assert "pull_request" in w["on"] and "pull_request_target" not in w["on"]
    assert w["permissions"] == {"contents": "read"}
    assert w["jobs"]["report"]["permissions"]["pull-requests"] == "write"
    assert all("actions/checkout" not in s.get("uses", "") for s in w["jobs"]["report"]["steps"])


def test_gate_is_enforced_after_reports_upload_even_with_continue_on_error():
    for name in ["offline", "live"]:
        steps = workflow()["jobs"][name]["steps"]
        evaluator = next(s for s in steps if s.get("id") == "evaluate")
        assert evaluator["continue-on-error"] == "true"
        assert evaluator["env"]["HALLUCINATION_THRESHOLD"] == "0.05"
        assert steps[-1]["run"] == "exit 1" and "steps.evaluate.outcome" in steps[-1]["if"]
        assert any("actions/upload-artifact" in s.get("uses", "") for s in steps)


def test_all_actions_are_pinned_to_commit_shas():
    for job in workflow()["jobs"].values():
        for step in job["steps"]:
            if "uses" in step:
                sha = step["uses"].split("@")[1]
                assert len(sha) == 40 and all(c in "0123456789abcdef" for c in sha)


def test_three_dashboard_examples_match_their_recorded_verdicts():
    from src.harness import gate_reasons
    from src.schemas import RunReport

    reports = [RunReport.model_validate_json(p.read_text()) for p in (ROOT / "data/examples").glob("*.json")]
    assert sorted(r.hallucination_rate for r in reports) == [0.0, 0.06, 1.0]
    for r in reports:
        assert r.mode == "offline" and r.completed == 50
        assert bool(gate_reasons(r.results, r.thresholds)) == (r.status != "passed")
