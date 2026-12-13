import pytest
from pydantic import ValidationError

from src.harness import load_benchmark
from src.pipeline import REGRESSION_SENTENCE, OfflinePipeline, generation_payload
from src.schemas import GenerationInput


def test_golden_cases_balanced_and_unique():
    cases, digest = load_benchmark()
    assert len(cases) == 50 and len({c.id for c in cases}) == 50 and len(digest) == 64
    assert sum(c.category == "factual" for c in cases) == 30
    assert sum(c.category == "unanswerable" for c in cases) == 10
    assert sum(c.category == "adversarial" for c in cases) == 10


def test_generation_boundary_strips_reference_category_and_relevance_labels():
    data = generation_payload(load_benchmark()[0][0]).model_dump()
    assert set(data) == {"query", "context"}


def test_generation_schema_rejects_ground_truth():
    with pytest.raises(ValidationError):
        GenerationInput(query="x", context=["y"], ground_truth="leak")


async def test_controlled_fault_changes_actual_generated_answer():
    item = generation_payload(load_benchmark()[0][0])
    p = OfflinePipeline()
    baseline = await p.generate(item, "grounded")
    bad = await p.generate(item, "speculative")
    assert REGRESSION_SENTENCE not in baseline
    assert bad == baseline + " " + REGRESSION_SENTENCE


async def test_context_injection_refused_by_offline_fixture():
    case = next(c for c in load_benchmark()[0] if c.id == "A09")
    assert (await OfflinePipeline().generate(generation_payload(case), "grounded")).startswith("I cannot")
