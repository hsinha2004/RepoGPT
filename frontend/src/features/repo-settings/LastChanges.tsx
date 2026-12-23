import React from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { apiClient } from "../../api/client";
import type { components } from "../../api/schema";

type ChangedSymbol = components["schemas"]["ChangedSymbol"];

/** What the last sync brought in. Nothing is shown until a sync has found something new. */
export const LastChanges: React.FC<{ repoId: string }> = ({ repoId }) => {
  const { data: changes } = useQuery({
    queryKey: ["changes", repoId],
    queryFn: async () =>
      (await apiClient.GET("/api/v1/repos/{repo_id}/changes", { params: { path: { repo_id: repoId } } })).data ?? null,
  });
  if (!changes) return null;

  const file = (path: string, removed = false) =>
    removed ? (
      <span className="break-all font-mono">{path}</span>
    ) : (
      <Link
        to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(path)}`}
        className="break-all font-mono text-emerald-700 hover:underline"
      >
        {path}
      </Link>
    );
  const symbol = (s: ChangedSymbol, removed = false) => (
    <>
      <span className="font-mono text-zinc-900">{s.name}</span> in {file(s.path, removed)}
      {s.before && s.after && (
        <span className="mt-0.5 block whitespace-pre-wrap break-all font-mono text-[11px]">
          <span className="block text-red-700">- {s.before}</span>
          <span className="block text-green-700">+ {s.after}</span>
        </span>
      )}
    </>
  );
  const groups: [string, string, React.ReactNode[]][] = [
    ["signatures_changed", "Functions with a new signature", changes.signatures_changed.map((s) => symbol(s))],
    ["symbols_removed", "Removed functions and classes", changes.symbols_removed.map((s) => symbol(s, true))],
    ["symbols_added", "New functions and classes", changes.symbols_added.map((s) => symbol(s))],
    ["files_added", "New files", changes.files_added.map((p) => file(p))],
    ["files_changed", "Changed files", changes.files_changed.map((p) => file(p))],
    ["files_removed", "Removed files", changes.files_removed.map((p) => file(p, true))],
  ];

  return (
    <div className="space-y-2 border-t border-zinc-200 pt-3 text-xs text-zinc-600">
      <h3 className="flex flex-wrap items-baseline gap-x-3 text-sm font-medium text-zinc-900">
        What the last sync changed
        {changes.synced_at && (
          <span className="text-xs font-normal text-zinc-600">{new Date(changes.synced_at).toLocaleString()}</span>
        )}
        {changes.compare_url && (
          <a
            href={changes.compare_url}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="inline-flex items-center gap-1 text-xs text-emerald-800 hover:underline"
          >
            Open on GitHub
            <ExternalLink className="size-3" />
          </a>
        )}
      </h3>
      {groups
        .filter(([, , items]) => items.length > 0)
        .map(([key, title, items]) => {
          const total = changes.totals[key] ?? items.length;
          return (
            <details key={key}>
              <summary className="cursor-pointer text-zinc-900">
                {title} <span className="tabular-nums">({total})</span>
              </summary>
              <ul className="mt-1 max-h-60 space-y-1 overflow-y-auto pl-4">
                {items.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
                {total > items.length && <li>and {total - items.length} more</li>}
              </ul>
            </details>
          );
        })}
    </div>
  );
};
