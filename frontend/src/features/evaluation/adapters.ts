import type { CalibrationBin, EvalQuestionResult, EvalRunSummary, StrategyMetrics } from "./types";

/* The evaluation API (backend/app/schemas/eval.py) names fields differently from the shapes
 * these pages were written against (hit_at_5 vs hit_5, latency per strategy in a separate
 * map, calibration bins inside each strategy). These adapters translate one into the other in
 * a single place, so the pages never read fields that do not exist. */

type Raw = Record<string, any>;

const num = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) ? v : 0);

function toBins(raw: Raw[] | undefined): CalibrationBin[] {
  return (raw ?? []).map((b, i) => {
    const center = num(b.bin_center);
    const min = Math.max(0, center - 0.05);
    const max = Math.min(1, center + 0.05);
    return {
      bin_idx: i,
      range_label: `${Math.round(min * 100)}–${Math.round(max * 100)}%`,
      min_prob: min,
      max_prob: max,
      count: num(b.count),
      mean_predicted_confidence: num(b.confidence_avg),
      empirical_accuracy: num(b.accuracy),
    };
  });
}

function toMetrics(strategy: string, m: Raw, latency: Raw | undefined): StrategyMetrics {
  return {
    strategy,
    hit_1: num(m.hit_at_1),
    hit_3: num(m.hit_at_3),
    hit_5: num(m.hit_at_5),
    hit_10: num(m.hit_at_10),
    precision_5: num(m.precision_at_5),
    recall_5: num(m.recall_at_5),
    mrr: num(m.mrr),
    ndcg_5: num(m.ndcg_at_5),
    ndcg_10: num(m.ndcg_at_10),
    symbol_recall_5: num(m.symbol_recall_at_5),
    citation_validity: num(m.citation_validity),
    citation_precision: num(m.citation_precision),
    citation_recall: num(m.citation_recall),
    must_mention_coverage: num(m.must_mention_coverage),
    answer_correctness: num(m.answer_correctness),
    brier_score: num(m.brier_score),
    ece: num(m.ece),
    latency_p50: num(m.latency_p50_ms),
    latency_p95: num(m.latency_p95_ms),
    latency_route_p50: num(latency?.route_ms),
    latency_retrieve_p50: num(latency?.retrieve_ms),
    latency_rerank_p50: num(latency?.rerank_ms),
    latency_generate_p50: num(latency?.generate_ms),
    total_tokens: num(m.total_tokens),
    total_cost_usd: num(m.total_cost_usd),
  };
}

export function normalizeRun(raw: Raw): EvalRunSummary {
  const metrics: Record<string, StrategyMetrics> = {};
  const bins: Record<string, CalibrationBin[]> = {};
  for (const [strategy, m] of Object.entries((raw.strategy_metrics ?? {}) as Record<string, Raw>)) {
    metrics[strategy] = toMetrics(strategy, m, raw.latency_breakdown?.[strategy]);
    bins[strategy] = toBins(m.calibration_bins);
  }
  const started = Date.parse(raw.created_at ?? "");
  const finished = Date.parse(raw.completed_at ?? "");
  const status = raw.status === "queued" ? "pending" : raw.status;
  return {
    id: String(raw.id),
    repo_id: String(raw.repo_id ?? ""),
    benchmark_id: String(raw.benchmark_id ?? ""),
    benchmark_name: raw.benchmark_name || "Test set",
    strategies: raw.strategies ?? [],
    generate_answers: Boolean(raw.generate_answers),
    status,
    progress: num(raw.progress),
    total_questions: num(raw.total_questions),
    completed_questions: num(raw.completed_questions),
    created_at: raw.created_at ?? "",
    finished_at: raw.completed_at ?? null,
    duration_seconds: Number.isFinite(started) && Number.isFinite(finished) ? (finished - started) / 1000 : 0,
    error_message: raw.error ?? null,
    strategy_metrics: metrics,
    calibration_bins: bins,
  };
}

export function normalizeQuestion(raw: Raw): EvalQuestionResult {
  return {
    id: raw.id,
    run_id: String(raw.run_id ?? ""),
    question_id: String(raw.question_id ?? ""),
    category: raw.category ?? "",
    strategy: raw.strategy ?? "",
    query: raw.question ?? "",
    predicted_intent: raw.predicted_intent ?? "",
    hit_1: 0,
    hit_3: 0,
    hit_5: raw.hit_at_5 ? 1 : 0,
    hit_10: 0,
    precision_5: 0,
    recall_5: 0,
    symbol_recall_5: 0,
    answer: raw.generated_answer ?? "",
    citations: raw.citations ?? [],
    citation_validity: raw.citation_valid ? 1 : 0,
    citation_precision: num(raw.citation_precision),
    citation_recall: num(raw.citation_recall),
    must_mention_coverage: num(raw.must_mention_coverage),
    is_correct: Boolean(raw.answer_correct),
    confidence_score: num(raw.confidence),
    latency_ms: num(raw.latency_ms),
    total_tokens: num(raw.tokens),
  };
}
