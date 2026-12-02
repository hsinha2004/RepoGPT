import React, { useState, useEffect } from "react";
import { expectedRepoName, matchRepo } from "./benchmarkRepo";
import {
  Play,
  Clock,
  CheckCircle2,
  AlertCircle,
  Loader2,
  ChevronRight,
  TrendingUp,
  Cpu,
  X,
} from "lucide-react";
import { Benchmark, EvalEstimateResponse, EvalRunSummary } from "./types";
import { getAccessToken, authFetch, readApiError } from "../../api/client";
import { toast } from "sonner";
import { STRATEGIES, StrategyId, strategyLabel } from "../../components/plainLanguage";
import { DialogOverlay } from "../../components/ui/DialogOverlay";

interface RunsTabProps {
  runs: EvalRunSummary[];
  benchmarks: Benchmark[];
  isLoading: boolean;
  onRefresh: () => void;
  onSelectRun: (runId: string) => void;
  presetBenchmark?: Benchmark | null;
  onClearPresetBenchmark?: () => void;
}

const AVAILABLE_STRATEGIES = (["keyword", "vector", "hybrid", "hybrid_rerank", "auto"] as StrategyId[]).map(
  (id) => ({ id, label: STRATEGIES[id].label, desc: `${STRATEGIES[id].help} (${STRATEGIES[id].technical})` })
);

export const RunsTab: React.FC<RunsTabProps> = ({
  runs,
  benchmarks,
  isLoading,
  onRefresh,
  onSelectRun,
  presetBenchmark,
  onClearPresetBenchmark,
}) => {
  const [isNewRunOpen, setIsNewRunOpen] = useState(Boolean(presetBenchmark));
  const [selectedBenchmarkId, setSelectedBenchmarkId] = useState<string>(
    presetBenchmark?.id || benchmarks[0]?.id || ""
  );
  const [selectedStrategies, setSelectedStrategies] = useState<string[]>([
    "keyword",
    "vector",
    "hybrid",
    "hybrid_rerank",
  ]);
  const [generateAnswers, setGenerateAnswers] = useState(true);
  const [llmJudge, setLlmJudge] = useState(false);
  // A run evaluates one indexed repository; only ready ones can be searched.
  const [repos, setRepos] = useState<{ id: string; display_name: string }[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState("");
  useEffect(() => {
    authFetch("/api/v1/repos")
      .then((res) => (res.ok ? res.json() : { items: [] }))
      .then((data: { items: { id: string; display_name: string; status: string }[] }) => {
        const ready = data.items.filter((r) => r.status === "ready");
        setRepos(ready);
        setSelectedRepoId((current) => current || ready[0]?.id || "");
      })
      .catch(() => setRepos([]));
  }, []);
  // A test set only scores well on the repository it was written for: pick that one when imported.
  const selectedBenchmark = benchmarks.find((b) => b.id === selectedBenchmarkId);
  useEffect(() => {
    const match = selectedBenchmark && matchRepo(selectedBenchmark, repos);
    if (match) setSelectedRepoId(match.id);
  }, [selectedBenchmark, repos]);
  const selectedRepo = repos.find((r) => r.id === selectedRepoId);
  const repoMismatch =
    selectedBenchmark && selectedRepo && matchRepo(selectedBenchmark, [selectedRepo]) === undefined
      ? expectedRepoName(selectedBenchmark)
      : null;

  const [isStarting, setIsStarting] = useState(false);
  const [estimate, setEstimate] = useState<EvalEstimateResponse | null>(null);
  const [isEstimating, setIsEstimating] = useState(false);

  useEffect(() => {
    if (presetBenchmark) {
      setSelectedBenchmarkId(presetBenchmark.id);
      setIsNewRunOpen(true);
    }
  }, [presetBenchmark]);

  useEffect(() => {
    if (!selectedBenchmarkId && benchmarks.length > 0) {
      setSelectedBenchmarkId(benchmarks[0].id);
    }
  }, [benchmarks, selectedBenchmarkId]);

  // Query pre-flight estimate
  useEffect(() => {
    if (!selectedBenchmarkId || selectedStrategies.length === 0) {
      setEstimate(null);
      return;
    }

    let active = true;
    const fetchEstimate = async () => {
      setIsEstimating(true);
      try {
        const token = getAccessToken();
        const res = await authFetch("/api/v1/eval/estimate", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
          body: JSON.stringify({
            benchmark_id: selectedBenchmarkId,
            strategies: selectedStrategies,
            generate_answers: generateAnswers,
            llm_judge: generateAnswers && llmJudge,
          }),
        });

        if (res.ok && active) {
          const data = await res.json();
          setEstimate(data);
        }
      } catch {
        // Ignore background estimation error
      } finally {
        if (active) setIsEstimating(false);
      }
    };

    fetchEstimate();
    return () => {
      active = false;
    };
  }, [selectedBenchmarkId, selectedStrategies, generateAnswers, llmJudge]);

  const handleToggleStrategy = (stratId: string) => {
    setSelectedStrategies((prev) =>
      prev.includes(stratId) ? prev.filter((s) => s !== stratId) : [...prev, stratId]
    );
  };

  const handleStartRun = async () => {
    if (!selectedRepoId || !selectedBenchmarkId || selectedStrategies.length === 0) return;
    setIsStarting(true);
    try {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/eval/runs", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          repo_id: selectedRepoId,
          benchmark_id: selectedBenchmarkId,
          strategies: selectedStrategies,
          generate_answers: generateAnswers,
          llm_judge: generateAnswers && llmJudge,
        }),
      });

      if (!res.ok) {
        throw new Error(await readApiError(res, "Could not start the test run"));
      }

      const runSummary: EvalRunSummary = await res.json();
      setIsNewRunOpen(false);
      if (onClearPresetBenchmark) onClearPresetBenchmark();
      onRefresh();
      onSelectRun(runSummary.id);
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Could not start the test run");
    } finally {
      setIsStarting(false);
    }
  };

  const getStatusBadge = (status: EvalRunSummary["status"]) => {
    switch (status) {
      case "completed":
        return (
          <span className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-50 text-green-800 border border-green-200">
            <CheckCircle2 className="size-3.5" />
            Completed
          </span>
        );
      case "running":
        return (
          <span className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-white text-zinc-800 border border-zinc-300">
            <Loader2 className="size-3.5 animate-spin" />
            Running
          </span>
        );
      case "failed":
        return (
          <span className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-rose-50 text-rose-700 border border-rose-200">
            <AlertCircle className="size-3.5" />
            Failed
          </span>
        );
      default:
        return (
          <span className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-zinc-100 text-zinc-600 border border-zinc-200">
            <Clock className="size-3.5" />
            Pending
          </span>
        );
    }
  };

  return (
    <div className="space-y-6">
      {/* Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 text-balance">Test runs</h2>
          <p className="text-xs text-zinc-500 text-pretty">
            Each run asks every question in a test set and scores how well RepoGPT found the right code and answered.
          </p>
        </div>

        <button
          onClick={() => setIsNewRunOpen(true)}
          className="flex items-center gap-2 px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white rounded-lg text-sm font-medium transition-colors shadow-xs cursor-pointer"
        >
          <Play className="size-4 fill-current" />
          New test run
        </button>
      </div>

      {/* Runs Table */}
      {isLoading ? (
        <div className="py-16 text-center text-zinc-500">Loading test runs…</div>
      ) : runs.length === 0 ? (
        <div className="py-16 text-center border border-dashed border-zinc-200 rounded-xl bg-white shadow-xs">
          <TrendingUp className="size-10 text-zinc-500 mx-auto mb-3" />
          <p className="text-zinc-900 font-medium">No test runs yet</p>
          <p className="text-xs text-zinc-500 mt-1 mb-4 text-pretty">
            Start a run to see how well each search method finds the right code.
          </p>
          <button
            onClick={() => setIsNewRunOpen(true)}
            className="px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white rounded-lg text-xs font-medium transition-colors shadow-xs cursor-pointer"
          >
            Start a test run
          </button>
        </div>
      ) : (
        <div className="border border-zinc-200 rounded-xl bg-white shadow-xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-500 text-xs">
                <tr>
                  <th className="py-3 px-4">Test set</th>
                  <th className="py-3 px-4">Search methods</th>
                  <th className="py-3 px-4" title="Hit@5: how often the right file was in the top 5 results (best method)">Right file in top 5</th>
                  <th className="py-3 px-4" title="MRR: 1.0 means the right file is always ranked first">How high it ranks</th>
                  <th className="py-3 px-4">Correct answers</th>
                  <th className="py-3 px-4">Time taken</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-200">
                {runs.map((r) => {
                  // Find best strategy by Hit@5
                  const metricsList = Object.values(r.strategy_metrics || {});
                  const bestMetrics = metricsList.reduce(
                    (best, cur) => (cur.hit_5 > (best?.hit_5 || 0) ? cur : best),
                    metricsList[0]
                  );

                  return (
                    <tr
                      key={r.id}
                      onClick={() => onSelectRun(r.id)}
                      className="hover:bg-zinc-50 cursor-pointer transition-colors"
                    >
                      <td className="py-3 px-4">
                        <div className="font-medium text-zinc-900 text-sm">{r.benchmark_name}</div>
                        <div className="text-[11px] font-mono text-zinc-500 mt-0.5">
                          {new Date(r.created_at).toLocaleDateString()}
                        </div>
                      </td>
                      <td className="py-3 px-4">
                        <div className="flex flex-wrap gap-1 max-w-xs">
                          {r.strategies?.map((strat) => (
                            <span
                              key={strat}
                              className="px-1.5 py-0.5 rounded bg-zinc-100 border border-zinc-200 text-[11px] text-zinc-700"
                            >
                              {strategyLabel(strat)}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="py-3 px-4">
                        <span className="font-display text-lg font-semibold text-zinc-950 tabular-nums">
                          {bestMetrics ? `${(bestMetrics.hit_5 * 100).toFixed(1)}%` : "—"}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <span className="font-mono text-zinc-800 tabular-nums">
                          {bestMetrics ? bestMetrics.mrr.toFixed(3) : "—"}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <span className="text-zinc-800 tabular-nums">
                          {bestMetrics && r.generate_answers
                            ? `${(bestMetrics.answer_correctness * 100).toFixed(1)}%`
                            : "—"}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-zinc-500 font-mono tabular-nums">
                        {r.duration_seconds > 0 ? `${r.duration_seconds.toFixed(1)}s` : "—"}
                      </td>
                      <td className="py-3 px-4">{getStatusBadge(r.status)}</td>
                      <td className="py-3 px-4 text-right">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            onSelectRun(r.id);
                          }}
                          aria-label="View run details"
                          className="p-1 rounded hover:bg-zinc-100 text-zinc-500 hover:text-zinc-700 transition-colors cursor-pointer"
                        >
                          <ChevronRight className="size-4" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* New Run Modal with Pre-flight Estimation */}
      {isNewRunOpen && (
        <DialogOverlay label="Start a test run" onClose={() => setIsNewRunOpen(false)} className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4">
          <div className="bg-white border border-zinc-200 rounded-xl max-w-xl w-full p-6 shadow-overlay flex flex-col max-h-[90vh]">
            <div className="flex items-center justify-between pb-3 border-b border-zinc-200 mb-4">
              <div>
                <h3 className="text-base font-semibold text-zinc-900">Start a test run</h3>
                <p className="text-xs text-zinc-500">
                  Pick a repository, a set of test questions and the search methods to compare.
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setIsNewRunOpen(false);
                  if (onClearPresetBenchmark) onClearPresetBenchmark();
                }}
                aria-label="Close dialog"
                className="text-zinc-500 hover:text-zinc-600 cursor-pointer"
              >
                <X className="size-5" />
              </button>
            </div>

            <div className="overflow-y-auto space-y-4 pr-1">
              {/* Repository Picker */}
              <div>
                <label htmlFor="runs-repository" className="block text-xs font-medium text-zinc-700 mb-1.5">
                  Repository
                </label>
                {repos.length > 0 ? (
                  <select
                    id="runs-repository"
                    value={selectedRepoId}
                    onChange={(e) => setSelectedRepoId(e.target.value)}
                    className="w-full bg-white border border-zinc-200 rounded-lg px-3 py-2 text-sm text-zinc-900 focus:outline-none focus:border-emerald-500 shadow-xs"
                  >
                    {repos.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.display_name}
                      </option>
                    ))}
                  </select>
                ) : (
                  <p className="text-xs text-zinc-600">
                    No indexed repository yet. Add one from the Repositories page first.
                  </p>
                )}
              </div>

              {/* Benchmark Picker */}
              <div>
                <label htmlFor="runs-benchmark-suite" className="block text-xs font-medium text-zinc-700 mb-1.5">
                  Test questions
                </label>
                <select id="runs-benchmark-suite"
                  value={selectedBenchmarkId}
                  onChange={(e) => setSelectedBenchmarkId(e.target.value)}
                  className="w-full bg-white border border-zinc-200 rounded-lg px-3 py-2 text-sm text-zinc-900 focus:outline-none focus:border-emerald-500 shadow-xs"
                >
                  {benchmarks.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.question_count} questions) {b.is_builtin ? "• Built-in" : ""}
                    </option>
                  ))}
                </select>
                {repoMismatch && (
                  <p role="status" className="mt-1.5 rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800 text-pretty">
                    These questions are about {repoMismatch}
                    {repos.some((r) => r.display_name.toLowerCase() === repoMismatch) ? ", not this repository" : ", which isn't imported"}.
                    Every answer will count as wrong.
                  </p>
                )}
              </div>

              {/* Strategy Checkboxes */}
              <div>
                <label className="block text-xs font-medium text-zinc-700 mb-1.5">
                  Search methods to compare
                </label>
                <div className="space-y-2">
                  {AVAILABLE_STRATEGIES.map((strat) => {
                    const checked = selectedStrategies.includes(strat.id);
                    return (
                      <div
                        key={strat.id}
                        onClick={() => handleToggleStrategy(strat.id)}
                        className={`flex items-start gap-3 p-2.5 rounded-lg border cursor-pointer transition-colors ${
                          checked
                            ? "bg-emerald-50 border-emerald-300 text-zinc-900"
                            : "bg-zinc-50 border-zinc-200 text-zinc-600 hover:border-zinc-300"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => {}}
                          className="mt-0.5 accent-emerald-600 rounded cursor-pointer"
                        />
                        <div>
                          <div className="text-xs font-semibold text-zinc-900">{strat.label}</div>
                          <div className="text-[11px] text-zinc-500">{strat.desc}</div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Generate Answers Toggle */}
              <div className="flex items-center justify-between p-3 rounded-lg border border-zinc-200 bg-zinc-50">
                <div>
                  <div className="text-xs font-medium text-zinc-900 flex items-center gap-1.5">
                    Also write and score answers
                  </div>
                  <div className="text-[11px] text-zinc-500">
                    Uses the AI model to answer every question and checks the citations. Slower, and uses AI credits.
                  </div>
                </div>
                <input
                  type="checkbox"
                  aria-label="Also write and score answers"
                  checked={generateAnswers}
                  onChange={(e) => setGenerateAnswers(e.target.checked)}
                  className="size-4 accent-emerald-600 rounded cursor-pointer"
                />
              </div>

              {/* LLM judge toggle */}
              {generateAnswers && (
                <div className="flex items-center justify-between p-3 rounded-lg border border-zinc-200 bg-zinc-50">
                  <div>
                    <div className="text-xs font-medium text-zinc-900">Let the AI grade each answer</div>
                    <div className="text-[11px] text-zinc-500">
                      A second AI call rates each answer from 1 to 5 for being correct and sticking to the code. Doubles AI usage.
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    aria-label="Let the AI grade each answer"
                    checked={llmJudge}
                    onChange={(e) => setLlmJudge(e.target.checked)}
                    className="size-4 accent-emerald-600 rounded cursor-pointer"
                  />
                </div>
              )}

              {/* Pre-Flight Estimate Card (§14.3) */}
              <div className="p-3.5 rounded-xl border border-zinc-200 bg-zinc-50 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-emerald-800 flex items-center gap-1.5">
                    <Cpu className="size-3.5" />
                    Before you start
                  </span>
                  {isEstimating && <Loader2 className="size-3.5 text-emerald-700 animate-spin" />}
                </div>

                {estimate ? (
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center">
                    <div className="p-2 rounded bg-white border border-emerald-100 shadow-2xs">
                      <div className="text-xs text-zinc-500">AI calls</div>
                      <div className="text-sm font-bold text-zinc-900 mt-0.5 tabular-nums">
                        {estimate.estimated_llm_calls}
                      </div>
                    </div>
                    <div className="p-2 rounded bg-white border border-emerald-100 shadow-2xs">
                      <div className="text-xs text-zinc-500">AI tokens</div>
                      <div className="text-sm font-bold text-zinc-900 mt-0.5 tabular-nums">
                        {estimate.estimated_tokens.toLocaleString()}
                      </div>
                    </div>
                    <div className="p-2 rounded bg-white border border-emerald-100 shadow-2xs">
                      <div className="text-xs text-zinc-500">Cost</div>
                      <div className="font-display text-lg font-semibold text-zinc-950 mt-0.5 tabular-nums">
                        {estimate.estimated_cost_usd === null
                          ? "Unknown"
                          : `$${estimate.estimated_cost_usd.toFixed(4)}`}
                      </div>
                    </div>
                    <div className="p-2 rounded bg-white border border-emerald-100 shadow-2xs">
                      <div className="text-xs text-zinc-500">Time</div>
                      <div className="font-display text-lg font-semibold text-zinc-950 mt-0.5 tabular-nums">
                        ~{estimate.estimated_duration_seconds}s
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-zinc-500 text-center py-2">
                    Working out the estimate…
                  </div>
                )}
              </div>
            </div>

            <div className="flex justify-end gap-3 pt-4 border-t border-zinc-200 mt-4">
              <button
                type="button"
                onClick={() => {
                  setIsNewRunOpen(false);
                  if (onClearPresetBenchmark) onClearPresetBenchmark();
                }}
                className="px-4 py-2 rounded-lg text-sm font-medium text-zinc-600 hover:text-zinc-900 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleStartRun}
                disabled={isStarting || !selectedRepoId || selectedStrategies.length === 0}
                className="flex items-center gap-2 px-4 py-2 bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white rounded-lg text-sm font-medium transition-colors shadow-xs cursor-pointer"
              >
                {isStarting ? (
                  <>
                    <Loader2 className="size-4 animate-spin" />
                    Starting…
                  </>
                ) : (
                  <>
                    <Play className="size-4 fill-current" />
                    Start test run
                  </>
                )}
              </button>
            </div>
          </div>
        </DialogOverlay>
      )}
    </div>
  );
};
