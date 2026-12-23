import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Copy, ExternalLink, RefreshCw, Trash2, UserPlus } from "lucide-react";
import { authFetch, readApiError } from "../../api/client";
import { useAuthStore } from "../../stores/authStore";
import { useConfirm } from "../../components/ui/useConfirm";
import { LastChanges } from "./LastChanges";

interface RepoDoc {
  id: string;
  owner_id: string;
  display_name: string;
  description: string;
  commit_sha: string | null;
  status: string;
  status_message: string;
  source: {
    type: string;
    url?: string | null;
    owner?: string | null;
    name?: string | null;
    ref?: string | null;
    upload_filename?: string | null;
  };
  settings: { auto_review: boolean; auto_sync: boolean; commit_status: boolean; extra_ignore_patterns: string[] };
  last_indexed_at?: string | null;
}

interface Member {
  user_id: string;
  email: string | null;
  role: string;
  created_at: string;
}

interface Job {
  id: string;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  message: string;
  counters?: Record<string, number>;
  error?: { code: string; message: string } | null;
}

async function api<T>(url: string, init: RequestInit = {}, fallback = "Request failed"): Promise<T> {
  const res = await authFetch(url, {
    ...init,
    headers: init.body ? { "Content-Type": "application/json", ...(init.headers || {}) } : init.headers,
  });
  if (!res.ok) throw new Error(await readApiError(res, fallback));
  return (res.status === 204 ? undefined : await res.json()) as T;
}

const Section: React.FC<{ title: string; description?: string; children?: React.ReactNode; tone?: "danger" }> = ({
  title,
  description,
  children,
  tone,
}) => (
  <section
    className={`rounded-xl border bg-white ${tone === "danger" ? "border-red-200" : "border-zinc-200"}`}
    aria-labelledby={`section-${title}`}
  >
    <div className={`px-5 py-4 ${children ? "border-b border-zinc-200" : ""}`}>
      <h2 id={`section-${title}`} className={`text-sm font-semibold ${tone === "danger" ? "text-red-800" : "text-zinc-900"}`}>
        {title}
      </h2>
      {description && <p className="mt-1 text-xs text-zinc-600 text-pretty">{description}</p>}
    </div>
    {children && <div className="px-5 py-4">{children}</div>}
  </section>
);

const buttonBase =
  "inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer";
const primaryButton = `${buttonBase} bg-emerald-700 text-white hover:bg-emerald-800`;
const secondaryButton = `${buttonBase} border border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50`;
const inputClass =
  "w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-500 focus:border-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-700/20";

/** How to connect GitHub. One webhook serves automatic sync and automatic reviews. */
const WebhookHelp: React.FC = () => {
  const webhookUrl = `${window.location.origin}/api/v1/webhooks/github`;
  const copy = () =>
    navigator.clipboard.writeText(webhookUrl).then(
      () => toast.success("Copied"),
      () => toast.error("Copy failed")
    );
  return (
    <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-4 text-xs text-zinc-700">
      <p className="font-medium text-zinc-900">
        Add a webhook in GitHub once: repository Settings → Webhooks → Add webhook
      </p>
      <dl className="mt-3 grid grid-cols-[minmax(0,7rem)_minmax(0,1fr)] gap-x-3 gap-y-2">
        <dt className="text-zinc-500">Payload URL</dt>
        <dd className="flex min-w-0 items-center gap-2">
          <code className="truncate font-mono text-zinc-900">{webhookUrl}</code>
          <button
            type="button"
            onClick={copy}
            className="shrink-0 rounded p-1 text-zinc-600 hover:bg-zinc-200 hover:text-zinc-900"
            aria-label="Copy payload URL"
          >
            <Copy className="size-3.5" />
          </button>
        </dd>
        <dt className="text-zinc-500">Content type</dt>
        <dd className="font-mono text-zinc-900">application/json</dd>
        <dt className="text-zinc-500">Secret</dt>
        <dd>The webhook secret configured on this server. Ask your administrator for it.</dd>
        <dt className="text-zinc-500">Events</dt>
        <dd>Let me select individual events → Pushes (for sync) and Pull requests (for reviews)</dd>
      </dl>
    </div>
  );
};

export const RepoSettingsPage: React.FC = () => {
  const { repoId } = useParams<{ repoId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const me = useAuthStore((s) => s.user);

  const repoQuery = useQuery<RepoDoc>({
    queryKey: ["repo", repoId],
    queryFn: () => api<RepoDoc>(`/api/v1/repos/${repoId}`, {}, "Could not load the repository"),
    enabled: !!repoId,
  });
  const membersQuery = useQuery<Member[]>({
    queryKey: ["repo-members", repoId],
    queryFn: () => api<Member[]>(`/api/v1/repos/${repoId}/members`, {}, "Could not load members"),
    enabled: !!repoId,
  });

  const repo = repoQuery.data;
  const members = membersQuery.data ?? [];
  const isOwner = !!repo && !!me && (repo.owner_id === me.id || me.role === "admin");
  const myRole = isOwner ? "owner" : members.find((m) => m.user_id === me?.id)?.role ?? "viewer";
  const canEdit = isOwner || myRole === "editor";
  const isGitHub = repo?.source.type === "github";

  // --- Ignore patterns ---
  const [patterns, setPatterns] = useState("");
  useEffect(() => {
    if (repo) setPatterns(repo.settings.extra_ignore_patterns.join("\n"));
  }, [repo]);

  const settingsMutation = useMutation({
    mutationFn: (body: Partial<RepoDoc["settings"]>) =>
      api<RepoDoc>(`/api/v1/repos/${repoId}`, { method: "PATCH", body: JSON.stringify(body) }, "Could not save settings"),
    onSuccess: (updated) => {
      queryClient.setQueryData(["repo", repoId], updated);
      toast.success("Settings saved");
    },
    onError: (e: Error) => toast.error(e.message),
  });

  // --- Sync, or read everything again ---
  const [confirm, confirmDialog] = useConfirm();
  const [syncJobId, setSyncJobId] = useState<string | null>(null);
  const syncMutation = useMutation({
    mutationFn: (kind: "sync" | "reimport") =>
      api<{ job_id: string }>(
        `/api/v1/repos/${repoId}/${kind}`,
        { method: "POST", body: kind === "sync" ? "{}" : undefined },
        "Could not start"
      ),
    onSuccess: (res) => setSyncJobId(res.job_id),
    onError: (e: Error) => toast.error(e.message),
  });
  const reimport = async () => {
    const ok = await confirm({
      title: "Read the code again from the start?",
      body: "This can take several minutes for a big project. Your chats and reviews stay. It counts as one import of your daily limit.",
      confirmLabel: "Read again",
    });
    if (ok) syncMutation.mutate("reimport");
  };
  const jobQuery = useQuery<Job>({
    queryKey: ["job", syncJobId],
    queryFn: () => api<Job>(`/api/v1/jobs/${syncJobId}`, {}, "Could not load the sync status"),
    enabled: !!syncJobId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return !status || status === "queued" || status === "running" ? 1500 : false;
    },
  });
  const job = jobQuery.data;
  const jobStatus = job?.status;
  const syncing = syncMutation.isPending || (!!job && (job.status === "queued" || job.status === "running"));
  useEffect(() => {
    // Files, map, overview and search results are all new after a sync.
    if (jobStatus && jobStatus !== "queued" && jobStatus !== "running") void queryClient.invalidateQueries();
  }, [jobStatus, queryClient]);

  // --- Members ---
  const [newEmail, setNewEmail] = useState("");
  const [newRole, setNewRole] = useState<"viewer" | "editor">("viewer");
  const addMember = useMutation({
    mutationFn: () =>
      api<Member>(
        `/api/v1/repos/${repoId}/members`,
        { method: "POST", body: JSON.stringify({ email: newEmail.trim(), role: newRole }) },
        "Could not add the member"
      ),
    onSuccess: () => {
      setNewEmail("");
      queryClient.invalidateQueries({ queryKey: ["repo-members", repoId] });
      toast.success("Member added");
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const removeMember = useMutation({
    mutationFn: (userId: string) =>
      api<void>(`/api/v1/repos/${repoId}/members/${userId}`, { method: "DELETE" }, "Could not remove the member"),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["repo-members", repoId] }),
    onError: (e: Error) => toast.error(e.message),
  });

  // --- Delete ---
  const [confirmName, setConfirmName] = useState("");
  const deleteRepo = useMutation({
    mutationFn: () => api<void>(`/api/v1/repos/${repoId}`, { method: "DELETE" }, "Could not delete the repository"),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["repos"] });
      toast.success("Repository deleted");
      navigate("/app", { replace: true });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  if (repoQuery.isLoading) {
    return (
      <div className="mx-auto max-w-3xl p-8 text-sm text-zinc-600" role="status">
        Loading repository settings…
      </div>
    );
  }
  if (repoQuery.isError || !repo) {
    return (
      <div className="mx-auto max-w-3xl rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-800" role="alert">
        {(repoQuery.error as Error)?.message || "Repository not found."}
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {confirmDialog}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-zinc-950">Repository settings</h1>
        <p className="mt-1 text-sm text-zinc-600 text-pretty">
          Keep {repo.display_name} up to date, choose what gets indexed, and decide who can use it.
        </p>
      </div>

      <Section title="Details">
        <dl className="grid grid-cols-[minmax(0,10rem)_minmax(0,1fr)] gap-x-4 gap-y-2.5 text-sm">
          <dt className="text-zinc-500">Source</dt>
          <dd className="min-w-0 text-zinc-900">
            {isGitHub && repo.source.url ? (
              <a
                href={repo.source.url}
                target="_blank"
                rel="noopener noreferrer nofollow"
                className="inline-flex items-center gap-1 text-emerald-800 hover:underline"
              >
                <span className="truncate font-mono text-xs">
                  {repo.source.owner}/{repo.source.name}
                </span>
                <ExternalLink className="size-3 shrink-0" />
              </a>
            ) : (
              <span>
                ZIP upload{repo.source.upload_filename && <span className="font-mono text-xs"> · {repo.source.upload_filename}</span>}
              </span>
            )}
          </dd>
          {isGitHub && (
            <>
              <dt className="text-zinc-500">Branch or tag</dt>
              <dd className="font-mono text-xs text-zinc-900">{repo.source.ref || "default branch"}</dd>
            </>
          )}
          <dt className="text-zinc-500">Version read</dt>
          <dd className="font-mono text-xs text-zinc-900">
            {repo.commit_sha && !repo.commit_sha.startsWith("upload_") ? repo.commit_sha.slice(0, 12) : "—"}
          </dd>
          <dt className="text-zinc-500">Status</dt>
          <dd className="text-zinc-900">
            {repo.status === "ready" ? "Ready" : repo.status.charAt(0).toUpperCase() + repo.status.slice(1)}
            {repo.status_message && <span className="text-zinc-600"> · {repo.status_message}</span>}
          </dd>
          <dt className="text-zinc-500">Your access</dt>
          <dd className="text-zinc-900">{myRole.charAt(0).toUpperCase() + myRole.slice(1)}</dd>
        </dl>
      </Section>

      <Section
        title="Sync"
        description={
          isGitHub
            ? "Fetch the latest commit of the tracked branch. Only changed files are parsed and embedded again."
            : "Uploaded repositories cannot be synced. To index a newer version, upload the new ZIP from the dashboard."
        }
      >
          <div className="space-y-3">
            <div className="flex flex-wrap gap-2">
              {isGitHub && (
                <button
                  type="button"
                  className={primaryButton}
                  disabled={!canEdit || syncing || repo.status !== "ready"}
                  onClick={() => syncMutation.mutate("sync")}
                >
                  <RefreshCw className={`size-3.5 ${syncing ? "animate-spin" : ""}`} />
                  {syncing ? "Working…" : "Sync now"}
                </button>
              )}
              <button
                type="button"
                className={secondaryButton}
                disabled={!canEdit || syncing || !["ready", "failed"].includes(repo.status)}
                onClick={() => void reimport()}
                title="Use this after changing the ignored files, or when an import failed"
              >
                Read again from the start
              </button>
            </div>
            {!canEdit && <p className="text-xs text-zinc-600">Only owners and editors can sync.</p>}
            {job && (
              <p
                role="status"
                className={`text-xs ${job.status === "failed" ? "text-red-700" : "text-zinc-700"}`}
              >
                {job.status === "failed"
                  ? `That did not work: ${job.error?.message || job.message}`
                  : job.status === "succeeded"
                    ? `${job.message}${
                        job.counters?.added_files !== undefined
                          ? ` (${job.counters.added_files ?? 0} added, ${job.counters.changed_files ?? 0} changed, ${job.counters.removed_files ?? 0} removed)`
                          : ""
                      }`
                    : job.message || "Waiting for a worker…"}
              </p>
            )}
            {isGitHub && (
              <label className="flex items-center gap-3 border-t border-zinc-200 pt-3 text-sm text-zinc-900">
                <input
                  type="checkbox"
                  className="size-4 accent-emerald-700"
                  checked={repo.settings.auto_sync}
                  disabled={!canEdit || settingsMutation.isPending}
                  onChange={(e) => settingsMutation.mutate({ auto_sync: e.target.checked })}
                />
                Sync by itself after every push to this branch
              </label>
            )}
            {isGitHub && repo.settings.auto_sync && <WebhookHelp />}
            {isGitHub && <LastChanges repoId={repo.id} />}
          </div>
      </Section>

      <Section
        title="Ignored files"
        description="Files or folders RepoGPT should skip, one per line (for example docs/old/** skips that folder). Applies the next time everything is read: use “Read again from the start” above."
      >
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            const list = patterns
              .split("\n")
              .map((p) => p.trim())
              .filter(Boolean);
            settingsMutation.mutate({ extra_ignore_patterns: list });
          }}
        >
          <label htmlFor="ignore-patterns" className="sr-only">
            Ignore patterns
          </label>
          <textarea
            id="ignore-patterns"
            rows={4}
            value={patterns}
            onChange={(e) => setPatterns(e.target.value)}
            disabled={!canEdit}
            placeholder={"docs/generated/**\n*.snap"}
            className={`${inputClass} font-mono text-xs`}
          />
          <button type="submit" className={secondaryButton} disabled={!canEdit || settingsMutation.isPending}>
            Save patterns
          </button>
        </form>
      </Section>

      {isGitHub && (
        <Section
          title="Automatic pull request review"
          description="Review every pull request when it is opened or updated. Results stay in RepoGPT; nothing is posted to GitHub until you publish it."
        >
          <div className="space-y-4">
            <label className="flex items-center gap-3 text-sm text-zinc-900">
              <input
                type="checkbox"
                className="size-4 accent-emerald-700"
                checked={repo.settings.auto_review}
                disabled={!canEdit || settingsMutation.isPending}
                onChange={(e) => settingsMutation.mutate({ auto_review: e.target.checked })}
              />
              Review new pull requests automatically
            </label>
            <label className="flex items-start gap-3 text-sm text-zinc-900">
              <input
                type="checkbox"
                className="mt-0.5 size-4 accent-emerald-700"
                checked={repo.settings.commit_status}
                disabled={!canEdit || !repo.settings.auto_review || settingsMutation.isPending}
                onChange={(e) => settingsMutation.mutate({ commit_status: e.target.checked })}
              />
              <span>
                Show the result as a check mark on the pull request
                <span className="mt-0.5 block text-xs text-zinc-600 text-pretty">
                  Everyone who can see the pull request sees “no serious problems” or “problems found”, not the details.
                  The owner's GitHub token needs the “repo” or “commit statuses: write” permission.
                </span>
              </span>
            </label>
            {repo.settings.auto_review && <WebhookHelp />}
            <p className="text-xs text-zinc-600">
              Reviews run as the repository owner and use the owner's saved GitHub token.
            </p>
          </div>
        </Section>
      )}

      <Section title="Members" description="Viewers can read and ask questions. Editors can also sync, change settings and run reviews.">
        <ul className="divide-y divide-zinc-100">
          {members.map((m) => (
            <li key={m.user_id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
              <span className="min-w-0 truncate text-zinc-900">
                {m.email || m.user_id}
                {m.user_id === me?.id && <span className="text-zinc-500"> (you)</span>}
              </span>
              <span className="flex shrink-0 items-center gap-3">
                <span className="text-xs text-zinc-600">{m.role.charAt(0).toUpperCase() + m.role.slice(1)}</span>
                {isOwner && m.role !== "owner" && (
                  <button
                    type="button"
                    onClick={() => removeMember.mutate(m.user_id)}
                    className="rounded p-1 text-zinc-500 hover:bg-red-50 hover:text-red-700"
                    aria-label={`Remove ${m.email || "member"}`}
                  >
                    <Trash2 className="size-3.5" />
                  </button>
                )}
              </span>
            </li>
          ))}
        </ul>
        {isOwner ? (
          <form
            className="mt-4 flex flex-col gap-2 sm:flex-row"
            onSubmit={(e) => {
              e.preventDefault();
              if (newEmail.trim()) addMember.mutate();
            }}
          >
            <label htmlFor="member-email" className="sr-only">
              Email address
            </label>
            <input
              id="member-email"
              type="email"
              required
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              placeholder="teammate@example.com"
              className={inputClass}
            />
            <label htmlFor="member-role" className="sr-only">
              Role
            </label>
            <select
              id="member-role"
              value={newRole}
              onChange={(e) => setNewRole(e.target.value as "viewer" | "editor")}
              className={`${inputClass} sm:w-32`}
            >
              <option value="viewer">Viewer</option>
              <option value="editor">Editor</option>
            </select>
            <button type="submit" className={primaryButton} disabled={addMember.isPending}>
              <UserPlus className="size-3.5" />
              Add
            </button>
          </form>
        ) : (
          <p className="mt-3 text-xs text-zinc-600">Only the owner can change members.</p>
        )}
      </Section>

      {isOwner && (
        <Section
          tone="danger"
          title="Delete repository"
          description="Deletes everything RepoGPT stored for this repository: its code copy, search data, file map, chats and reviews. This cannot be undone."
        >
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (confirmName === repo.display_name) deleteRepo.mutate();
            }}
          >
            <label htmlFor="confirm-name" className="block text-xs text-zinc-700">
              Type <span className="font-mono font-medium text-zinc-900">{repo.display_name}</span> to confirm
            </label>
            <input
              id="confirm-name"
              value={confirmName}
              onChange={(e) => setConfirmName(e.target.value)}
              autoComplete="off"
              className={inputClass}
            />
            <button
              type="submit"
              disabled={confirmName !== repo.display_name || deleteRepo.isPending}
              className={`${buttonBase} bg-red-700 text-white hover:bg-red-800`}
            >
              <Trash2 className="size-3.5" />
              Delete repository
            </button>
          </form>
        </Section>
      )}
    </div>
  );
};
