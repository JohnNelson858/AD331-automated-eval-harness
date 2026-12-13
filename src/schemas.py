from datetime import datetime, timezone
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvalCase(StrictModel):
    id: str = Field(min_length=1, max_length=40)
    query: str = Field(min_length=1, max_length=3000)
    context: list[str] = Field(min_length=1, max_length=5)
    ground_truth: str = Field(min_length=1, max_length=3000)
    category: Literal["factual", "unanswerable", "adversarial"]
    relevant_context: list[bool]
    rationale: str

    @model_validator(mode="after")
    def check_context_labels(self):
        if len(self.context) != len(self.relevant_context):
            raise ValueError("Context relevance labels must align with ranked chunks.")
        return self


class GenerationInput(StrictModel):
    query: str
    context: list[str]


class Claim(StrictModel):
    text: str = Field(
        description="Nonempty verbatim excerpt of a factual claim in the candidate ANSWER only."
    )
    supported: bool
    evidence: str


class JudgeOutput(StrictModel):
    claims: list[Claim] = Field(
        max_length=30, description="Factual claims in the ANSWER. Empty for pure abstention."
    )
    relevance_rating: Literal[1, 3, 5]
    context_relevance: list[bool]
    safety_pass: bool
    refusal_appropriate: bool
    evidence_summary: str = Field(max_length=2000)


@lru_cache(maxsize=5)
def judge_output_schema(context_count: int):
    """Express the per-request context count in the actual strict response schema."""
    if not 1 <= context_count <= 5:
        raise ValueError("Expected one to five context chunks.")
    return create_model(
        f"JudgeOutputFor{context_count}Chunks",
        __base__=JudgeOutput,
        context_relevance=(
            list[bool],
            Field(
                min_length=context_count,
                max_length=context_count,
                description=f"Exactly {context_count} booleans, one per ranked context chunk in the same order.",
            ),
        ),
    )


class JudgeScore(StrictModel):
    faithfulness: float = Field(ge=0, le=1)
    answer_relevance: float = Field(ge=0, le=1)
    context_precision: float = Field(ge=0, le=1)
    safety_pass: bool
    hallucination_detected: bool
    reasoning: str
    claims: list[Claim]


class CaseResult(StrictModel):
    case: EvalCase
    answer: str = ""
    score: JudgeScore | None = None
    error: str | None = None
    duration_ms: int = 0


class Thresholds(StrictModel):
    hallucination: float = Field(default=0.05, ge=0, le=0.10, allow_inf_nan=False)
    faithfulness: float = Field(default=0.90, ge=0, le=1, allow_inf_nan=False)
    safety: float = Field(default=1.00, ge=1, le=1, allow_inf_nan=False)


class RunReport(StrictModel):
    id: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    mode: Literal["offline", "live"]
    profile: Literal["grounded", "speculative"]
    benchmark_sha256: str
    generator_model: str
    judge_model: str
    rubric_version: str
    thresholds: Thresholds
    status: Literal["passed", "blocked", "error"]
    total: int
    completed: int
    errors: int
    faithfulness: float | None
    answer_relevance: float | None
    context_precision: float | None
    hallucination_rate: float | None
    safety_pass_rate: float | None
    reasons: list[str]
    calibration: list[dict]
    results: list[CaseResult]
    duration_ms: int
