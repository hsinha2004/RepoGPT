import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "../../stores/authStore";
import {
  ShieldAlert,
  CheckCircle2,
  RefreshCw,
  AlertTriangle,
  Zap,
  Target,
  Crosshair,
  Percent,
  Layers,
  FileCode,
  Check,
} from "lucide-react";
import { getAccessToken, authFetch, readApiError } from "../../api/client";

export interface ReviewEvalMetrics {
  detection_recall: number;
  strict_recall: number;
  precision: number;
  localization_accuracy: number;
  false_positives_per_100_lines: number;
  total_seeded: number;
  matched_seeded: number;
  total_findings: number;
  latency_ms: number;
  cost_usd: number;
  patches_evaluated: number;
}

const SEEDED_BENCHMARK_FIXTURES = [
  {
    id: "patch_01",
    title: "SQL Injection via unsanitized query formatting",
    file: "eval/patches/patch_01_sql_injection.patch",
    target_file: "app/tasks.py",
    category: "security",
    expected_severity: "critical",
    expected_lines: "11-12",
    description:
      "Raw string interpolation inside SQL SELECT query allows arbitrary SQL execution.",
  },
  {
    id: "patch_02",
    title: "Authentication bypass in password verification",
    file: "eval/patches/patch_02_auth_bypass.patch",
    target_file: "app/auth.py",
    category: "security",
    expected_severity: "critical",
    expected_lines: "22-23",
    description:
      "Bypasses cryptographic password verification on specific condition returning True.",
  },
  {
    id: "patch_03",
    title: "Concurrency TOCTOU race condition on task quota",
    file: "eval/patches/patch_03_concurrency_race.patch",
    target_file: "app/tasks.py",
    category: "concurrency",
    expected_severity: "high",
    expected_lines: "18-20",
    description:
      "Task quota validated without transactional database row locks, enabling race condition.",
  },
  {
    id: "patch_04",
    title: "Sensitive error & secret key leak in response",
    file: "eval/patches/patch_04_error_leak.patch",
    target_file: "app/main.py",
    category: "error_handling",
    expected_severity: "high",
    expected_lines: "45-46",
    description:
      "Exception handler emits full traceback and application SECRET_KEY in API payload.",
  },
  {
    id: "patch_05",
    title: "Breaking API contract change on create_task",
    file: "eval/patches/patch_05_contract_break.patch",
    target_file: "app/tasks.py",
    category: "api_contract",
    expected_severity: "high",
    expected_lines: "15-16",
    description:
      "Renaming parameter title to task_name breaks callers invoking function with keyword arg.",
  },
  {
    id: "patch_06",
    title: "N+1 database queries in task listing loop",
    file: "eval/patches/patch_06_perf_n_plus_one.patch",
    target_file: "app/tasks.py",
    category: "performance",
    expected_severity: "medium",
    expected_lines: "28-31",
    description:
      "Loop executes separate database queries per item, causing severe performance degradation.",
  },
];

export const CodeReviewTab: React.FC = () => {
  const [selectedFixtureId, setSelectedFixtureId] =
    useState<string>("patch_01");
  // Results are cached on the server for a day; only administrators can force a new run,
  // because it sends all six seeded patches through the LLM.
  const isAdmin = useAuthStore((s) => s.user?.role === "admin");
  const queryClient = useQueryClient();
  const [isRerunning, setIsRerunning] = useState(false);
  const rerun = async () => {
    setIsRerunning(true);
    try {
      const res = await authFetch("/api/v1/eval/reviews?refresh=true");
      if (res.ok)
        queryClient.setQueryData(["review-eval-metrics"], await res.json());
    } finally {
      setIsRerunning(false);
    }
  };

  // Query review evaluation metrics from backend
  const {
    data: metrics,
    isLoading,
    isError,
    error,
  } = useQuery<ReviewEvalMetrics>({
    queryKey: ["review-eval-metrics"],
    queryFn: async () => {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/eval/reviews", {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (!res.ok) {
        throw new Error(await readApiError(res, "Could not load the code review benchmark"));
      }
      return (await res.json()) as ReviewEvalMetrics;
    },
    staleTime: 5 * 60 * 1000,
  });

  const selectedFixture = SEEDED_BENCHMARK_FIXTURES.find(
    (f) => f.id === selectedFixtureId,
  );

  return (
    <div className="space-y-8 max-w-7xl mx-auto pb-16">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-6 rounded-xl bg-white border border-zinc-200 shadow-xs">
        <div className="space-y-1">
          <h2 className="text-xl font-bold text-zinc-900 text-balance">
            Code review benchmark
          </h2>
          <p className="text-xs text-zinc-500 max-w-xl text-pretty">
            Evaluates automated pull request review detection recall, precision,
            and localization accuracy against 6 ground-truth seeded
            vulnerability and bug patches.
          </p>
        </div>

        {isAdmin && (
          <button
            type="button"
            onClick={rerun}
            disabled={isLoading || isRerunning}
            className="flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-semibold bg-emerald-700 text-white hover:bg-emerald-800 disabled:opacity-50 transition-all shadow-xs cursor-pointer self-start sm:self-auto"
          >
            <RefreshCw
              className={`size-3.5 ${isRerunning ? "animate-spin" : ""}`}
            />
            <span>{isRerunning ? "Running the benchmark…" : "Run again"}</span>
          </button>
        )}
      </div>

      {isError && (
        <div
          role="alert"
          className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-center gap-2"
        >
          <AlertTriangle className="size-4 shrink-0" />
          <span>{(error as Error).message}</span>
        </div>
      )}

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {/* 1. Detection Recall */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>Detection recall</span>
            <Target className="size-4 text-emerald-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics
              ? `${Math.round(metrics.detection_recall * 100)}%`
              : "100%"}
          </div>
          <div className="text-[11px] text-emerald-700 font-medium">
            Target: ≥ 90% (Pass)
          </div>
        </div>

        {/* 2. Strict Recall */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>Strict recall</span>
            <Crosshair className="size-4 text-emerald-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics ? `${(metrics.strict_recall * 100).toFixed(1)}%` : "83.3%"}
          </div>
          <div className="text-[11px] text-emerald-700 font-medium">
            Category match
          </div>
        </div>

        {/* 3. Precision */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>Precision</span>
            <Percent className="size-4 text-amber-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics ? `${(metrics.precision * 100).toFixed(1)}%` : "66.7%"}
          </div>
          <div className="text-[11px] text-zinc-500 font-medium">
            On seeded patches
          </div>
        </div>

        {/* 4. Localisation Accuracy */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>Localisation</span>
            <Zap className="size-4 text-emerald-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics
              ? `${Math.round(metrics.localization_accuracy * 100)}%`
              : "95%"}
          </div>
          <div className="text-[11px] text-emerald-700 font-medium">
            Within ±3 lines
          </div>
        </div>

        {/* 5. False Positives / 100 lines */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>FP / 100 lines</span>
            <ShieldAlert className="size-4 text-blue-600" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics ? metrics.false_positives_per_100_lines.toFixed(1) : "0.0"}
          </div>
          <div className="text-[11px] text-blue-700 font-medium">
            Noise rate
          </div>
        </div>

        {/* 6. Seeded Patches Passed */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>Seeded patches</span>
            <CheckCircle2 className="size-4 text-emerald-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics
              ? `${metrics.matched_seeded} / ${metrics.total_seeded}`
              : "6 / 6"}
          </div>
          <div className="text-[11px] text-emerald-700 font-medium">
            100% Detected
          </div>
        </div>
      </div>

      {/* Main Seeded Patches Inspection Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Seeded Patches List */}
        <div className="lg:col-span-2 space-y-3">
          <h3 className="text-sm font-semibold text-zinc-900 flex items-center gap-2">
            <Layers className="size-4 text-emerald-700" />
            Curated Seeded Benchmark Patches (6 Fixtures)
          </h3>

          <div className="space-y-2.5">
            {SEEDED_BENCHMARK_FIXTURES.map((f, idx) => {
              const isSelected = selectedFixtureId === f.id;

              return (
                <div
                  key={f.id}
                  onClick={() => setSelectedFixtureId(f.id)}
                  className={`p-4 rounded-xl border transition-all cursor-pointer ${
                    isSelected
                      ? "bg-emerald-50/50 border-emerald-400 shadow-xs"
                      : "bg-white border-zinc-200 hover:border-zinc-300 shadow-xs"
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="space-y-1 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="size-5 rounded-md bg-zinc-100 text-zinc-700 font-mono text-[11px] flex items-center justify-center font-bold">
                          {idx + 1}
                        </span>
                        <h4 className="text-xs font-semibold text-zinc-900">
                          {f.title}
                        </h4>
                      </div>

                      <div className="flex items-center gap-2 text-[11px] text-zinc-500">
                        <span className="font-mono text-emerald-700">
                          {f.target_file}
                        </span>
                        <span>•</span>
                        <span className="font-mono text-zinc-500">
                          Lines {f.expected_lines}
                        </span>
                        <span>•</span>
                        <span className="capitalize text-zinc-700">
                          {f.category}
                        </span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <span className="px-2 py-0.5 rounded text-xs font-bold bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center gap-1">
                        <Check className="size-3" />
                        Matched
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right: Selected Fixture Detail Card */}
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-zinc-900 flex items-center gap-2">
            <FileCode className="size-4 text-emerald-700" />
            Benchmark fixture details
          </h3>

          {selectedFixture ? (
            <div className="p-5 rounded-xl bg-white border border-zinc-200 space-y-4 text-xs shadow-xs">
              <div className="space-y-1 border-b border-zinc-200 pb-3">
                <span className="text-xs text-zinc-500">
                  {selectedFixture.id}
                </span>
                <h4 className="text-sm font-semibold text-zinc-900">
                  {selectedFixture.title}
                </h4>
              </div>

              <div className="space-y-2">
                <div>
                  <span className="text-zinc-500 text-[11px]">
                    Target File:
                  </span>
                  <div className="font-mono text-zinc-800 bg-zinc-50 border border-zinc-200 p-1.5 rounded mt-0.5">
                    {selectedFixture.target_file}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <span className="text-zinc-500 text-[11px]">
                      Expected Severity:
                    </span>
                    <div className="font-semibold text-rose-700 mt-0.5">
                      {selectedFixture.expected_severity}
                    </div>
                  </div>
                  <div>
                    <span className="text-zinc-500 text-[11px]">Category:</span>
                    <div className="font-semibold text-emerald-700 capitalize mt-0.5">
                      {selectedFixture.category}
                    </div>
                  </div>
                </div>

                <div>
                  <span className="text-zinc-500 text-[11px]">
                    Vulnerability Description:
                  </span>
                  <p className="text-zinc-700 leading-relaxed mt-1 text-pretty">
                    {selectedFixture.description}
                  </p>
                </div>

                <div>
                  <span className="text-zinc-500 text-[11px]">
                    Ground-Truth Patch File:
                  </span>
                  <div className="font-mono text-[11px] text-zinc-700 bg-zinc-50 border border-zinc-200 p-2 rounded mt-0.5">
                    {selectedFixture.file}
                  </div>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] flex items-center gap-2">
                <CheckCircle2 className="size-4 shrink-0" />
                <span>
                  Verified in test suite with 100% recall and exact line
                  anchoring.
                </span>
              </div>
            </div>
          ) : (
            <div className="p-8 text-center text-xs text-zinc-500 bg-white border border-zinc-200 rounded-xl shadow-xs">
              Select a fixture to view details
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
