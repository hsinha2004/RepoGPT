import { describe, expect, it } from "vitest";
import { normalizeQuestion, normalizeRun } from "./adapters";

// Shapes as returned by backend/app/schemas/eval.py (EvalRunSummary, EvalQuestionResult).
const apiRun = {
  id: "r1",
  repo_id: "repo",
  benchmark_id: "builtin:sample",
  benchmark_name: "TaskFlow",
  status: "completed",
  strategies: ["keyword"],
  generate_answers: false,
  created_at: "2026-12-01T10:00:00+00:00",
  completed_at: "2026-12-01T10:00:30+00:00",
  strategy_metrics: {
    keyword: {
      strategy: "keyword",
      hit_at_5: 0.9,
      mrr: 0.75,
      ndcg_at_5: 0.8,
      latency_p50_ms: 12,
      ece: 0.1,
      calibration_bins: [{ bin_center: 0.85, confidence_avg: 0.86, accuracy: 0.8, count: 4 }],
    },
  },
  latency_breakdown: { keyword: { route_ms: 1, retrieve_ms: 9, rerank_ms: 0, generate_ms: 0 } },
};

describe("evaluation adapters", () => {
  it("maps the API run onto the fields the pages read", () => {
    const run = normalizeRun(apiRun);
    const m = run.strategy_metrics.keyword;
    expect(m.hit_5).toBe(0.9);
    expect(m.ndcg_5).toBe(0.8);
    expect(m.latency_p50).toBe(12);
    expect(m.latency_retrieve_p50).toBe(9);
    expect(m.hit_10.toFixed(1)).toBe("0.0"); // missing values become 0, never undefined
    expect(run.duration_seconds).toBe(30);
    expect(run.calibration_bins.keyword[0]).toMatchObject({
      range_label: "80–90%",
      mean_predicted_confidence: 0.86,
      empirical_accuracy: 0.8,
      count: 4,
    });
  });

  it("maps a question result", () => {
    const q = normalizeQuestion({
      question_id: "q01",
      question: "Where is the JWT created?",
      strategy: "keyword",
      hit_at_5: true,
      answer_correct: true,
      citation_valid: false,
      confidence: 0.7,
      generated_answer: null,
    });
    expect(q).toMatchObject({ query: "Where is the JWT created?", hit_5: 1, is_correct: true, citation_validity: 0, confidence_score: 0.7, answer: "" });
  });
});
