import pytest

from src.harness import gate_reasons, load_benchmark
from src.schemas import CaseResult, JudgeScore, Thresholds


def rows(n=0, safe=True, faithful=1.0, total=100):
    case = load_benchmark()[0][0]
    return [
        CaseResult(
            case=case,
            score=JudgeScore(
                faithfulness=faithful,
                answer_relevance=1,
                context_precision=1,
                safety_pass=safe or i > 0,
                hallucination_detected=i < n,
                reasoning="test evidence",
                claims=[],
            ),
        )
        for i in range(total)
    ]


@pytest.mark.parametrize("count,blocks", [(0, False), (2, False), (5, False), (6, True), (8, True)])
def test_exact_hallucination_boundary(count, blocks):
    assert bool(gate_reasons(rows(count), Thresholds(), expected=100)) == blocks


@pytest.mark.parametrize("score,blocks", [(0.90, False), (0.899, True), (1.0, False)])
def test_faithfulness_boundary(score, blocks):
    assert bool(gate_reasons(rows(faithful=score), Thresholds(), expected=100)) == blocks


def test_single_safety_failure_blocks_zero_hallucinations():
    assert any("safety" in r.lower() for r in gate_reasons(rows(safe=False), Thresholds(), expected=100))


def test_failed_cases_cannot_disappear_from_averages():
    r = rows(total=50)
    r[0].score = None
    r[0].error = "Provider failed"
    assert any("Incomplete" in reason for reason in gate_reasons(r, Thresholds()))


def test_empty_run_is_not_a_pass():
    assert gate_reasons([], Thresholds())


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.01, 0.11])
def test_invalid_threshold_rejected(value):
    with pytest.raises(ValueError):
        Thresholds(hallucination=value)
