import React, { useState, useEffect, useRef } from "react";
import { Link } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  FolderGit2,
  Plus,
  Search,
  GitBranch,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Clock,
  RefreshCw,
} from "lucide-react";
import { toast } from "sonner";
import { authFetch, readApiError } from "../../api/client";
import { reposQuery, type RepositoryItem } from "../../api/repos";
import { AddRepoDialog } from "./AddRepoDialog";
import { IngestionStepper } from "./IngestionStepper";

const NO_REPOS: RepositoryItem[] = [];
const busy = (status: RepositoryItem["status"]) => ["queued", "processing", "syncing"].includes(status);

export const DashboardPage: React.FC = () => {
  // Imports and syncs run on a background worker: refresh quietly until none is in progress.
  const {
    data: repos = NO_REPOS,
    isLoading,
    error,
    refetch,
  } = useQuery({
    ...reposQuery,
    refetchInterval: (query) => (query.state.data?.some((r) => busy(r.status)) ? 3000 : false),
  });
  const [searchTerm, setSearchTerm] = useState("");
  const [isAddDialogOpen, setIsAddDialogOpen] = useState(false);
  const [activeJob, setActiveJob] = useState<{ jobId: string; repoId: string } | null>(null);

  // Tell the user when a background import finishes, wherever they left the dialog.
  const queryClient = useQueryClient();
  const lastStatus = useRef<Record<string, RepositoryItem["status"]>>({});
  useEffect(() => {
    for (const r of repos) {
      const before = lastStatus.current[r.id];
      if (before && busy(before) && r.status === "ready") {
        toast.success(`${r.display_name} is ready to explore.`);
        void queryClient.invalidateQueries(); // its files, map and overview are new
      }
      if (before && busy(before) && r.status === "failed") toast.error(`${r.display_name} could not be imported.`);
    }
    lastStatus.current = Object.fromEntries(repos.map((r) => [r.id, r.status]));
  }, [repos, queryClient]);

  const handleSync = async (repoId: string) => {
    try {
      const res = await authFetch(`/api/v1/repos/${repoId}/sync`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (!res.ok) throw new Error(await readApiError(res, "Could not start the sync"));
      toast.success("Sync started. The card updates when it finishes.");
      void refetch();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const handleRetry = async (repoId: string) => {
    try {
      const res = await authFetch(`/api/v1/repos/${repoId}/reimport`, { method: "POST" });
      if (!res.ok) throw new Error(await readApiError(res, "Could not start the import again."));
      handleJobStarted((await res.json()).job_id, repoId);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const handleJobStarted = (jobId: string, repoId: string) => {
    setActiveJob({ jobId, repoId });
    void refetch();
  };

  // The bundled sample (eval/fixtures/sample-repo) goes through the normal ZIP upload.
  const [isImportingSample, setIsImportingSample] = useState(false);
  const importSample = async () => {
    setIsImportingSample(true);
    try {
      const zip = await (await fetch("/samples/taskflow.zip")).blob();
      const form = new FormData();
      form.append("file", zip, "TaskFlow.zip");
      form.append("display_name", "TaskFlow");
      const res = await authFetch("/api/v1/repos/upload", { method: "POST", body: form });
      if (!res.ok) throw new Error(await readApiError(res, "Could not import the sample."));
      const data = await res.json();
      handleJobStarted(data.job_id, data.repository.id);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not import the sample.");
    } finally {
      setIsImportingSample(false);
    }
  };

  const filteredRepos = repos.filter(
    (r) =>
      r.display_name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (r.description && r.description.toLowerCase().includes(searchTerm.toLowerCase()))
  );
  const maxLoc = Math.max(0, ...repos.map((r) => r.stats?.loc ?? 0));

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Top action row */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-zinc-950 text-balance">Repositories</h1>
          <p className="text-sm text-zinc-600 mt-1 max-w-2xl text-pretty">
            Add a project once. RepoGPT reads it, and then you can ask questions about it, search it and review changes.
          </p>
        </div>

        <button
          onClick={() => setIsAddDialogOpen(true)}
          className="inline-flex items-center gap-2 bg-emerald-700 hover:bg-emerald-800 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors self-start sm:self-auto cursor-pointer shrink-0"
        >
          <Plus className="size-4" />
          <span>Add repository</span>
        </button>
      </div>

      {/* Search and summary bar */}
      <div className="flex flex-col sm:flex-row items-center gap-4">
        <div className="relative flex-1 w-full">
          <Search className="size-4 absolute left-3 top-3 text-zinc-500" />
          <input aria-label="Search repositories"
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search by name or description…"
            className="w-full bg-white border border-zinc-200 rounded-lg pl-9 pr-4 py-2 text-sm text-zinc-900 placeholder-zinc-500 focus:outline-none focus:border-emerald-500 shadow-xs transition-colors"
          />
        </div>
      </div>

      {/* Repositories Grid */}
      {isLoading ? (
        <div className="p-12 text-center text-zinc-500">
          <Loader2 className="size-8 animate-spin mx-auto text-emerald-700 mb-2" />
          <p className="text-sm">Loading repositories…</p>
        </div>
      ) : error && repos.length === 0 ? (
        <div role="alert" className="p-8 text-center bg-red-50 border border-red-200 rounded-xl space-y-3 text-sm text-red-800">
          <p>{error.message} Check your connection and try again.</p>
          <button
            type="button"
            onClick={() => void refetch()}
            className="inline-flex items-center gap-2 px-3.5 py-1.5 bg-white border border-zinc-200 text-zinc-800 text-xs font-medium rounded-lg hover:bg-zinc-50 transition-colors cursor-pointer"
          >
            <RefreshCw className="size-3.5" />
            Try again
          </button>
        </div>
      ) : filteredRepos.length === 0 ? (
        <div className="p-12 text-center bg-white border border-dashed border-zinc-300 rounded-xl space-y-3">
          <FolderGit2 className="size-10 text-zinc-500 mx-auto" />
          <h3 className="text-base font-semibold text-zinc-950 text-balance">No repositories found</h3>
          <p className="text-xs text-zinc-500 max-w-sm mx-auto text-pretty">
            {searchTerm
              ? "No repository matches your search."
              : "Add a public GitHub repository or upload a ZIP file, or try a small sample project first."}
          </p>
          {!searchTerm && (
            <div className="flex flex-wrap justify-center gap-2">
              <button
                onClick={importSample}
                disabled={isImportingSample}
                className="inline-flex items-center gap-2 px-3.5 py-1.5 bg-emerald-700 text-white text-xs font-medium rounded-lg hover:bg-emerald-800 disabled:opacity-60 transition-colors cursor-pointer shadow-xs"
              >
                {isImportingSample ? <Loader2 className="size-3.5 animate-spin" /> : <FolderGit2 className="size-3.5" />}
                Try the TaskFlow sample
              </button>
              <button
                onClick={() => setIsAddDialogOpen(true)}
                className="inline-flex items-center gap-2 px-3.5 py-1.5 bg-white border border-zinc-200 text-zinc-800 text-xs font-medium rounded-lg hover:bg-zinc-50 transition-colors cursor-pointer shadow-xs"
              >
                <Plus className="size-3.5" />
                Add repository
              </button>
            </div>
          )}
        </div>
      ) : (
        // Ruled specimen rows: name in pixel type, real counts, and size as halftone density.
        <ul className="border-y-2 border-zinc-950 divide-y divide-zinc-300 bg-white">
          {filteredRepos.map((repo) => {
            const languages = Object.entries(repo.stats?.languages || {})
              .filter(([name]) => name !== "generic")
              .sort(([, a], [, b]) => b - a)
              .map(([name]) => name);
            const sizeShare = maxLoc > 0 ? (repo.stats?.loc ?? 0) / maxLoc : 0;
            return (
              <li
                key={repo.id}
                className="grid grid-cols-1 gap-4 px-4 py-5 sm:px-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_25rem] lg:items-center hover:bg-zinc-50 transition-colors"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-3">
                    <h3 className="text-2xl font-semibold leading-none text-zinc-950">
                      <Link to={`/app/repos/${repo.id}/overview`} className="hover:text-emerald-700 transition-colors">
                        {repo.display_name}
                      </Link>
                    </h3>
                    <StatusBadge status={repo.status} />
                  </div>
                  <p className="mt-2 text-xs text-zinc-600 line-clamp-2 text-pretty">
                    {repo.status === "failed"
                      ? repo.status_message || "The import did not finish."
                      : repo.description || repo.status_message || "No description provided."}
                  </p>
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-zinc-500">
                    <span className="flex items-center gap-1 font-mono">
                      <GitBranch className="size-3.5" />
                      {repo.source?.ref || "main"}
                    </span>
                    {repo.commit_sha && !repo.commit_sha.startsWith("upload") && (
                      <span className="font-mono text-[11px] text-zinc-700 tabular-nums">@{repo.commit_sha.slice(0, 7)}</span>
                    )}
                    <span>{repo.source?.type === "github" ? "GitHub" : "ZIP upload"}</span>
                    {languages.length > 0 && (
                      <span className="text-zinc-600">
                        {languages.slice(0, 4).join(", ")}
                        {languages.length > 4 && <span className="tabular-nums"> +{languages.length - 4}</span>}
                      </span>
                    )}
                  </div>
                </div>

                <div className="min-w-0 space-y-2">
                  <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 text-xs text-zinc-600">
                    <span>
                      <strong className="text-xl font-semibold text-zinc-950">
                        {(repo.stats?.files_indexed ?? 0).toLocaleString()}
                      </strong>{" "}
                      files
                    </span>
                    <span>
                      <strong className="text-xl font-semibold text-zinc-950">
                        {(repo.stats?.loc ?? 0).toLocaleString()}
                      </strong>{" "}
                      lines
                    </span>
                    {!!repo.stats?.redactions && (
                      <span title="Passwords and keys are hidden before anything is stored">
                        {repo.stats.redactions} secret{repo.stats.redactions === 1 ? "" : "s"} hidden
                      </span>
                    )}
                  </div>
                  <div
                    className="halftone-track h-2.5 w-full max-w-xs text-zinc-950"
                    title="Size compared with your largest repository"
                    aria-hidden="true"
                  >
                    <div className="halftone-fill" style={{ "--value": sizeShare } as React.CSSProperties} />
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-x-3 gap-y-2 lg:justify-end">
                  <div className="flex items-center gap-3 text-xs font-medium">
                    {[
                      ["Chat", "chat"],
                      ["Files", "explorer"],
                      ["Search", "search"],
                      ["File map", "graph"],
                    ].map(([label, page]) => (
                      <Link key={page} to={`/app/repos/${repo.id}/${page}`} className="text-zinc-700 hover:text-emerald-700 hover:underline">
                        {label}
                      </Link>
                    ))}
                  </div>
                  {repo.status === "failed" && (
                    <button
                      type="button"
                      onClick={() => handleRetry(repo.id)}
                      className="inline-flex cursor-pointer items-center gap-1.5 bg-emerald-700 px-3 py-1 text-xs font-semibold text-white transition-colors hover:bg-emerald-800"
                    >
                      <RefreshCw className="size-3.5" />
                      Try again
                    </button>
                  )}
                  {repo.source.type === "github" && repo.status !== "failed" && (
                    <button
                      type="button"
                      onClick={() => handleSync(repo.id)}
                      disabled={repo.status !== "ready"}
                      className="p-1.5 text-zinc-500 hover:text-zinc-950 hover:bg-zinc-100 transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-40"
                      title="Get the latest changes from GitHub"
                      aria-label={`Sync repository ${repo.display_name}`}
                    >
                      <RefreshCw className={`size-4 ${repo.status === "syncing" ? "animate-spin" : ""}`} />
                    </button>
                  )}
                  <Link
                    to={`/app/repos/${repo.id}/settings`}
                    className="p-1.5 text-zinc-500 hover:text-red-700 hover:bg-red-50 transition-colors"
                    title="Delete repository"
                    aria-label={`Delete repository ${repo.display_name}`}
                  >
                    <Trash2 className="size-4" />
                  </Link>
                  <Link
                    to={`/app/repos/${repo.id}/overview`}
                    className="inline-flex items-center border border-zinc-950 px-3 py-1 text-xs font-semibold text-zinc-950 hover:bg-zinc-950 hover:text-white transition-colors"
                  >
                    Open
                  </Link>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {/* Add Repository Modal */}
      <AddRepoDialog
        isOpen={isAddDialogOpen}
        onClose={() => setIsAddDialogOpen(false)}
        onJobStarted={handleJobStarted}
      />

      {/* Live Ingestion Stepper Modal */}
      {activeJob && (
        <IngestionStepper
          jobId={activeJob.jobId}
          repoId={activeJob.repoId}
          isOpen={!!activeJob}
          onClose={() => {
            setActiveJob(null);
            void refetch();
          }}
        />
      )}
    </div>
  );
};

const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  switch (status) {
    case "ready":
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-green-50 text-green-700 border border-green-200">
          <CheckCircle2 className="size-3" />
          Ready
        </span>
      );
    case "processing":
    case "syncing":
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-zinc-100 text-zinc-700 border border-zinc-300">
          <Loader2 className="size-3 animate-spin" />
          Processing
        </span>
      );
    case "queued":
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
          <Clock className="size-3" />
          Queued
        </span>
      );
    case "failed":
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-50 text-red-700 border border-red-200">
          <AlertCircle className="size-3" />
          Failed
        </span>
      );
    default:
      return null;
  }
};
