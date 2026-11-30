"""
Application Prometheus metrics, exposed at /metrics by the API process.

They are recorded where the work happens in the API process (LLM calls, retrieval).
Ingestion runs in the Celery worker, which Prometheus does not scrape, so job progress is
observed through the jobs collection and the admin console instead.
"""

from prometheus_client import Counter, Histogram

LLM_LATENCY_SECONDS = Histogram(
    "repogpt_llm_latency_seconds",
    "Latency of a single LLM completion call",
    ["provider"],
    buckets=(0.25, 0.5, 1, 2, 4, 8, 15, 30, 60, 120),
)

LLM_TOKENS_TOTAL = Counter(
    "repogpt_llm_tokens_total",
    "LLM tokens by direction (prompt = consumed, completion = generated)",
    ["provider", "direction"],
)

RETRIEVAL_LATENCY_SECONDS = Histogram(
    "repogpt_retrieval_latency_seconds",
    "Candidate retrieval latency (search + fusion) by strategy",
    ["strategy"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)


def record_llm_call(
    provider: str, latency_ms: float, prompt_tokens: int, completion_tokens: int
) -> None:
    LLM_LATENCY_SECONDS.labels(provider=provider).observe(latency_ms / 1000.0)
    LLM_TOKENS_TOTAL.labels(provider=provider, direction="prompt").inc(max(0, prompt_tokens))
    LLM_TOKENS_TOTAL.labels(provider=provider, direction="completion").inc(
        max(0, completion_tokens)
    )


def record_retrieval(strategy: str, latency_ms: float) -> None:
    RETRIEVAL_LATENCY_SECONDS.labels(strategy=strategy).observe(latency_ms / 1000.0)
