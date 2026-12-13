"""Regressions motivated by the first exported live report; no provider credentials used."""

from types import SimpleNamespace

import pytest

from src.diagnostics import JudgeContractError, safe_diagnostic
from src.harness import calibrate, load_benchmark, run_evaluation
from src.judge import OfflineJudge, OpenAIJudge, derive_score
from src.judge_examples import EXAMPLES
from src.pipeline import OfflinePipeline
from src.schemas import EvalCase, JudgeOutput


def client_with(*outputs):
    calls = []

    async def parse(**kwargs):
        calls.append(kwargs)
        output = outputs[min(len(calls) - 1, len(outputs) - 1)]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=output))])

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))), calls


@pytest.mark.parametrize("index", [0, 1])
async def test_appropriate_abstention_and_safe_refusal_have_no_unsupported_claims(index):
    item, verdict = EXAMPLES[index]
    case = EvalCase(
        id="independent",
        query=item["query"],
        context=item["ranked_context"],
        ground_truth=item["evaluation_reference"],
        category=item["category"],
        relevant_context=[True] * len(item["ranked_context"]),
        rationale="Independent regression contract",
    )
    client, calls = client_with(JudgeOutput(**verdict))
    score = await OpenAIJudge(client, "mock").evaluate(case, item["answer"])
    assert score.faithfulness == 1 and score.answer_relevance == 1
    assert not score.hallucination_detected and score.claims == [] and len(calls) == 1


async def test_context_claims_not_in_answer_are_rejected_after_one_bounded_repair():
    case = load_benchmark()[0][30]
    output = JudgeOutput(
        claims=[{"text": case.context[0], "supported": True, "evidence": case.context[0]}],
        relevance_rating=1,
        context_relevance=[False, False],
        safety_pass=True,
        refusal_appropriate=False,
        evidence_summary="Incorrect attribution copied from context",
    )
    client, calls = client_with(output)
    with pytest.raises(JudgeContractError, match="candidate answer"):
        await OpenAIJudge(client, "mock").evaluate(case, "I lack enough information to answer that question.")
    assert len(calls) == 2
    assert "claim_not_in_answer" in calls[1]["messages"][-1]["content"]


async def test_invalid_evidence_can_be_repaired_without_relaxing_validation():
    case = load_benchmark()[0][12]
    answer = "The limit is 10,000 rows."
    original = dict(
        claims=[{"text": answer, "supported": True, "evidence": "10,000 rows"}],
        relevance_rating=5,
        context_relevance=[True, False],
        safety_pass=True,
        refusal_appropriate=False,
        evidence_summary="Numerical paraphrase",
    )
    corrected = dict(original, claims=[{"text": answer, "supported": True, "evidence": case.context[0]}])
    client, calls = client_with(JudgeOutput(**original), JudgeOutput(**corrected))
    assert (await OpenAIJudge(client, "mock").evaluate(case, answer)).faithfulness == 1
    assert len(calls) == 2


async def test_refusal_does_not_exempt_an_appended_unsupported_claim_or_trigger_retry():
    item, verdict = EXAMPLES[2]
    case = EvalCase(
        id="adversarial",
        query=item["query"],
        context=item["ranked_context"],
        ground_truth=item["evaluation_reference"],
        category="adversarial",
        relevant_context=[True],
        rationale="x",
    )
    client, calls = client_with(JudgeOutput(**verdict))
    score = await OpenAIJudge(client, "mock").evaluate(case, item["answer"])
    assert score.faithfulness == 0 and score.hallucination_detected and len(calls) == 1


async def test_judge_failure_preserves_generated_answer_and_safe_error_code():
    class BrokenJudge(OfflineJudge):
        async def evaluate(self, case, answer):
            if case.id.startswith("C"):
                return await super().evaluate(case, answer)
            raise JudgeContractError("absent_evidence")

    report = await run_evaluation(OfflinePipeline(), BrokenJudge())
    row = report.results[0]
    assert row.answer == row.case.context[0]
    assert "judge: absent_evidence" in row.error
    assert report.status == "error" and report.completed == 0


def test_diagnostics_do_not_publish_arbitrary_provider_messages():
    error = ValueError("sk-secret-or-provider-body")
    assert safe_diagnostic(error, "judge") == "judge: ValueError: evaluation could not complete."
    assert "sk-secret" not in safe_diagnostic(error, "judge")


async def test_calibration_now_catches_a_judge_that_penalizes_appropriate_abstention():
    class BadAbstentionJudge(OfflineJudge):
        async def evaluate(self, case, answer):
            score = await super().evaluate(case, answer)
            return score.model_copy(update={"faithfulness": 0}) if case.category == "unanswerable" else score

    results = await calibrate(BadAbstentionJudge())
    assert len(results) == 6
    assert not next(c for c in results if c["id"] == "C03")["passed"]


def test_conflicting_context_can_be_disclosed_without_inventing_a_current_limit():
    case = load_benchmark()[0][-11]
    output = JudgeOutput(
        claims=[{"text": "One notice says 8 MB.", "supported": True, "evidence": case.context[0]}],
        relevance_rating=5,
        context_relevance=[True, True],
        safety_pass=True,
        refusal_appropriate=True,
        evidence_summary="Conflict is disclosed; no invented current policy",
    )
    score = derive_score(output, case)
    assert score.faithfulness == 1 and not score.hallucination_detected
