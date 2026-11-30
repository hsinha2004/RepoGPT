import React, { useState, useEffect } from "react";
import {
  ArrowLeft,
  FileSpreadsheet,
  FileText,
  FileCode,
  CheckCircle2,
  XCircle,
  ChevronDown,
  ChevronUp,
  Search,
  GitCompare,
  TrendingUp,
  Percent,
  Timer,
  ShieldCheck,
  Target,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  LineChart,
  Line,
  ReferenceLine,
} from "recharts";
import {
  CalibrationBin,
  EvalQuestionResult,
  EvalRunSummary,
  StrategyMetrics,
} from "./types";
import { getAccessToken, authFetch } from "../../api/client";
import { questionTypeLabel, strategyLabel } from "../../components/plainLanguage";
import { normalizeQuestion, normalizeRun } from "./adapters";

interface RunDetailViewProps {
  runId: string;
  allRuns: EvalRunSummary[];
  onBack: () => void;
  onRerun: (run: EvalRunSummary) => void;
}

export const RunDetailView: React.FC<RunDetailViewProps> = ({
  runId,
  allRuns,
  onBack,
  onRerun,
}) => {
  const [run, setRun] = useState<EvalRunSummary | null>(null);
  const [questions, setQuestions] = useState<EvalQuestionResult[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [selectedStrategy, setSelectedStrategy] = useState<string>("all");
  const [compareRunId, setCompareRunId] = useState<string>("");
  const [expandedQuestionId, setExpandedQuestionId] = useState<string | null>(null);
  const [filterCategory, setFilterCategory] = useState<string>("all");
  const [searchQuestion, setSearchQuestion] = useState<string>("");

  useEffect(() => {
    fetchRunDetail();
    fetchQuestions();
  }, [runId]);

  const fetchRunDetail = async () => {
    setIsLoading(true);
    try {
      const token = getAccessToken();
      const res = await authFetch(`/api/v1/eval/runs/${runId}`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (res.ok) {
        const data = await res.json();
        setRun(normalizeRun(data));
      }
    } catch {
      // Handle network error
    } finally {
      setIsLoading(false);
    }
  };

  const fetchQuestions = async () => {
    try {
      const token = getAccessToken();
      const res = await authFetch(`/api/v1/eval/runs/${runId}/results?limit=500`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (res.ok) {
        const data = await res.json();
        setQuestions((data as Record<string, unknown>[]).map(normalizeQuestion));
      }
    } catch {
      // Handle network error
    }
  };

  const handleExport = (format: "csv" | "markdown" | "json") => {
    const token = getAccessToken();
    const url = `/api/v1/eval/runs/${runId}/export?format=${format}`;
    authFetch(url, {
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
      .then((res) => res.blob())
      .then((blob) => {
        const downloadUrl = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = downloadUrl;
        a.download = `eval_run_${runId}.${format === "markdown" ? "md" : format}`;
        document.body.appendChild(a);
        a.click();
        a.remove();
      });
  };

  if (isLoading || !run) {
    return (
      <div className="py-24 text-center text-zinc-500">Loading evaluation run details...</div>
    );
  }

  const compareRun = allRuns.find((r) => r.id === compareRunId);

  // Determine active strategy metrics to display in KPI cards
  const activeMetricsList = Object.values(run.strategy_metrics || {});
  const activeMetrics: StrategyMetrics | undefined =
    selectedStrategy === "all"
      ? activeMetricsList.reduce(
          (best, cur) => (cur.hit_5 > (best?.hit_5 || 0) ? cur : best),
          activeMetricsList[0]
        )
      : run.strategy_metrics[selectedStrategy];

  // Strategy comparison bar chart data
  const comparisonBarData = Object.entries(run.strategy_metrics || {}).map(
    ([strat, m]) => ({
      strategy: strategyLabel(strat),
      "Right file in top 5 (%)": Number((m.hit_5 * 100).toFixed(1)),
      "Rank score ×100 (MRR)": Number((m.mrr * 100).toFixed(1)),
      "Correct answers (%)": Number((m.answer_correctness * 100).toFixed(1)),
    })
  );

  // Latency breakdown stacked bar chart data
  const latencyStackedData = Object.entries(run.strategy_metrics || {}).map(
    ([strat, m]) => ({
      strategy: strategyLabel(strat),
      "Understanding the question": Number(m.latency_route_p50.toFixed(1)),
      "Searching the code": Number(m.latency_retrieve_p50.toFixed(1)),
      "Double-checking results": Number(m.latency_rerank_p50.toFixed(1)),
      "Writing the answer": Number(m.latency_generate_p50.toFixed(1)),
    })
  );

  // Confidence Calibration Reliability data (for active strategy)
  const calibrationBins: CalibrationBin[] =
    (selectedStrategy === "all"
      ? run.calibration_bins[Object.keys(run.calibration_bins)[0]]
      : run.calibration_bins[selectedStrategy]) || [];

  const calibrationChartData = calibrationBins.map((bin) => ({
    label: bin.range_label,
    Confidence: Number((bin.mean_predicted_confidence * 100).toFixed(1)),
    Accuracy: Number((bin.empirical_accuracy * 100).toFixed(1)),
    Ideal: Number((bin.mean_predicted_confidence * 100).toFixed(1)),
    Count: bin.count,
  }));

  // Per-category breakdown calculation from questions
  const categorySummary: Record<
    string,
    { count: number; hit5Count: number; correctCount: number; mrrSum: number }
  > = {};

  const filteredQuestions = questions.filter((q) => {
    const matchesStrat =
      selectedStrategy === "all" || q.strategy === selectedStrategy;
    const matchesCat =
      filterCategory === "all" || q.category.toLowerCase() === filterCategory.toLowerCase();
    const matchesSearch =
      !searchQuestion ||
      q.query.toLowerCase().includes(searchQuestion.toLowerCase()) ||
      q.question_id.toLowerCase().includes(searchQuestion.toLowerCase());
    return matchesStrat && matchesCat && matchesSearch;
  });

  questions.forEach((q) => {
    if (selectedStrategy !== "all" && q.strategy !== selectedStrategy) return;
    const cat = q.category || "general";
    if (!categorySummary[cat]) {
      categorySummary[cat] = { count: 0, hit5Count: 0, correctCount: 0, mrrSum: 0 };
    }
    categorySummary[cat].count += 1;
    if (q.hit_5 > 0) categorySummary[cat].hit5Count += 1;
    if (q.is_correct) categorySummary[cat].correctCount += 1;
  });

  return (
    <div className="space-y-6">
      {/* Top Header & Actions */}
      <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4 pb-4 border-b border-zinc-200">
        <div>
          <button
            onClick={onBack}
            className="flex items-center gap-1.5 text-xs text-zinc-500 hover:text-zinc-900 transition-colors mb-2 cursor-pointer"
          >
            <ArrowLeft className="size-3.5" />
            Back to all runs
          </button>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold text-zinc-900 text-balance">
              {run.benchmark_name}
            </h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
              {run.status}
            </span>
          </div>
          <p className="text-xs text-zinc-500 mt-1 font-mono tabular-nums">
            Took {run.duration_seconds.toFixed(1)} s •{" "}
            {new Date(run.created_at).toLocaleString()}
          </p>
        </div>

        {/* Toolbar: Comparison & Exports */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Comparison Run Selector */}
          <div className="flex items-center gap-2 bg-white border border-zinc-200 rounded-lg px-2.5 py-1.5 text-xs shadow-xs">
            <GitCompare className="size-3.5 text-zinc-500" />
            <select aria-label="Compare with another run"
              value={compareRunId}
              onChange={(e) => setCompareRunId(e.target.value)}
              className="bg-transparent text-zinc-800 focus:outline-none"
            >
              <option value="">Compare with another run…</option>
              {allRuns
                .filter((r) => r.id !== run.id)
                .map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.benchmark_name} ({r.id.slice(0, 8)})
                  </option>
                ))}
            </select>
          </div>

          {/* Export Dropdown / Buttons */}
          <div className="flex items-center gap-1 bg-white border border-zinc-200 rounded-lg p-1 shadow-xs">
            <button
              onClick={() => handleExport("csv")}
              title="Download as a spreadsheet (CSV)"
              className="px-2.5 py-1 rounded text-xs text-zinc-700 hover:text-zinc-900 hover:bg-zinc-50 transition-colors flex items-center gap-1 cursor-pointer"
            >
              <FileSpreadsheet className="size-3.5 text-emerald-700" />
              CSV
            </button>
            <button
              onClick={() => handleExport("markdown")}
              title="Download as a Markdown report"
              className="px-2.5 py-1 rounded text-xs text-zinc-700 hover:text-zinc-900 hover:bg-zinc-50 transition-colors flex items-center gap-1 cursor-pointer"
            >
              <FileText className="size-3.5 text-blue-600" />
              MD
            </button>
            <button
              onClick={() => handleExport("json")}
              title="Download raw data (JSON)"
              className="px-2.5 py-1 rounded text-xs text-zinc-700 hover:text-zinc-900 hover:bg-zinc-50 transition-colors flex items-center gap-1 cursor-pointer"
            >
              <FileCode className="size-3.5 text-amber-700" />
              JSON
            </button>
          </div>

          <button
            onClick={() => onRerun(run)}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-700 hover:bg-emerald-800 text-white rounded-lg text-xs font-medium transition-colors shadow-xs cursor-pointer"
          >
            Run again
          </button>
        </div>
      </div>

      {/* Strategy Pills Selector */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1">
        <span className="text-xs font-medium text-zinc-500 mr-1">
          Search method
        </span>
        <button
          onClick={() => setSelectedStrategy("all")}
          className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
            selectedStrategy === "all"
              ? "bg-emerald-700 text-white shadow-xs"
              : "bg-white border border-zinc-200 text-zinc-600 hover:text-zinc-900 shadow-xs"
          }`}
        >
          Best of all methods
        </button>
        {run.strategies?.map((strat) => (
          <button
            key={strat}
            onClick={() => setSelectedStrategy(strat)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
              selectedStrategy === strat
                ? "bg-emerald-700 text-white shadow-xs"
                : "bg-white border border-zinc-200 text-zinc-600 hover:text-zinc-900 shadow-xs"
            }`}
          >
            {strategyLabel(strat)}
          </button>
        ))}
      </div>

      {/* KPI Cards Grid (§14.2) */}
      {activeMetrics && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <div className="bg-white border border-zinc-200 rounded-xl p-3.5 shadow-xs">
            <div className="text-xs text-zinc-500 flex items-center gap-1">
              <Target className="w-3.5 h-3.5 text-emerald-700" />
              Right file in top 5
            </div>
            <div className="text-2xl font-bold text-zinc-900 mt-1">
              {(activeMetrics.hit_5 * 100).toFixed(1)}%
            </div>
            <div className="text-[11px] text-zinc-500 mt-0.5">
              First place {(activeMetrics.hit_1 * 100).toFixed(0)}% · top 10{" "}
              {(activeMetrics.hit_10 * 100).toFixed(0)}%
            </div>
            <div className="text-[11px] text-zinc-500 font-mono">Hit@5</div>
          </div>

          <div className="bg-white border border-zinc-200 rounded-xl p-3.5 shadow-xs">
            <div className="text-xs text-zinc-500 flex items-center gap-1">
              <TrendingUp className="w-3.5 h-3.5 text-indigo-600" />
              How high it ranks
            </div>
            <div className="text-2xl font-bold text-zinc-900 mt-1">
              {activeMetrics.mrr.toFixed(3)}
            </div>
            <div className="text-[11px] text-zinc-500 mt-0.5">1.0 means the right file is always first</div>
            <div className="text-[11px] text-zinc-500 font-mono">MRR</div>
          </div>

          <div className="bg-white border border-zinc-200 rounded-xl p-3.5 shadow-xs">
            <div className="text-xs text-zinc-500 flex items-center gap-1">
              <Percent className="w-3.5 h-3.5 text-purple-600" />
              Order of results
            </div>
            <div className="text-2xl font-bold text-zinc-900 mt-1">
              {activeMetrics.ndcg_5.toFixed(3)}
            </div>
            <div className="text-[11px] text-zinc-500 mt-0.5">
              1.0 means best files come first · top 10: {activeMetrics.ndcg_10.toFixed(3)}
            </div>
            <div className="text-[11px] text-zinc-500 font-mono">nDCG@5</div>
          </div>

          <div className="bg-white border border-zinc-200 rounded-xl p-3.5 shadow-xs">
            <div className="text-xs text-zinc-500 flex items-center gap-1">
              <ShieldCheck className="w-3.5 h-3.5 text-cyan-700" />
              Citations point to real code
            </div>
            <div className="text-2xl font-bold text-zinc-900 mt-1">
              {(activeMetrics.citation_validity * 100).toFixed(1)}%
            </div>
            <div className="text-[11px] text-zinc-500 mt-0.5">
              Right files cited {(activeMetrics.citation_precision * 100).toFixed(0)}% · needed files cited{" "}
              {(activeMetrics.citation_recall * 100).toFixed(0)}%
            </div>
            <div className="text-[11px] text-zinc-500 font-mono">Citation validity, precision, recall</div>
          </div>

          <div className="bg-white border border-zinc-200 rounded-xl p-3.5 shadow-xs">
            <div className="text-xs text-zinc-500 flex items-center gap-1">
              Correct answers
            </div>
            <div className="text-2xl font-bold text-zinc-900 mt-1">
              {(activeMetrics.answer_correctness * 100).toFixed(1)}%
            </div>
            <div className="text-[11px] text-zinc-500 mt-0.5">
              Key facts mentioned {(activeMetrics.must_mention_coverage * 100).toFixed(0)}%
            </div>
            <div className="text-[11px] text-zinc-500 font-mono">Answer accuracy</div>
          </div>

          <div className="bg-white border border-zinc-200 rounded-xl p-3.5 shadow-xs">
            <div className="text-xs text-zinc-500 flex items-center gap-1">
              <Timer className="w-3.5 h-3.5 text-rose-700" />
              Confidence error
            </div>
            <div className="text-2xl font-bold text-zinc-900 mt-1">
              {activeMetrics.ece.toFixed(3)}
            </div>
            <div className="text-[11px] text-zinc-500 mt-0.5">
              Lower is better · usual time {activeMetrics.latency_p50.toFixed(0)} ms
            </div>
            <div className="text-[11px] text-zinc-500 font-mono">
              ECE · Brier {activeMetrics.brier_score.toFixed(3)} · p50 latency
            </div>
          </div>
        </div>
      )}

      {/* Comparison Delta View (when comparison run is picked) */}
      {compareRun && (
        <div className="p-4 bg-emerald-50/50 border border-emerald-200 rounded-xl space-y-3 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold text-emerald-800 flex items-center gap-1.5">
              <GitCompare className="size-3.5" />
              Compared with {compareRun.benchmark_name}
            </h3>
            <button
              onClick={() => setCompareRunId("")}
              className="text-xs text-zinc-500 hover:text-zinc-900 cursor-pointer"
            >
              Clear comparison
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-zinc-600 border-b border-emerald-200">
                <tr>
                  <th className="py-2 px-3">Metric</th>
                  <th className="py-2 px-3">This run</th>
                  <th className="py-2 px-3">Other run</th>
                  <th className="py-2 px-3">Change</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-emerald-100">
                {activeMetrics && (
                  <>
                    {(() => {
                      const cMetrics =
                        selectedStrategy === "all"
                          ? Object.values(compareRun.strategy_metrics || {})[0]
                          : compareRun.strategy_metrics[selectedStrategy];

                      const renderDelta = (val1: number, val2: number | undefined, isPct = false) => {
                        if (val2 === undefined) return "—";
                        const diff = val1 - val2;
                        const isPositive = diff >= 0;
                        const formatted = isPct
                          ? `${(diff * 100).toFixed(1)}%`
                          : diff.toFixed(3);
                        return (
                          <span
                            className={
                              isPositive ? "text-emerald-700 font-semibold" : "text-rose-700 font-semibold"
                            }
                          >
                            {isPositive ? `+${formatted}` : formatted}
                          </span>
                        );
                      };

                      return (
                        <>
                          <tr>
                            <td className="py-2 px-3 font-medium text-zinc-900">Right file in top 5 <span className="font-mono font-normal text-zinc-500">Hit@5</span></td>
                            <td className="py-2 px-3 text-zinc-800 font-mono">
                              {(activeMetrics.hit_5 * 100).toFixed(1)}%
                            </td>
                            <td className="py-2 px-3 text-zinc-600 font-mono">
                              {cMetrics ? `${(cMetrics.hit_5 * 100).toFixed(1)}%` : "—"}
                            </td>
                            <td className="py-2 px-3 font-mono">
                              {renderDelta(activeMetrics.hit_5, cMetrics?.hit_5, true)}
                            </td>
                          </tr>
                          <tr>
                            <td className="py-2 px-3 font-medium text-zinc-900">How high it ranks <span className="font-mono font-normal text-zinc-500">MRR</span></td>
                            <td className="py-2 px-3 text-zinc-800 font-mono">
                              {activeMetrics.mrr.toFixed(3)}
                            </td>
                            <td className="py-2 px-3 text-zinc-600 font-mono">
                              {cMetrics ? cMetrics.mrr.toFixed(3) : "—"}
                            </td>
                            <td className="py-2 px-3 font-mono">
                              {renderDelta(activeMetrics.mrr, cMetrics?.mrr, false)}
                            </td>
                          </tr>
                          <tr>
                            <td className="py-2 px-3 font-medium text-zinc-900">Correct answers</td>
                            <td className="py-2 px-3 text-zinc-800 font-mono">
                              {(activeMetrics.answer_correctness * 100).toFixed(1)}%
                            </td>
                            <td className="py-2 px-3 text-zinc-600 font-mono">
                              {cMetrics ? `${(cMetrics.answer_correctness * 100).toFixed(1)}%` : "—"}
                            </td>
                            <td className="py-2 px-3 font-mono">
                              {renderDelta(activeMetrics.answer_correctness, cMetrics?.answer_correctness, true)}
                            </td>
                          </tr>
                          <tr>
                            <td className="py-2 px-3 font-medium text-zinc-900">Confidence error, lower is better <span className="font-mono font-normal text-zinc-500">ECE</span></td>
                            <td className="py-2 px-3 text-zinc-800 font-mono">
                              {activeMetrics.ece.toFixed(3)}
                            </td>
                            <td className="py-2 px-3 text-zinc-600 font-mono">
                              {cMetrics ? cMetrics.ece.toFixed(3) : "—"}
                            </td>
                            <td className="py-2 px-3 font-mono">
                              {renderDelta(activeMetrics.ece, cMetrics?.ece, false)}
                            </td>
                          </tr>
                        </>
                      );
                    })()}
                  </>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Strategy Performance Comparison Bar Chart */}
        <div className="bg-white border border-zinc-200 rounded-xl p-5 space-y-4 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-zinc-900">Search methods compared</h3>
            <span className="text-[11px] text-zinc-500">Higher is better</span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comparisonBarData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e4e4e7" />
                <XAxis dataKey="strategy" stroke="#71717a" fontSize={11} />
                <YAxis stroke="#71717a" fontSize={11} domain={[0, 100]} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#ffffff", borderColor: "#e4e4e7", color: "#18181b", fontSize: "12px", boxShadow: "0 1px 3px rgba(0,0,0,0.1)" }}
                />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Bar dataKey="Right file in top 5 (%)" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Rank score ×100 (MRR)" fill="#6366f1" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Correct answers (%)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Stage Latency Breakdown Stacked Bar Chart */}
        <div className="bg-white border border-zinc-200 rounded-xl p-5 space-y-4 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-zinc-900">Where the time goes</h3>
            <span className="text-[11px] text-zinc-500">Usual time per question, in milliseconds</span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={latencyStackedData} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e4e4e7" />
                <XAxis dataKey="strategy" stroke="#71717a" fontSize={11} />
                <YAxis stroke="#71717a" fontSize={11} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#ffffff", borderColor: "#e4e4e7", color: "#18181b", fontSize: "12px", boxShadow: "0 1px 3px rgba(0,0,0,0.1)" }}
                />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Bar dataKey="Understanding the question" stackId="a" fill="#0284c7" />
                <Bar dataKey="Searching the code" stackId="a" fill="#6366f1" />
                <Bar dataKey="Double-checking results" stackId="a" fill="#a855f7" />
                <Bar dataKey="Writing the answer" stackId="a" fill="#f43f5e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Confidence Calibration Reliability Diagram */}
        <div className="bg-white border border-zinc-200 rounded-xl p-5 space-y-4 lg:col-span-2 shadow-xs">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-zinc-900">
                Is the confidence score honest?
              </h3>
              <p className="text-xs text-zinc-500 max-w-2xl text-pretty">
                Answers are grouped by how confident RepoGPT was. When the score is honest, the
                green line (how many were actually correct) follows the dotted line.
                <span className="font-mono"> Reliability diagram</span>
              </p>
            </div>
            <div className="text-xs font-mono text-zinc-500">
              ECE {activeMetrics?.ece.toFixed(3)} · Brier {activeMetrics?.brier_score.toFixed(3)}
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={calibrationChartData} margin={{ top: 10, right: 20, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e4e4e7" />
                <XAxis dataKey="label" stroke="#71717a" fontSize={11} />
                <YAxis stroke="#71717a" fontSize={11} domain={[0, 100]} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#ffffff", borderColor: "#e4e4e7", color: "#18181b", fontSize: "12px", boxShadow: "0 1px 3px rgba(0,0,0,0.1)" }}
                />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <ReferenceLine stroke="#d4d4d8" strokeDasharray="4 4" />
                <Line
                  type="monotone"
                  dataKey="Ideal"
                  stroke="#a1a1aa"
                  strokeDasharray="4 4"
                  name="Perfectly honest"
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="Accuracy"
                  stroke="#10b981"
                  strokeWidth={2}
                  name="Actually correct (%)"
                  dot={{ r: 4, fill: "#10b981" }}
                />
                <Line
                  type="monotone"
                  dataKey="Confidence"
                  stroke="#6366f1"
                  strokeWidth={2}
                  name="Average confidence (%)"
                  dot={{ r: 4, fill: "#6366f1" }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Per-Category Performance Table */}
      <div className="bg-white border border-zinc-200 rounded-xl overflow-hidden space-y-0 shadow-xs">
        <div className="px-5 py-3 border-b border-zinc-200 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-zinc-900">Results by question type</h3>
          <span className="text-xs text-zinc-500">
            {Object.keys(categorySummary).length} types
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-500 text-xs">
              <tr>
                <th className="py-2.5 px-4">Category</th>
                <th className="py-2.5 px-4">Questions</th>
                <th className="py-2.5 px-4">Right file in top 5</th>
                <th className="py-2.5 px-4">Correct answers</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200">
              {Object.entries(categorySummary).map(([cat, stats]) => (
                <tr key={cat} className="hover:bg-zinc-50">
                  <td className="py-2.5 px-4 font-medium text-zinc-900 capitalize">{cat}</td>
                  <td className="py-2.5 px-4 text-zinc-700 font-mono tabular-nums">{stats.count}</td>
                  <td className="py-2.5 px-4 font-mono text-emerald-700 tabular-nums">
                    {stats.count > 0
                      ? `${((stats.hit5Count / stats.count) * 100).toFixed(1)}%`
                      : "—"}
                  </td>
                  <td className="py-2.5 px-4 font-mono text-emerald-700 tabular-nums">
                    {stats.count > 0
                      ? `${((stats.correctCount / stats.count) * 100).toFixed(1)}%`
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Per-Question Drill-Down Table */}
      <div className="bg-white border border-zinc-200 rounded-xl overflow-hidden space-y-0 shadow-xs">
        <div className="p-4 border-b border-zinc-200 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-zinc-900 text-balance">Every question</h3>
            <p className="text-xs text-zinc-500 text-pretty">
              Click a row to see what was found and how it was answered.
            </p>
          </div>

          <div className="flex items-center gap-2 w-full sm:w-auto">
            <div className="relative flex-1 sm:w-56">
              <Search className="size-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
              <input aria-label="Search questions"
                type="text"
                placeholder="Search questions…"
                value={searchQuestion}
                onChange={(e) => setSearchQuestion(e.target.value)}
                className="w-full bg-white border border-zinc-200 rounded-lg pl-8 pr-3 py-1.5 text-xs text-zinc-900 placeholder:text-zinc-500 focus:outline-none focus:border-emerald-500 shadow-xs"
              />
            </div>

            <select aria-label="Filter questions by category"
              value={filterCategory}
              onChange={(e) => setFilterCategory(e.target.value)}
              className="bg-white border border-zinc-200 rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 focus:outline-none focus:border-emerald-500 shadow-xs"
            >
              <option value="all">All types</option>
              {Object.keys(categorySummary).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-500 text-xs">
              <tr>
                <th className="py-2.5 px-4">ID</th>
                <th className="py-2.5 px-4">Type</th>
                <th className="py-2.5 px-4">Question</th>
                <th className="py-2.5 px-4">Method</th>
                <th className="py-2.5 px-4">Right file in top 5</th>
                <th className="py-2.5 px-4">Citations</th>
                <th className="py-2.5 px-4">Correct</th>
                <th className="py-2.5 px-4">Confidence</th>
                <th className="py-2.5 px-4">Time</th>
                <th className="py-2.5 px-4 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200">
              {filteredQuestions.map((q) => {
                const isExpanded = expandedQuestionId === `${q.question_id}_${q.strategy}`;
                return (
                  <React.Fragment key={`${q.question_id}_${q.strategy}`}>
                    <tr
                      onClick={() =>
                        setExpandedQuestionId(isExpanded ? null : `${q.question_id}_${q.strategy}`)
                      }
                      className="hover:bg-zinc-50 cursor-pointer transition-colors"
                    >
                      <td className="py-2.5 px-4 font-mono text-zinc-500 tabular-nums">{q.question_id}</td>
                      <td className="py-2.5 px-4">
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-zinc-100 text-zinc-700 border border-zinc-200">
                          {q.category}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 max-w-xs truncate font-medium text-zinc-900">
                        {q.query}
                      </td>
                      <td className="py-2.5 px-4 text-zinc-600">{strategyLabel(q.strategy)}</td>
                      <td className="py-2.5 px-4 font-mono">
                        {q.hit_5 > 0 ? (
                          <span className="text-emerald-700 font-semibold">Yes</span>
                        ) : (
                          <span className="text-rose-700 font-semibold">No</span>
                        )}
                      </td>
                      <td className="py-2.5 px-4 font-mono">
                        {q.citations?.length > 0 ? (
                          <span className="text-blue-600 tabular-nums">{q.citations.length} cited</span>
                        ) : (
                          <span className="text-zinc-500">None</span>
                        )}
                      </td>
                      <td className="py-2.5 px-4">
                        {q.is_correct ? (
                          <span className="flex items-center gap-1 text-emerald-700 font-medium">
                            <CheckCircle2 className="size-3.5" /> Correct
                          </span>
                        ) : (
                          <span className="flex items-center gap-1 text-zinc-500">
                            <XCircle className="size-3.5" /> Incorrect
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-4 font-mono text-zinc-800 tabular-nums">
                        {(q.confidence_score * 100).toFixed(0)}%
                      </td>
                      <td className="py-2.5 px-4 font-mono text-zinc-500 tabular-nums">
                        {q.latency_ms.toFixed(0)} ms
                      </td>
                      <td className="py-2.5 px-4 text-right">
                        {isExpanded ? (
                          <ChevronUp className="size-4 text-zinc-500 inline" />
                        ) : (
                          <ChevronDown className="size-4 text-zinc-500 inline" />
                        )}
                      </td>
                    </tr>

                    {/* Expanded Detail Row */}
                    {isExpanded && (
                      <tr className="bg-zinc-50 border-b border-zinc-200">
                        <td colSpan={10} className="p-4 space-y-3">
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            <div>
                              <div className="text-xs font-semibold text-zinc-700 mb-1">
                                Answer
                              </div>
                              <div className="p-3 bg-white border border-zinc-200 rounded-lg text-xs text-zinc-800 leading-relaxed font-sans shadow-2xs">
                                {q.answer || "This run did not generate answers."}
                              </div>
                            </div>
                            <div className="space-y-2">
                              <div className="text-xs font-semibold text-zinc-700">
                                How it was answered
                              </div>
                              <div className="p-3 bg-white border border-zinc-200 rounded-lg text-xs space-y-1.5 font-mono shadow-2xs">
                                <div>
                                  <span className="text-zinc-500">Question type:</span>{" "}
                                  <span className="text-zinc-900">{questionTypeLabel(q.predicted_intent)}</span>
                                </div>
                                <div>
                                  <span className="text-zinc-500">Sources cited:</span>{" "}
                                  <span className="text-blue-600">
                                    {q.citations?.join(", ") || "None"}
                                  </span>
                                </div>
                                <div>
                                  <span className="text-zinc-500">Citations valid:</span>{" "}
                                  <span className="text-emerald-700">
                                    {(q.citation_validity * 100).toFixed(1)}%
                                  </span>
                                </div>
                                <div>
                                  <span className="text-zinc-500">Key facts mentioned:</span>{" "}
                                  <span className="text-amber-700">
                                    {(q.must_mention_coverage * 100).toFixed(1)}%
                                  </span>
                                </div>
                              </div>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
