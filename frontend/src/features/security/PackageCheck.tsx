import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Loader2, Package } from "lucide-react";
import { apiClient } from "../../api/client";

const SEVERITY: Record<string, string> = {
  critical: "border-red-200 bg-red-50 text-red-700",
  high: "border-red-200 bg-red-50 text-red-700",
  moderate: "border-amber-200 bg-amber-50 text-amber-800",
};

/** Known security holes in the packages a project uses. Runs only when the user presses the button. */
export const PackageCheck: React.FC<{ repoId: string }> = ({ repoId }) => {
  const queryClient = useQueryClient();
  const params = { path: { repo_id: repoId } };
  const { data: result } = useQuery({
    queryKey: ["package-check", repoId],
    queryFn: async () => (await apiClient.GET("/api/v1/repos/{repo_id}/package-check", { params })).data ?? null,
  });
  const check = useMutation({
    mutationFn: async () => {
      const res = await apiClient.POST("/api/v1/repos/{repo_id}/package-check", { params });
      if (!res.data) {
        const { error } = (res.error ?? {}) as { error?: { message?: string } };
        throw new Error(error?.message ?? "The check did not work. Try again in a moment.");
      }
      return res.data;
    },
    onSuccess: (data) => queryClient.setQueryData(["package-check", repoId], data),
  });

  return (
    <section className="space-y-3" aria-labelledby="package-check">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-2xl">
          <h2 id="package-check" className="flex items-center gap-2 text-base font-semibold text-zinc-950">
            <Package className="size-4" />
            Known holes in your packages
          </h2>
          <p className="text-xs text-zinc-600 text-pretty">
            Looks up the packages from your lock files in the public database osv.dev. Only package names and versions
            are sent there, never your code.
          </p>
        </div>
        <button
          type="button"
          onClick={() => check.mutate()}
          disabled={check.isPending}
          className="flex cursor-pointer items-center gap-1.5 whitespace-nowrap border border-zinc-950 px-3 py-1.5 text-sm font-medium text-zinc-950 hover:bg-zinc-950 hover:text-white disabled:opacity-60"
        >
          {check.isPending && <Loader2 className="size-3.5 animate-spin" />}
          {result ? "Check packages again" : "Check packages"}
        </button>
      </div>

      {check.isError && (
        <p role="alert" className="border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {check.error.message}
        </p>
      )}

      {result && (
        <div className="space-y-3">
          <p role="status" className="flex items-start gap-2 text-sm text-zinc-800 text-pretty">
            {result.packages_checked > 0 && result.vulnerable.length === 0 && (
              <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-green-700" />
            )}
            {result.packages_checked === 0
              ? "No lock file with exact package versions was found, so there is nothing to look up."
              : result.vulnerable.length === 0
                ? `No known holes in ${result.packages_checked.toLocaleString()} packages.`
                : `${result.vulnerable.length} of ${result.packages_checked.toLocaleString()} packages have known holes.`}
            {result.incomplete && " The project has more packages than one check looks at, so this list is not complete."}
          </p>
          {result.vulnerable.map((p) => (
            <div key={`${p.ecosystem}:${p.name}:${p.version}`} className="border border-zinc-200 bg-white p-4 text-sm">
              <h3 className="font-mono font-medium text-zinc-950 break-all">
                {p.name} {p.version}
              </h3>
              <p className="mt-0.5 text-xs text-zinc-600">
                {p.upgrade_to ? (
                  <>
                    Fix: update to <strong className="font-mono text-zinc-900">{p.upgrade_to}</strong> or newer
                  </>
                ) : (
                  "There is no single version yet that fixes everything below"
                )}
                {" · "}found in <span className="font-mono">{p.files.join(", ")}</span>
              </p>
              <ul className="mt-2 space-y-1">
                {p.problems.map((problem) => (
                  <li key={problem.id} className="flex flex-wrap items-baseline gap-x-2">
                    <span
                      className={`border px-1.5 text-[11px] font-medium capitalize ${
                        SEVERITY[problem.severity] ?? "border-zinc-200 bg-zinc-50 text-zinc-700"
                      }`}
                    >
                      {problem.severity}
                    </span>
                    <a
                      href={problem.url}
                      target="_blank"
                      rel="noopener noreferrer nofollow"
                      className="text-emerald-700 hover:underline"
                    >
                      {problem.id}
                    </a>
                    <span className="text-zinc-800">{problem.summary}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </section>
  );
};
