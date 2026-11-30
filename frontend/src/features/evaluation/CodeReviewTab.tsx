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

// The six test patches in eval/patches (see expected.yaml): each one adds a known bug
// to the TaskFlow sample app, and a good review must point at it.
const SEEDED_BENCHMARK_FIXTURES = [
  {
    id: "patch_01",
    title: "SQL injection",
    file: "eval/patches/patch_01_sql_injection.patch",
    target_file: "backend/app/tasks/repository.py",
    category: "Security",
    expected_severity: "Critical",
    expected_lines: "60-63",
    description:
      "User input is glued straight into a database query, so an attacker could run their own SQL.",
  },
  {
    id: "patch_02",
    title: "Login check can be skipped",
    file: "eval/patches/patch_02_auth_bypass.patch",
    target_file: "backend/app/auth/security.py",
    category: "Security",
    expected_severity: "Critical",
    expected_lines: "16-18",
    description: "An empty or magic password is accepted, so anyone could sign in.",
  },
  {
    id: "patch_03",
    title: "Two requests at once break the task limit",
    file: "eval/patches/patch_03_concurrency_race.patch",
    target_file: "backend/app/tasks/service.py",
    category: "Concurrency",
    expected_severity: "High",
    expected_lines: "18-21",
    description:
      "The task limit is checked without a lock, so two requests at the same moment can both get through.",
  },
  {
    id: "patch_04",
    title: "Error message leaks secrets",
    file: "eval/patches/patch_04_error_leak.patch",
    target_file: "backend/app/auth/routes.py",
    category: "Error handling",
    expected_severity: "High",
    expected_lines: "46-48",
    description: "When something fails, the full error and the app's secret key are sent to the user.",
  },
  {
    id: "patch_05",
    title: "Renamed parameter breaks callers",
    file: "eval/patches/patch_05_contract_break.patch",
    target_file: "backend/app/tasks/service.py",
    category: "API contract",
    expected_severity: "High",
    expected_lines: "10-15",
    description:
      "create_task's title parameter is renamed to task_name, but the routes still pass title.",
  },
  {
    id: "patch_06",
    title: "One database query per task (N+1)",
    file: "eval/patches/patch_06_perf_n_plus_one.patch",
    target_file: "backend/app/tasks/routes.py",
    category: "Performance",
    expected_severity: "Medium",
    expected_lines: "45-52",
    description:
      "Listing tasks runs a separate user lookup for every task, which gets slow as the list grows.",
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
            How well do reviews catch bugs?
          </h2>
          <p className="text-xs text-zinc-500 max-w-xl text-pretty">
            We add six known bugs to the sample app, one per patch, and check whether the
            automatic review finds each one at the right lines.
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
            <span>Bugs found</span>
            <Target className="size-4 text-emerald-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics ? `${Math.round(metrics.detection_recall * 100)}%` : "—"}
          </div>
          <div className="text-[11px] text-zinc-500">
            {metrics
              ? metrics.detection_recall >= 0.9
                ? "Meets the 90% goal"
                : "Below the 90% goal"
              : "Goal: 90% or more"}
            <span className="block font-mono">Detection recall</span>
          </div>
        </div>

        {/* 2. Strict Recall */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>Found with the right bug type</span>
            <Crosshair className="size-4 text-emerald-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics ? `${(metrics.strict_recall * 100).toFixed(1)}%` : "—"}
          </div>
          <div className="text-[11px] text-zinc-500">
            e.g. a security bug reported as security
            <span className="block font-mono">Strict recall</span>
          </div>
        </div>

        {/* 3. Precision */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>Comments that were real bugs</span>
            <Percent className="size-4 text-amber-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics ? `${(metrics.precision * 100).toFixed(1)}%` : "—"}
          </div>
          <div className="text-[11px] text-zinc-500">
            The rest pointed at code that was fine
            <span className="block font-mono">Precision</span>
          </div>
        </div>

        {/* 4. Localisation Accuracy */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>Pointed at the right lines</span>
            <Zap className="size-4 text-emerald-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics ? `${Math.round(metrics.localization_accuracy * 100)}%` : "—"}
          </div>
          <div className="text-[11px] text-zinc-500">
            Within 3 lines of the bug
            <span className="block font-mono">Localisation accuracy</span>
          </div>
        </div>

        {/* 5. False Positives / 100 lines */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>False alarms</span>
            <ShieldAlert className="size-4 text-blue-600" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics ? metrics.false_positives_per_100_lines.toFixed(1) : "—"}
          </div>
          <div className="text-[11px] text-zinc-500">
            Per 100 changed lines, lower is better
            <span className="block font-mono">False positives / 100 lines</span>
          </div>
        </div>

        {/* 6. Seeded Patches Passed */}
        <div className="p-4 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-1.5">
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>Patches caught</span>
            <CheckCircle2 className="size-4 text-emerald-700" />
          </div>
          <div className="text-2xl font-bold text-zinc-900 tabular-nums">
            {metrics ? `${metrics.matched_seeded} / ${metrics.total_seeded}` : "—"}
          </div>
          <div className="text-[11px] text-zinc-500">
            {metrics ? `${metrics.total_findings} review comments in total` : "Not measured yet"}
          </div>
        </div>
      </div>

      {/* Main Seeded Patches Inspection Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Seeded Patches List */}
        <div className="lg:col-span-2 space-y-3">
          <h3 className="text-sm font-semibold text-zinc-900 flex items-center gap-2">
            <Layers className="size-4 text-emerald-700" />
            The six test patches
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
                        <span className="text-zinc-700">{f.category}</span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <span className="px-2 py-0.5 rounded text-[11px] font-medium bg-zinc-100 text-zinc-700 border border-zinc-200">
                        {f.expected_severity}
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
            About this patch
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
                    Changed file
                  </span>
                  <div className="font-mono text-zinc-800 bg-zinc-50 border border-zinc-200 p-1.5 rounded mt-0.5">
                    {selectedFixture.target_file}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <span className="text-zinc-500 text-[11px]">
                      How serious
                    </span>
                    <div className="font-semibold text-rose-700 mt-0.5">
                      {selectedFixture.expected_severity}
                    </div>
                  </div>
                  <div>
                    <span className="text-zinc-500 text-[11px]">Bug type</span>
                    <div className="font-semibold text-emerald-700 mt-0.5">
                      {selectedFixture.category}
                    </div>
                  </div>
                </div>

                <div>
                  <span className="text-zinc-500 text-[11px]">
                    What's wrong
                  </span>
                  <p className="text-zinc-700 leading-relaxed mt-1 text-pretty">
                    {selectedFixture.description}
                  </p>
                </div>

                <div>
                  <span className="text-zinc-500 text-[11px]">
                    Patch file
                  </span>
                  <div className="font-mono text-[11px] text-zinc-700 bg-zinc-50 border border-zinc-200 p-2 rounded mt-0.5">
                    {selectedFixture.file}
                  </div>
                </div>
              </div>

              <p className="text-[11px] text-zinc-500">
                The bug is at lines <span className="font-mono">{selectedFixture.expected_lines}</span>.
              </p>
            </div>
          ) : (
            <div className="p-8 text-center text-xs text-zinc-500 bg-white border border-zinc-200 rounded-xl shadow-xs">
              Pick a patch to see what bug it adds
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
