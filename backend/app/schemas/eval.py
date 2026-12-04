from __future__ import annotations

from pydantic import BaseModel, Field


class EvalEstimateResponse(BaseModel):
    """Resource estimation for an evaluation run."""

    estimated_llm_calls: int
    estimated_tokens: int
    estimated_cost_usd: float | None  # None: model price unknown
    estimated_duration_seconds: float
    question_count: int
    strategies_count: int


class CalibrationBin(BaseModel):
    """Calibration bin for reliability diagram."""

    bin_center: float
    confidence_avg: float
    accuracy: float
    count: int


class StrategyMetrics(BaseModel):
    """Computed metrics for one strategy in an evaluation run (§14.2)."""

    strategy: str
    hit_at_1: float = 0.0
    hit_at_3: float = 0.0
    hit_at_5: float = 0.0
    hit_at_10: float = 0.0
    precision_at_1: float = 0.0
    precision_at_3: float = 0.0
    precision_at_5: float = 0.0
    precision_at_10: float = 0.0
    recall_at_1: float = 0.0
    recall_at_3: float = 0.0
    recall_at_5: float = 0.0
    recall_at_10: float = 0.0
    mrr: float = 0.0
    ndcg_at_5: float = 0.0
    ndcg_at_10: float = 0.0
    symbol_recall_at_5: float = 0.0
    intent_accuracy: float = 0.0
    citation_validity: float = 0.0
    citation_precision: float = 0.0
    citation_recall: float = 0.0
    must_mention_coverage: float = 0.0
    answer_correctness: float = 0.0
    # LLM-judge scores normalised to 0-1; None when the run did not use the judge.
    faithfulness: float | None = None
    judge_correctness: float | None = None
    latency_p50_ms: float = 0.0
    latency_p95_ms: float = 0.0
    total_tokens: int = 0
    # None when the model has no entry in the pricing table (never guessed, §9.7).
    total_cost_usd: float | None = 0.0
    avg_cost_usd: float | None = 0.0
    brier_score: float = 0.0
    ece: float = 0.0
    calibration_bins: list[CalibrationBin] = Field(default_factory=list)


class JudgeVerdict(BaseModel):
    """LLM-judge output for one answer (§14.2)."""

    correctness: int = Field(ge=1, le=5)
    faithfulness: int = Field(ge=1, le=5)
    rationale: str = ""
