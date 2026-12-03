import React from "react";
import { Link, useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Lightbulb,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { apiClient } from "../../api/client";
import type { components } from "../../api/schema";

type Report = components["schemas"]["SecurityCheckResponse"];
type Finding = components["schemas"]["SecurityFinding"];

const GROUPS: {
  key: Finding["severity"];
  label: string;
  blurb: string;
  icon: React.ElementType;
  tone: string;
}[] = [
  {
    key: "urgent",
    label: "Fix before deploying",
    blurb: "These can get your app hacked or your keys stolen.",
    icon: ShieldAlert,
    tone: "text-red-700",
  },
  {
    key: "should_fix",
    label: "Should fix",
    blurb: "Not an emergency, but each one is a door left open.",
    icon: AlertTriangle,
    tone: "text-amber-700",
  },
  {
    key: "tip",
    label: "Good habits",
    blurb: "Things that make the project safer to change and deploy.",
    icon: Lightbulb,
    tone: "text-zinc-700",
  },
];

const errorMessage = (e: unknown, fallback: string) =>
  (e as { error?: { message?: string } } | undefined)?.error?.message ??
  fallback;

export const SecurityPage: React.FC = () => {
  const [params, setParams] = useSearchParams();
  const queryClient = useQueryClient();
  const [refreshing, setRefreshing] = React.useState(false);
  const [refreshError, setRefreshError] = React.useState<string | null>(null);

  const { data: repos, isLoading: reposLoading } = useQuery({
    queryKey: ["repos"],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos");
      if (res.error) throw new Error("Failed to load repositories");
      return res.data.items.filter((r) => r.status === "ready");
    },
  });
  const repoId = params.get("repo") ?? repos?.[0]?.id ?? null;

  const fetchReport = async (refresh: boolean): Promise<Report> => {
    const res = await apiClient.GET("/api/v1/repos/{repo_id}/security-check", {
      params: { path: { repo_id: repoId! }, query: { refresh } },
    });
    if (res.error)
      throw new Error(
        errorMessage(
          res.error,
          "The check could not run. Try again in a moment.",
        ),
      );
    return res.data;
  };

  const {
    data: report,
    isFetching,
    error,
  } = useQuery({
    queryKey: ["security-check", repoId],
    queryFn: () => fetchReport(false),
    enabled: Boolean(repoId),
    staleTime: 5 * 60_000,
    retry: false,
  });

  const checkAgain = async () => {
    setRefreshing(true);
    setRefreshError(null);
    try {
      queryClient.setQueryData(
        ["security-check", repoId],
        await fetchReport(true),
      );
    } catch (e) {
      setRefreshError((e as Error).message);
    } finally {
      setRefreshing(false);
    }
  };

  const busy = isFetching || refreshing;
  const problems = report?.findings.filter((f) => !f.passed) ?? [];
  const passed = report?.findings.filter((f) => f.passed) ?? [];
  const shownError = refreshError ?? (error as Error | null)?.message ?? null;

  return (
    <div className="max-w-4xl mx-auto space-y-6 pb-12">
      <div className="flex flex-col sm:flex-row items-start sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-zinc-950 text-balance">
            Security check
          </h1>
          <p className="text-sm text-zinc-600 mt-1 max-w-2xl text-pretty">
            Before you put your app online: are your passwords and keys hidden,
            are there common security holes, and does the project follow good
            habits? Everything is explained in plain words.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {repos && repos.length > 0 && (
            <>
              <label htmlFor="security-repo" className="sr-only">
                Repository
              </label>
              <select
                id="security-repo"
                value={repoId ?? ""}
                onChange={(e) =>
                  setParams({ repo: e.target.value }, { replace: true })
                }
                className="border border-zinc-300 bg-white px-2.5 py-1.5 text-sm text-zinc-900"
              >
                {repos.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.display_name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => void checkAgain()}
                disabled={busy || !repoId}
                className="flex items-center gap-1.5 whitespace-nowrap bg-emerald-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-60 cursor-pointer"
              >
                <RefreshCw
                  className={`size-3.5 ${busy ? "animate-spin" : ""}`}
                />
                Check again
              </button>
            </>
          )}
        </div>
      </div>

      {!reposLoading && repos?.length === 0 && (
        <div className="border border-zinc-200 bg-white p-8 text-center">
          <p className="text-sm text-zinc-700">
            Import a repository first, then come back to check it.
          </p>
          <Link
            to="/app"
            className="mt-4 inline-flex bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800"
          >
            Go to repositories
          </Link>
        </div>
      )}

      {shownError && (
        <div
          role="alert"
          className="border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          {shownError}
        </div>
      )}

      {busy && !report && (
        <div
          className="border border-zinc-200 bg-white p-8 text-sm text-zinc-600 animate-fade-in"
          role="status"
        >
          Reading every file and looking for problems…
        </div>
      )}

      {report && (
        <div
          className={`space-y-6 transition-opacity ${busy ? "opacity-60" : ""}`}
        >
          {/* Verdict */}
          <section
            className={`border-2 p-5 animate-pop-in ${
              report.verdict.status === "not_ready"
                ? "border-red-700 bg-red-50"
                : report.verdict.status === "almost"
                  ? "border-amber-500 bg-amber-50"
                  : "border-green-700 bg-green-50"
            }`}
          >
            <div className="flex items-start gap-3">
              {report.verdict.status === "ready" ? (
                <ShieldCheck className="size-6 shrink-0 text-green-700" />
              ) : (
                <ShieldAlert
                  className={`size-6 shrink-0 ${report.verdict.status === "not_ready" ? "text-red-700" : "text-amber-700"}`}
                />
              )}
              <div className="space-y-2">
                <h2 className="text-lg font-semibold text-zinc-950 text-balance">
                  {report.verdict.headline}
                </h2>
                <p className="text-sm text-zinc-800 text-pretty">
                  {report.summary_by_ai && (
                    <Sparkles
                      aria-label="Written by AI"
                      className="mr-1.5 inline size-3.5 align-[-2px] text-emerald-700"
                    />
                  )}
                  {report.summary}
                </p>
                <p className="text-xs text-zinc-600 tabular-nums">
                  {report.verdict.urgent} urgent · {report.verdict.should_fix}{" "}
                  should fix · {report.verdict.tips} tips ·{" "}
                  {report.verdict.passed} checks passed ·{" "}
                  {report.files_checked.toLocaleString()} files read
                </p>
              </div>
            </div>
          </section>

          {GROUPS.map((g) => {
            const items = problems.filter((f) => f.severity === g.key);
            if (items.length === 0) return null;
            const Icon = g.icon;
            return (
              <section key={g.key} className="space-y-3">
                <div>
                  <h2
                    className={`flex items-center gap-2 text-base font-semibold ${g.tone}`}
                  >
                    <Icon className="size-4" />
                    {g.label} ({items.length})
                  </h2>
                  <p className="text-xs text-zinc-600">{g.blurb}</p>
                </div>
                {items.map((f) => (
                  <FindingCard key={f.id} finding={f} repoId={report.repo_id} />
                ))}
              </section>
            );
          })}

          {passed.length > 0 && (
            <section className="space-y-2">
              <h2 className="flex items-center gap-2 text-base font-semibold text-green-800">
                <CheckCircle2 className="size-4" />
                Passed ({passed.length})
              </h2>
              <ul className="grid gap-1.5 sm:grid-cols-2">
                {passed.map((f) => (
                  <li
                    key={f.id}
                    className="flex items-start gap-2 text-sm text-zinc-700"
                  >
                    <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-green-700" />
                    {f.title}
                  </li>
                ))}
              </ul>
            </section>
          )}

          <p className="text-xs text-zinc-500 text-pretty">
            These are automatic checks for the most common mistakes. They can't
            prove an app is safe: also make sure only the right people can see
            each page and piece of data.
          </p>
        </div>
      )}
    </div>
  );
};

const FindingCard: React.FC<{ finding: Finding; repoId: string }> = ({
  finding,
  repoId,
}) => (
  <details open className="group border border-zinc-200 bg-white">
    <summary className="cursor-pointer list-none px-4 py-3 text-sm font-medium text-zinc-950 hover:bg-zinc-50">
      {finding.title}
    </summary>
    <div className="space-y-3 border-t border-zinc-200 px-4 py-3 text-sm">
      {finding.detail && <p className="text-zinc-800">{finding.detail}</p>}
      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">
          Why it matters
        </h3>
        <p className="mt-0.5 text-zinc-800 text-pretty">
          {finding.why_it_matters}
        </p>
      </div>
      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">
          How to fix it
        </h3>
        <p className="mt-0.5 text-zinc-800 text-pretty">{finding.how_to_fix}</p>
      </div>
      {(finding.locations ?? []).length > 0 && (
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">
            Where
          </h3>
          <ul className="mt-1 space-y-0.5 font-mono text-xs">
            {(finding.locations ?? []).map((loc) => (
              <li key={`${loc.path}:${loc.line ?? ""}`}>
                {loc.line ? (
                  <Link
                    to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(loc.path)}#L${loc.line}`}
                    className="text-emerald-700 hover:underline break-all"
                  >
                    {loc.path}:{loc.line}
                  </Link>
                ) : (
                  <span className="text-zinc-800 break-all">{loc.path}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  </details>
);
