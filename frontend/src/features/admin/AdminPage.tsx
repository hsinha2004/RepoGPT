import { useState, useEffect } from "react";
import {
  Users,
  Activity,
  Server,
  FileText,
  Search,
  KeyRound,
  RotateCcw,
  CheckCircle2,
  X,
  RefreshCw,
  FolderGit2,
  Cpu,
} from "lucide-react";
import { authFetch, readApiError } from "../../api/client";
import { useConfirm } from "../../components/ui/useConfirm";
import { toast } from "sonner";
import { DialogOverlay } from "../../components/ui/DialogOverlay";

interface AdminUser {
  id: string;
  email: string;
  name: string;
  role: "user" | "admin";
  is_active: boolean;
  created_at: string;
  last_login_at?: string | null;
}

interface AdminJob {
  id: string;
  type: string;
  repo_id: string;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  stage: string;
  progress: number;
  message: string;
  created_at: string;
}

interface AdminStats {
  total_users: number;
  total_repositories: number;
  total_jobs: number;
  system_status: string;
  llm_provider: string;
  vector_store: string;
}

interface AuditLog {
  _id: string;
  actor_id: string;
  action: string;
  target_type: string;
  target_id: string;
  ip?: string;
  created_at: string;
  metadata?: Record<string, unknown>;
}

export const AdminPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<"users" | "jobs" | "stats" | "audit">("users");

  // State
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [jobs, setJobs] = useState<AdminJob[]>([]);
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  // Filters & Modals
  const [userSearch, setUserSearch] = useState("");
  const [jobStatusFilter, setJobStatusFilter] = useState("all");
  const [auditActionFilter, setAuditActionFilter] = useState("all");
  const [resetPasswordUserId, setResetPasswordUserId] = useState<string | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [isResetting, setIsResetting] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [confirm, confirmDialog] = useConfirm();

  useEffect(() => {
    fetchActiveTabData();
  }, [activeTab]);

  const fetchActiveTabData = async () => {
    setIsLoading(true);
    setSuccessMessage(null);
    setLoadError(null);
    const load = async <T,>(path: string, show: (data: T) => void) => {
      const res = await authFetch(`/api/v1/admin/${path}`);
      if (!res.ok) throw new Error(await readApiError(res, "Could not load this page."));
      show(await res.json());
    };
    try {
      if (activeTab === "users") await load("users?limit=200", setUsers);
      else if (activeTab === "jobs") await load("jobs?limit=200", setJobs);
      else if (activeTab === "stats") await load("stats", setStats);
      else await load("audit-logs", setAuditLogs);
    } catch (e) {
      setLoadError((e as Error).message);
    } finally {
      setIsLoading(false);
    }
  };

  /** Sends one admin action; the server's own explanation is shown when it refuses. */
  const act = async (path: string, method: string, body?: unknown): Promise<boolean> => {
    try {
      const res = await authFetch(`/api/v1/admin/${path}`, {
        method,
        headers: body ? { "Content-Type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
      if (!res.ok) throw new Error(await readApiError(res, "That did not work. Try again."));
      return true;
    } catch (e) {
      toast.error((e as Error).message);
      return false;
    }
  };

  const updateUser = async (user: AdminUser, change: Partial<Pick<AdminUser, "role" | "is_active">>) => {
    if (await act(`users/${user.id}`, "PATCH", change))
      setUsers((prev) => prev.map((u) => (u.id === user.id ? { ...u, ...change } : u)));
  };

  const handleToggleUserActive = async (user: AdminUser) => {
    if (user.is_active) {
      const ok = await confirm({
        title: `Turn off the account of ${user.name}?`,
        body: "This person is signed out and can no longer sign in. You can turn the account on again.",
        confirmLabel: "Turn off",
        danger: true,
      });
      if (!ok) return;
    }
    await updateUser(user, { is_active: !user.is_active });
  };

  const handleToggleUserRole = async (user: AdminUser) => {
    const role = user.role === "admin" ? "user" : "admin";
    const ok = await confirm(
      role === "admin"
        ? {
            title: `Make ${user.name} an administrator?`,
            body: "Administrators can open every repository and manage every account.",
            confirmLabel: "Make administrator",
            danger: true,
          }
        : {
            title: `Remove administrator rights from ${user.name}?`,
            body: "This person keeps the account and their own repositories.",
            confirmLabel: "Remove rights",
            danger: true,
          }
    );
    if (ok) await updateUser(user, { role });
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetPasswordUserId || !newPassword) return;
    setIsResetting(true);
    if (await act(`users/${resetPasswordUserId}/reset-password`, "POST", { new_password: newPassword })) {
      setResetPasswordUserId(null);
      setNewPassword("");
      setSuccessMessage("Password reset. This person must choose a new one at the next sign-in.");
    }
    setIsResetting(false);
  };

  const handleRetryJob = async (jobId: string) => {
    if (await act(`jobs/${jobId}/retry`, "POST")) {
      toast.success("The job starts again.");
      void fetchActiveTabData();
    }
  };

  const filteredUsers = users.filter(
    (u) =>
      u.email.toLowerCase().includes(userSearch.toLowerCase()) ||
      u.name.toLowerCase().includes(userSearch.toLowerCase())
  );

  const filteredJobs = jobs.filter((j) => {
    if (jobStatusFilter === "all") return true;
    return j.status === jobStatusFilter;
  });

  const filteredAuditLogs = auditLogs.filter((l) => {
    if (auditActionFilter === "all") return true;
    return l.action.toLowerCase().includes(auditActionFilter.toLowerCase());
  });

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-12">
      {confirmDialog}
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-4 border-b border-zinc-200">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-zinc-950 text-balance">Administration</h1>
          </div>
          <p className="text-xs text-zinc-500 mt-1 text-pretty">
            Manage users, watch background jobs, check system health and see who did what.
          </p>
        </div>

        <button
          onClick={fetchActiveTabData}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-zinc-50 border border-zinc-200 rounded-lg text-xs font-medium text-zinc-700 shadow-xs transition-colors cursor-pointer"
        >
          <RefreshCw className={`size-3.5 ${isLoading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {successMessage && (
        <div className="p-3 bg-green-50 border border-green-200 rounded-lg text-xs text-green-800 flex items-center gap-2">
          <CheckCircle2 className="size-4 shrink-0" />
          <span>{successMessage}</span>
        </div>
      )}

      {loadError && (
        <p role="alert" className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-800">
          {loadError}
        </p>
      )}

      {/* Tabs */}
      <div className="flex items-center gap-1 border-b border-zinc-200">
        <button
          onClick={() => setActiveTab("users")}
          className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px cursor-pointer ${
            activeTab === "users"
              ? "border-emerald-600 text-zinc-900 font-semibold"
              : "border-transparent text-zinc-500 hover:text-zinc-700 hover:border-zinc-300"
          }`}
        >
          <Users className="size-4" />
          Users & access
        </button>

        <button
          onClick={() => setActiveTab("jobs")}
          className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px cursor-pointer ${
            activeTab === "jobs"
              ? "border-emerald-600 text-zinc-900 font-semibold"
              : "border-transparent text-zinc-500 hover:text-zinc-700 hover:border-zinc-300"
          }`}
        >
          <Activity className="size-4" />
          Background jobs
        </button>

        <button
          onClick={() => setActiveTab("stats")}
          className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px cursor-pointer ${
            activeTab === "stats"
              ? "border-emerald-600 text-zinc-900 font-semibold"
              : "border-transparent text-zinc-500 hover:text-zinc-700 hover:border-zinc-300"
          }`}
        >
          <Server className="size-4" />
          System health
        </button>

        <button
          onClick={() => setActiveTab("audit")}
          className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px cursor-pointer ${
            activeTab === "audit"
              ? "border-emerald-600 text-zinc-900 font-semibold"
              : "border-transparent text-zinc-500 hover:text-zinc-700 hover:border-zinc-300"
          }`}
        >
          <FileText className="size-4" />
          Activity log
        </button>
      </div>

      {/* TAB 1: USERS */}
      {activeTab === "users" && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="relative w-72">
              <Search className="size-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
              <input aria-label="Search by name or email"
                type="text"
                placeholder="Search by name or email..."
                value={userSearch}
                onChange={(e) => setUserSearch(e.target.value)}
                className="w-full bg-white border border-zinc-200 rounded-lg pl-8 pr-3 py-1.5 text-xs text-zinc-800 placeholder:text-zinc-500 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 shadow-xs"
              />
            </div>
            <span className="text-xs text-zinc-500 tabular-nums">{filteredUsers.length} registered accounts</span>
          </div>

          <div className="border border-zinc-200 rounded-xl bg-white shadow-xs overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-500 text-xs">
                <tr>
                  <th className="py-2.5 px-4 font-semibold">User</th>
                  <th className="py-2.5 px-4 font-semibold">Role</th>
                  <th className="py-2.5 px-4 font-semibold">Status</th>
                  <th className="py-2.5 px-4 font-semibold">Created</th>
                  <th className="py-2.5 px-4 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-200">
                {filteredUsers.map((u) => (
                  <tr key={u.id} className="hover:bg-zinc-50/80 transition-colors">
                    <td className="py-2.5 px-4">
                      <div className="font-medium text-zinc-900">{u.name}</div>
                      <div className="text-[11px] font-mono text-zinc-500">{u.email}</div>
                    </td>
                    <td className="py-2.5 px-4">
                      <button
                        onClick={() => void handleToggleUserRole(u)}
                        title="Click to switch between user and admin"
                        className={`px-2 py-0.5 rounded-full text-xs  font-semibold border cursor-pointer ${
                          u.role === "admin"
                            ? "bg-rose-50 text-rose-700 border-rose-200"
                            : "bg-green-50 text-green-800 border-green-200"
                        }`}
                      >
                        {u.role}
                      </button>
                    </td>
                    <td className="py-2.5 px-4">
                      <button
                        onClick={() => void handleToggleUserActive(u)}
                        title="Click to turn this account on or off"
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium border cursor-pointer ${
                          u.is_active
                            ? "bg-green-50 text-green-700 border-green-200"
                            : "bg-zinc-100 text-zinc-500 border-zinc-200"
                        }`}
                      >
                        {u.is_active ? "Active" : "Disabled"}
                      </button>
                    </td>
                    <td className="py-2.5 px-4 font-mono text-zinc-500 tabular-nums">
                      {new Date(u.created_at).toLocaleDateString()}
                    </td>
                    <td className="py-2.5 px-4 text-right space-x-2">
                      <button
                        onClick={() => {
                          setResetPasswordUserId(u.id);
                          setNewPassword("");
                        }}
                        className="p-1 rounded bg-white hover:bg-zinc-50 text-zinc-700 hover:text-zinc-900 border border-zinc-200 text-xs inline-flex items-center gap-1 px-2 py-1 shadow-xs cursor-pointer transition-colors"
                      >
                        <KeyRound className="size-3.5 text-amber-700" />
                        Reset password
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 2: JOBS */}
      {activeTab === "jobs" && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <select aria-label="Filter jobs by status"
              value={jobStatusFilter}
              onChange={(e) => setJobStatusFilter(e.target.value)}
              className="bg-white border border-zinc-200 rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 shadow-xs"
            >
              <option value="all">All job statuses</option>
              <option value="queued">Queued</option>
              <option value="running">Running</option>
              <option value="succeeded">Succeeded</option>
              <option value="failed">Failed</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <span className="text-xs text-zinc-500 tabular-nums">{filteredJobs.length} jobs</span>
          </div>

          <div className="border border-zinc-200 rounded-xl bg-white shadow-xs overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-500 text-xs">
                <tr>
                  <th className="py-2.5 px-4 font-semibold">Job type</th>
                  <th className="py-2.5 px-4 font-semibold">Status</th>
                  <th className="py-2.5 px-4 font-semibold">Progress</th>
                  <th className="py-2.5 px-4 font-semibold">Message</th>
                  <th className="py-2.5 px-4 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-200">
                {filteredJobs.map((j) => (
                  <tr key={j.id} className="hover:bg-zinc-50/80 transition-colors">
                    <td className="py-2.5 px-4 font-mono font-medium text-zinc-900">{j.type}</td>
                    <td className="py-2.5 px-4">
                      <span
                        className={`px-2 py-0.5 rounded-full text-xs border ${
                          j.status === "succeeded"
                            ? "bg-green-50 text-green-700 border-green-200"
                            : j.status === "running"
                            ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                            : j.status === "failed"
                            ? "bg-rose-50 text-rose-700 border-rose-200"
                            : "bg-zinc-100 text-zinc-600 border-zinc-200"
                        }`}
                      >
                        {j.status}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 font-mono text-zinc-700 tabular-nums">
                      {j.progress}% • {j.stage}
                    </td>
                    <td className="py-2.5 px-4 text-zinc-600 max-w-xs truncate" title={j.message}>{j.message}</td>
                    <td className="py-2.5 px-4 text-right">
                      {(j.status === "failed" || j.status === "cancelled") && (
                        <button
                          onClick={() => handleRetryJob(j.id)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded bg-white hover:bg-zinc-50 text-zinc-700 hover:text-zinc-900 border border-zinc-200 text-xs shadow-xs cursor-pointer transition-colors"
                        >
                          <RotateCcw className="size-3.5 text-emerald-700" />
                          Retry
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: STATS */}
      {activeTab === "stats" && stats && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="bg-white border border-zinc-200 rounded-xl p-5 space-y-2 shadow-xs">
            <div className="text-xs text-zinc-500 flex items-center justify-between">
              <span>Total accounts</span>
              <Users className="size-4 text-zinc-500" />
            </div>
            <div className="text-3xl font-semibold text-zinc-950 tabular-nums">{stats.total_users}</div>
            <p className="text-[11px] text-zinc-500">People who signed up</p>
          </div>

          <div className="bg-white border border-zinc-200 rounded-xl p-5 space-y-2 shadow-xs">
            <div className="text-xs text-zinc-500 flex items-center justify-between">
              <span>Repositories</span>
              <FolderGit2 className="size-4 text-zinc-500" />
            </div>
            <div className="text-3xl font-semibold text-zinc-950 tabular-nums">{stats.total_repositories}</div>
            <p className="text-[11px] text-zinc-500">Projects added</p>
          </div>

          <div className="bg-white border border-zinc-200 rounded-xl p-5 space-y-2 shadow-xs">
            <div className="text-xs text-zinc-500 flex items-center justify-between">
              <span>Background jobs</span>
              <Cpu className="size-4 text-zinc-500" />
            </div>
            <div className="text-3xl font-semibold text-zinc-950 tabular-nums">{stats.total_jobs}</div>
            <p className="text-[11px] text-zinc-500">Importing and syncing</p>
          </div>
        </div>
      )}

      {/* TAB 4: AUDIT LOGS */}
      {activeTab === "audit" && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <select aria-label="Filter the activity log"
              value={auditActionFilter}
              onChange={(e) => setAuditActionFilter(e.target.value)}
              className="bg-white border border-zinc-200 rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 shadow-xs"
            >
              <option value="all">All activity</option>
              <option value="login">Login</option>
              <option value="admin">Admin operations</option>
              <option value="repo">Repository changes</option>
            </select>
            <span className="text-xs text-zinc-500 tabular-nums">{filteredAuditLogs.length} audit entries</span>
          </div>

          <div className="border border-zinc-200 rounded-xl bg-white shadow-xs overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-500 text-xs">
                <tr>
                  <th className="py-2.5 px-4 font-semibold">Action</th>
                  <th className="py-2.5 px-4 font-semibold">Done by</th>
                  <th className="py-2.5 px-4 font-semibold">On</th>
                  <th className="py-2.5 px-4 font-semibold">When</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-200">
                {filteredAuditLogs.map((log) => (
                  <tr key={log._id} className="hover:bg-zinc-50/80 transition-colors">
                    <td className="py-2.5 px-4 font-mono font-semibold text-emerald-700">
                      {log.action}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-zinc-700">{log.actor_id}</td>
                    <td className="py-2.5 px-4 font-mono text-zinc-600">
                      {log.target_type}:{log.target_id}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-zinc-500 tabular-nums">
                      {new Date(log.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Reset Password Modal */}
      {resetPasswordUserId && (
        <DialogOverlay label="Reset account password" onClose={() => setResetPasswordUserId(null)} className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4">
          <div className="bg-white border border-zinc-200 rounded-xl max-w-sm w-full p-6 shadow-overlay space-y-4">
            <div className="flex items-center justify-between pb-2 border-b border-zinc-200">
              <h3 className="text-sm font-semibold text-zinc-900">Reset account password</h3>
              <button
                type="button"
                onClick={() => setResetPasswordUserId(null)}
                aria-label="Close dialog"
                className="text-zinc-500 hover:text-zinc-600 cursor-pointer"
              >
                <X className="size-4" />
              </button>
            </div>
            <form onSubmit={handleResetPassword} className="space-y-3">
              <div>
                <label htmlFor="admin-new-password" className="block text-xs font-medium text-zinc-700 mb-1">
                  New password (at least 10 characters)
                </label>
                <input id="admin-new-password"
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  minLength={10}
                  required
                  placeholder="A temporary password for this person"
                  className="w-full bg-white border border-zinc-200 rounded-lg px-3 py-1.5 text-xs text-zinc-800 placeholder:text-zinc-500 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 shadow-xs"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setResetPasswordUserId(null)}
                  className="px-3 py-1.5 text-xs text-zinc-600 hover:text-zinc-800 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isResetting || newPassword.length < 10}
                  className="px-3 py-1.5 bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white rounded-lg text-xs font-medium transition-colors cursor-pointer shadow-xs"
                >
                  {isResetting ? "Resetting..." : "Save Password"}
                </button>
              </div>
            </form>
          </div>
        </DialogOverlay>
      )}
    </div>
  );
};
