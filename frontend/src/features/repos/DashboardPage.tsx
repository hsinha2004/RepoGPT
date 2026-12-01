import React, { useState, useEffect, useRef } from "react";
import { Link } from "react-router";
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
import { AddRepoDialog } from "./AddRepoDialog";
import { IngestionStepper } from "./IngestionStepper";

export interface RepositoryItem {
  id: string;
  display_name: string;
  description: string;
  source: {
    type: string;
    url?: string;
    owner?: string;
    name?: string;
    ref?: string;
  };
  commit_sha?: string;
  status: "queued" | "processing" | "ready" | "failed" | "syncing";
  status_message: string;
  stats: {
    files_total: number;
    files_indexed: number;
    files_skipped: number;
    loc: number;
    symbols: number;
    chunks: number;
    languages: Record<string, number>;
    redactions: number;
  };
  last_indexed_at?: string;
  created_at: string;
}

export const DashboardPage: React.FC = () => {
  const [repos, setRepos] = useState<RepositoryItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState("");
  const [isAddDialogOpen, setIsAddDialogOpen] = useState(false);
  const [activeJob, setActiveJob] = useState<{ jobId: string; repoId: string } | null>(null);

  useEffect(() => {
    fetchRepositories();
  }, []);

  // Imports and syncs run on a background worker: refresh quietly until none is in progress.
  const busy = (s: RepositoryItem["status"]) => s === "queued" || s === "processing" || s === "syncing";
  const anyBusy = repos.some((r) => busy(r.status));
  useEffect(() => {
    if (!anyBusy) return;
    const timer = window.setInterval(() => fetchRepositories(true), 3000);
    return () => window.clearInterval(timer);
  }, [anyBusy]);

  // Tell the user when a background import finishes, wherever they left the dialog.
  const lastStatus = useRef<Record<string, RepositoryItem["status"]>>({});
  useEffect(() => {
    for (const r of repos) {
      const before = lastStatus.current[r.id];
      if (before && busy(before) && r.status === "ready") toast.success(`${r.display_name} is ready to explore.`);
      if (before && busy(before) && r.status === "failed") toast.error(`${r.display_name} could not be imported.`);
    }
    lastStatus.current = Object.fromEntries(repos.map((r) => [r.id, r.status]));
  }, [repos]);

  const fetchRepositories = async (quiet = false) => {
    if (!quiet) setIsLoading(true);
    try {
      const res = await authFetch("/api/v1/repos");
      if (res.ok) {
        const data = await res.json();
        setRepos(data.items || []);
      }
    } catch {
      // Offline fallback
    } finally {
      setIsLoading(false);
    }
  };

  const handleSync = async (repoId: string) => {
    try {
      const res = await authFetch(`/api/v1/repos/${repoId}/sync`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (!res.ok) throw new Error(await readApiError(res, "Could not start the sync"));
      toast.success("Sync started. The card updates when it finishes.");
      fetchRepositories(true);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const handleJobStarted = (jobId: string, repoId: string) => {
    setActiveJob({ jobId, repoId });
    fetchRepositories();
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
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredRepos.map((repo) => {
            const languages = Object.entries(repo.stats?.languages || {})
              .filter(([name]) => name !== "generic")
              .sort(([, a], [, b]) => b - a)
              .map(([name]) => name);
            return (
              <div
                key={repo.id}
                className="bg-white border border-zinc-200 hover:border-emerald-400/80 rounded-xl p-5 flex flex-col justify-between transition-colors group"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <FolderGit2 className="size-5 text-emerald-700" />
                      <h3 className="text-base font-semibold text-zinc-950 group-hover:text-emerald-700 transition-colors text-balance">
                        {repo.display_name}
                      </h3>
                    </div>

                    {/* Status Badge */}
                    <StatusBadge status={repo.status} />
                  </div>

                  <p className="text-xs text-zinc-600 mt-2 line-clamp-2 min-h-[32px] text-pretty">
                    {repo.description || repo.status_message || "No description provided."}
                  </p>

                  {/* Ref & SHA badge */}
                  <div className="flex items-center gap-3 mt-3 text-xs text-zinc-500">
                    <div className="flex items-center gap-1 font-mono">
                      <GitBranch className="size-3.5 text-zinc-500" />
                      <span>{repo.source?.ref || "main"}</span>
                    </div>
                    {repo.commit_sha && !repo.commit_sha.startsWith("upload") && (
                      <span className="font-mono bg-zinc-100 border border-zinc-200 px-1.5 py-0.5 rounded text-[11px] text-zinc-700 tabular-nums">
                        @{repo.commit_sha.slice(0, 7)}
                      </span>
                    )}
                    <span>
                      {repo.source?.type === "github" ? "GitHub" : "ZIP upload"}
                    </span>
                  </div>

                  {/* Inline Stats Summary */}
                  <div className="flex flex-wrap items-center gap-x-3 mt-4 text-xs text-zinc-500 tabular-nums">
                    <span>
                      <strong className="text-zinc-900 font-semibold">{repo.stats?.files_indexed ?? 0}</strong> files
                    </span>
                    <span className="text-zinc-500">·</span>
                    <span>
                      <strong className="text-zinc-900 font-semibold">
                        {repo.stats?.loc ? repo.stats.loc.toLocaleString() : 0}
                      </strong> lines
                    </span>
                    {!!repo.stats?.redactions && (
                      <>
                        <span className="text-zinc-400">·</span>
                        <span title="Passwords and keys are hidden before anything is stored">
                          {repo.stats.redactions} secret{repo.stats.redactions === 1 ? "" : "s"} hidden
                        </span>
                      </>
                    )}
                  </div>

                  {/* Languages Tags */}
                  {languages.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mt-3">
                      {languages.slice(0, 4).map((lang) => (
                        <span
                          key={lang}
                          className="px-2 py-0.5 bg-zinc-50 border border-zinc-200 rounded-md text-[11px] text-zinc-700"
                        >
                          {lang}
                        </span>
                      ))}
                      {languages.length > 4 && (
                        <span className="text-[11px] text-zinc-500 self-center tabular-nums">
                          +{languages.length - 4}
                        </span>
                      )}
                    </div>
                  )}
                </div>

                {/* Card Footer Actions */}
                <div className="flex flex-wrap items-center justify-between gap-2 pt-4 mt-4 border-t border-zinc-100">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-medium">
                    {[
                      ["Chat", "chat"],
                      ["Files", "explorer"],
                      ["Search", "search"],
                      ["File map", "graph"],
                    ].map(([label, page]) => (
                      <Link key={page} to={`/app/repos/${repo.id}/${page}`} className="text-zinc-600 hover:text-emerald-800 hover:underline">
                        {label}
                      </Link>
                    ))}
                  </div>

                  <div className="flex items-center gap-2">
                    {repo.source.type === "github" && (
                      <button
                        type="button"
                        onClick={() => handleSync(repo.id)}
                        disabled={repo.status !== "ready"}
                        className="p-1.5 text-zinc-500 hover:text-zinc-950 hover:bg-zinc-100 rounded-lg transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-40"
                        title="Get the latest changes from GitHub"
                        aria-label={`Sync repository ${repo.display_name}`}
                      >
                        <RefreshCw className={`size-4 ${repo.status === "syncing" ? "animate-spin" : ""}`} />
                      </button>
                    )}
                    <Link
                      to={`/app/repos/${repo.id}/settings`}
                      className="p-1.5 text-zinc-500 hover:text-red-700 hover:bg-red-50 rounded-lg transition-colors"
                      title="Delete repository"
                      aria-label={`Delete repository ${repo.display_name}`}
                    >
                      <Trash2 className="size-4" />
                    </Link>
                    <Link
                      to={`/app/repos/${repo.id}/overview`}
                      className="inline-flex items-center gap-1 px-3 py-1 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 rounded-lg text-xs font-semibold transition-colors"
                    >
                      Open
                    </Link>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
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
            fetchRepositories();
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
