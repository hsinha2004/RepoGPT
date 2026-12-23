import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { apiClient } from "../../api/client";

interface ImpactPanelProps {
  repoId: string;
  path: string;
  onSelectFile: (path: string) => void;
}

/** The files that use this one, directly or through others: what a change here can break. */
export const ImpactPanel: React.FC<ImpactPanelProps> = ({ repoId, path, onSelectFile }) => {
  const { data, isError } = useQuery({
    queryKey: ["impact", repoId, path],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/impact", {
        params: { path: { repo_id: repoId }, query: { path } },
      });
      if (!res.data) throw new Error("Could not load the files that use this one.");
      return res.data;
    },
  });

  if (isError) {
    return (
      <p role="alert" className="text-xs text-red-700">
        Could not load the files that use this one. Try again in a moment.
      </p>
    );
  }
  if (!data) return <Loader2 aria-label="Loading" className="size-4 animate-spin text-emerald-700" />;
  if (data.total === 0) {
    return (
      <p className="text-xs text-zinc-600 text-pretty">
        No other file in this repository uses this one, as far as RepoGPT can see. Files that are loaded by name at
        run time do not show up here.
      </p>
    );
  }

  const tests = data.files.filter((f) => f.is_test).length;
  return (
    <div className="space-y-2 text-xs text-zinc-600">
      <p className="text-pretty">
        <strong className="text-zinc-900 tabular-nums">{data.total}</strong> file{data.total === 1 ? "" : "s"} can be
        affected by a change here
        {tests > 0 && (
          <>
            , <strong className="text-zinc-900 tabular-nums">{tests}</strong> of them{" "}
            {tests === 1 ? "is a test" : "are tests"} you can run
          </>
        )}
        .
      </p>
      <ul className="max-h-56 divide-y divide-zinc-100 overflow-y-auto border-y border-zinc-200 custom-scrollbar">
        {data.files.map((f) => (
          <li key={f.path} className="flex flex-wrap items-baseline gap-x-3 py-1.5">
            <button
              type="button"
              onClick={() => onSelectFile(f.path)}
              className="cursor-pointer break-all text-left font-mono text-zinc-900 hover:text-emerald-700 hover:underline"
            >
              {f.path}
            </button>
            <span>
              {f.distance === 1 ? "uses it directly" : `through ${f.via}`}
              {f.is_test && " · test"}
              {!f.certain && " · guess from a matching name"}
            </span>
          </li>
        ))}
      </ul>
      {data.total > data.files.length && <p>The {data.files.length} closest files are shown.</p>}
    </div>
  );
};
