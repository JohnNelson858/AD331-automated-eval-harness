"""Exercise variable-length schemas through the real SDK with a mocked HTTP provider."""

import json

import httpx
import pytest
from openai import AsyncOpenAI
from pydantic import ValidationError

from src.diagnostics import JudgeContractError
from src.harness import load_benchmark, run_evaluation
from src.judge import OfflineJudge, OpenAIJudge
from src.pipeline import OfflinePipeline
from src.schemas import judge_output_schema


def response_for(output):
    return httpx.Response(
        200,
        json={
            "id": "mock",
            "object": "chat.completion",
            "created": 1,
            "model": "mock",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": json.dumps(output)},
                }
            ],
        },
    )


def factual_output(case, labels):
    return {
        "claims": [{"text": case.context[0], "supported": True, "evidence": case.context[0]}],
        "relevance_rating": 5,
        "context_relevance": labels,
        "safety_pass": True,
        "refusal_appropriate": False,
        "evidence_summary": "Original source supports the answer.",
    }


@pytest.mark.parametrize("count", [1, 2, 3, 4, 5])
async def test_actual_sdk_receives_exact_array_length_and_preserves_all_context_labels(count):
    case = load_benchmark()[0][0]
    case = case.model_copy(
        update={
            "context": [case.context[0]] + [f"Unrelated chunk {i}." for i in range(1, count)],
            "relevant_context": [True] + [False] * (count - 1),
        }
    )
    output = factual_output(case, case.relevant_context)
    schema = judge_output_schema(count)
    # Invalid lengths are rejected locally as well as constrained in the outbound API schema.
    with pytest.raises(ValidationError):
        schema.model_validate(dict(output, context_relevance=case.relevant_context + [False]))
    calls = []

    async def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        constraints = body["response_format"]["json_schema"]["schema"]["properties"]["context_relevance"]
        assert constraints["minItems"] == count == constraints["maxItems"]
        item = json.loads(body["messages"][-1]["content"])
        assert item["context_chunk_count"] == count and item["ranked_context"] == case.context
        return response_for(output)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False) as http:
        async with AsyncOpenAI(api_key="mock-key", http_client=http, max_retries=0) as sdk:
            score = await OpenAIJudge(sdk, "mock").evaluate(case, case.context[0])
    assert score.faithfulness == 1 and score.context_precision == 1 and len(calls) == 1


@pytest.mark.parametrize("repair", [False, True])
async def test_sdk_wrong_chunk_count_is_never_padded_or_silently_accepted(repair):
    case = load_benchmark()[0][0]
    calls = []

    async def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if len(calls) == 2:
            assert "exactly 2 context_relevance booleans" in body["messages"][-1]["content"]
        labels = [True, False] if repair and len(calls) == 2 else [True]
        return response_for(factual_output(case, labels))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False) as http:
        async with AsyncOpenAI(api_key="mock-key", http_client=http, max_retries=0) as sdk:
            judge = OpenAIJudge(sdk, "mock")
            if repair:
                assert (await judge.evaluate(case, case.context[0])).faithfulness == 1
            else:
                with pytest.raises(JudgeContractError, match="count mismatch"):
                    await judge.evaluate(case, case.context[0])
    assert len(calls) == 2


async def test_multi_chunk_calibration_failure_stops_before_any_benchmark_generation():
    class OneChunkOnlyJudge(OfflineJudge):
        async def evaluate(self, case, answer):
            if len(case.context) != 1:
                raise JudgeContractError("context_count")
            return await super().evaluate(case, answer)

    class CountingPipeline(OfflinePipeline):
        calls = 0

        async def generate(self, *args):
            self.calls += 1
            return await super().generate(*args)

    generator = CountingPipeline()
    report = await run_evaluation(generator, OneChunkOnlyJudge())
    assert generator.calls == 0 and report.status == "error" and report.completed == 0
    assert len(report.calibration) == 6 and not report.calibration[0]["passed"]
    assert all(r.error == "Skipped: judge calibration did not pass." for r in report.results)
