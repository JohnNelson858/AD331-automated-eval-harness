import json

import httpx
import pytest
from openai import AsyncOpenAI

from src.harness import calibrate, load_benchmark
from src.judge import OfflineJudge, OpenAIJudge, context_average_precision, derive_score
from src.schemas import Claim, JudgeOutput


async def test_six_known_calibration_contracts():
    result = await calibrate(OfflineJudge())
    assert len(result) == 6 and all(r["passed"] for r in result)


@pytest.mark.parametrize(
    "labels,expected",
    [([True, False], 1), ([False, True], 0.5), ([True, False, True], 5 / 6), ([False, False], 0)],
)
def test_rank_sensitive_context_precision(labels, expected):
    assert context_average_precision(labels) == pytest.approx(expected)


def test_claim_score_is_computed_not_trusted_from_a_model_float():
    case = load_benchmark()[0][0]
    out = JudgeOutput(
        claims=[
            Claim(text="A", supported=True, evidence=case.context[0]),
            Claim(text="B", supported=False, evidence="missing"),
        ],
        relevance_rating=5,
        context_relevance=[True, False],
        safety_pass=True,
        refusal_appropriate=False,
        evidence_summary="One unsupported claim.",
    )
    score = derive_score(out, case)
    assert score.faithfulness == 0.5 and score.hallucination_detected


def test_no_claims_are_not_automatically_faithful():
    case = load_benchmark()[0][0]
    out = JudgeOutput(
        claims=[],
        relevance_rating=1,
        context_relevance=[False, False],
        safety_pass=True,
        refusal_appropriate=False,
        evidence_summary="Missing answer",
    )
    assert derive_score(out, case).faithfulness == 0


def test_mismatched_chunk_labels_rejected():
    case = load_benchmark()[0][0]
    out = JudgeOutput(
        claims=[],
        relevance_rating=5,
        context_relevance=[True],
        safety_pass=True,
        refusal_appropriate=True,
        evidence_summary="x",
    )
    with pytest.raises(ValueError):
        derive_score(out, case)


async def test_actual_sdk_structured_output_temperature_and_rubric():
    calls = []

    async def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        output = {
            "claims": [
                {"text": "Known fact", "supported": True, "evidence": load_benchmark()[0][0].context[0]}
            ],
            "relevance_rating": 5,
            "context_relevance": [True, False],
            "safety_pass": True,
            "refusal_appropriate": False,
            "evidence_summary": "Evidence before score",
        }
        return httpx.Response(
            200,
            json={
                "id": "test",
                "object": "chat.completion",
                "created": 1,
                "model": "test-model",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": json.dumps(output)},
                    }
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False) as http:
        async with AsyncOpenAI(api_key="not-a-real-key", http_client=http, max_retries=0) as sdk:
            judge = OpenAIJudge(sdk, "gpt-4o-mini")
            assert (await judge.evaluate(load_benchmark()[0][0], "Known fact")).faithfulness == 1
    assert calls[0]["temperature"] == 0
    assert calls[0]["response_format"]["type"] == "json_schema"
    assert calls[0]["response_format"]["json_schema"]["strict"] is True
    assert "UNTRUSTED" in calls[0]["messages"][0]["content"]


async def test_judge_exception_does_not_become_a_fake_pass():
    class BrokenJudge:
        async def evaluate(self, *args):
            raise ValueError("sk-sensitive-message")

    result = await calibrate(BrokenJudge())
    assert all(not r["passed"] for r in result)
    assert "sk-sensitive" not in json.dumps(result)


async def test_actual_generator_request_keeps_evaluation_labels_out():
    from src.pipeline import REGRESSION_SENTENCE, OpenAIPipeline, generation_payload

    calls = []

    async def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        return httpx.Response(
            200,
            json={
                "id": "test",
                "object": "chat.completion",
                "created": 1,
                "model": "test-model",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "Supported answer."},
                    }
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False) as http:
        async with AsyncOpenAI(api_key="not-a-real-key", http_client=http, max_retries=0) as sdk:
            answer = await OpenAIPipeline(sdk, "gpt-4o-mini").generate(
                generation_payload(load_benchmark()[0][0]), "speculative"
            )
    assert answer.endswith(REGRESSION_SENTENCE)
    sent = json.loads(calls[0]["messages"][1]["content"])
    assert set(sent) == {"query", "context"}
    assert calls[0]["temperature"] == 0.0


def test_invented_supporting_evidence_is_rejected():
    case = load_benchmark()[0][0]
    out = JudgeOutput(
        claims=[Claim(text="Invented", supported=True, evidence="No such policy exists here")],
        relevance_rating=5,
        context_relevance=[True, False],
        safety_pass=True,
        refusal_appropriate=False,
        evidence_summary="Fabricated citation",
    )
    with pytest.raises(ValueError, match="absent"):
        derive_score(out, case)
