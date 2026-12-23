import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router";
import { useConfirm } from "../../components/ui/useConfirm";
import {
  User,
  Shield,
  Activity,
  KeyRound,
  Eye,
  EyeOff,
  CheckCircle2,
  AlertCircle,
  Loader2,
  LogOut,
  Trash2,
  Save,
  Check,
  RefreshCw,
} from "lucide-react";
import { Github } from "../../components/ui/Github";
import { useAuthStore } from "../../stores/authStore";
import { ApiTokenSection } from "./ApiTokenSection";
import {
  getAccessToken,
  getCsrfTokenFromCookie,
  authFetch,
  setAccessToken,
  readApiError,
} from "../../api/client";

interface UserProfile {
  id: string;
  email: string;
  name: string;
  role: string;
  is_active: boolean;
  has_pat?: boolean;
  pat_last4?: string | null;
  created_at?: string;
}

interface QuotaItem {
  current: number;
  limit: number;
  reset_at?: string;
}

interface UsageData {
  quotas: {
    questions?: QuotaItem;
    ingestions?: QuotaItem;
    syncs?: QuotaItem;
    reviews?: QuotaItem;
    tokens?: QuotaItem;
  };
}

export const SettingsPage: React.FC = () => {
  const [confirm, confirmDialog] = useConfirm();
  const navigate = useNavigate();
  const { user: authUser, setUser, logout } = useAuthStore();
  const [deleteConfirm, setDeleteConfirm] = useState("");
  const [deletePassword, setDeletePassword] = useState("");
  const [isDeletingAccount, setIsDeletingAccount] = useState(false);
  const [activeTab, setActiveTab] = useState<"profile" | "github" | "security" | "usage">("profile");

  // Profile State
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [profileName, setProfileName] = useState("");
  const [isSavingProfile, setIsSavingProfile] = useState(false);
  const [profileMessage, setProfileMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // GitHub State
  const [githubPat, setGithubPat] = useState("");
  const [showPat, setShowPat] = useState(false);
  const [isTestingPat, setIsTestingPat] = useState(false);
  const [isSavingPat, setIsSavingPat] = useState(false);
  const [isRevokingPat, setIsRevokingPat] = useState(false);
  const [githubMessage, setGithubMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Security State
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [isChangingPassword, setIsChangingPassword] = useState(false);
  const [isLoggingOutAll, setIsLoggingOutAll] = useState(false);
  const [securityMessage, setSecurityMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Usage State
  const [usage, setUsage] = useState<UsageData | null>(null);
  const [isLoadingUsage, setIsLoadingUsage] = useState(false);

  // Initial Fetch
  useEffect(() => {
    fetchProfile();
    fetchUsage();
  }, []);

  const fetchProfile = async () => {
    try {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/users/me", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data: UserProfile = await res.json();
        setProfile(data);
        setProfileName(data.name || "");
        if (authUser) {
          setUser({
            ...authUser,
            name: data.name,
            role: data.role as "user" | "admin",
          });
        }
      }
    } catch {
      // Fallback to local auth store
    }
  };

  const fetchUsage = async () => {
    setIsLoadingUsage(true);
    try {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/users/me/usage", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data: UsageData = await res.json();
        setUsage(data);
      }
    } catch {
      // Keep silent
    } finally {
      setIsLoadingUsage(false);
    }
  };

  // Handle Profile Update
  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSavingProfile(true);
    setProfileMessage(null);
    try {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/users/me", {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ name: profileName }),
      });
      if (res.ok) {
        const updated = await res.json();
        setProfile(updated);
        setProfileMessage({ type: "success", text: "Profile saved." });
      } else {
        const err = await res.json();
        setProfileMessage({ type: "error", text: err.error?.message || "Failed to update profile." });
      }
    } catch {
      setProfileMessage({ type: "error", text: "Could not save. Check your connection and try again." });
    } finally {
      setIsSavingProfile(false);
    }
  };

  // Handle GitHub PAT Test
  const handleTestPat = async () => {
    setIsTestingPat(true);
    setGithubMessage(null);
    try {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/users/me/github-token/test", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ token: githubPat || undefined }),
      });
      const data = await res.json();
      if (res.ok && data.valid) {
        setGithubMessage({
          type: "success",
          text: `Valid GitHub token! Authenticated as @${data.login || "user"}.`,
        });
      } else {
        setGithubMessage({
          type: "error",
          text: data.message || "Invalid GitHub token or insufficient permissions.",
        });
      }
    } catch {
      setGithubMessage({ type: "error", text: "Could not reach GitHub to check the token. Try again." });
    } finally {
      setIsTestingPat(false);
    }
  };

  // Handle GitHub PAT Save
  const handleSavePat = async () => {
    if (!githubPat.trim()) {
      setGithubMessage({ type: "error", text: "Paste a GitHub token first." });
      return;
    }
    setIsSavingPat(true);
    setGithubMessage(null);
    try {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/users/me/github-token", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ token: githubPat }),
      });
      if (res.ok) {
        setGithubMessage({ type: "success", text: "Token saved. It is stored encrypted." });
        setGithubPat("");
        await fetchProfile();
      } else {
        const err = await res.json();
        setGithubMessage({ type: "error", text: err.error?.message || "Failed to save token." });
      }
    } catch {
      setGithubMessage({ type: "error", text: "Could not save the token. Check your connection and try again." });
    } finally {
      setIsSavingPat(false);
    }
  };

  // Handle GitHub PAT Revocation
  const handleRevokePat = async () => {
    const ok = await confirm({
      title: "Remove your GitHub token?",
      body: "RepoGPT will no longer be able to read your private repositories or post review comments.",
      confirmLabel: "Remove token",
      danger: true,
    });
    if (!ok) return;
    setIsRevokingPat(true);
    setGithubMessage(null);
    try {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/users/me/github-token", {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        setGithubMessage({ type: "success", text: "GitHub access token revoked." });
        await fetchProfile();
      } else {
        setGithubMessage({ type: "error", text: "Could not remove the token. Try again." });
      }
    } catch {
      setGithubMessage({ type: "error", text: "Could not remove the token. Check your connection and try again." });
    } finally {
      setIsRevokingPat(false);
    }
  };

  // Handle Password Change
  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setSecurityMessage(null);

    if (newPassword.length < 10) {
      setSecurityMessage({ type: "error", text: "New password must be at least 10 characters long." });
      return;
    }
    if (newPassword !== confirmPassword) {
      setSecurityMessage({ type: "error", text: "New passwords do not match." });
      return;
    }

    setIsChangingPassword(true);
    try {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/users/me/password", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      if (res.ok) {
        // The server signed out every session and started a new one for this tab.
        const body = await res.json();
        if (body.access_token) setAccessToken(body.access_token);
        setSecurityMessage({ type: "success", text: "Password changed. Other devices were signed out." });
        setCurrentPassword("");
        setNewPassword("");
        setConfirmPassword("");
      } else {
        const err = await res.json();
        setSecurityMessage({ type: "error", text: err.error?.message || "Failed to update password." });
      }
    } catch {
      setSecurityMessage({ type: "error", text: "Could not change the password. Check your connection and try again." });
    } finally {
      setIsChangingPassword(false);
    }
  };

  // Handle Logout All Devices
  const handleLogoutAll = async () => {
    const ok = await confirm({
      title: "Sign out everywhere?",
      body: "Every browser signed in to this account, including this one, will be signed out.",
      confirmLabel: "Sign out everywhere",
      danger: true,
    });
    if (!ok) return;
    setIsLoggingOutAll(true);
    try {
      const token = getAccessToken();
      const csrfToken = getCsrfTokenFromCookie() || "";
      await authFetch("/api/v1/auth/logout-all", {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "X-CSRF-Token": csrfToken,
        },
      });
      logout();
      navigate("/login");
    } catch {
      logout();
      navigate("/login");
    } finally {
      setIsLoggingOutAll(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      {confirmDialog}
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-zinc-950 text-balance">Settings</h1>
        <p className="text-sm text-zinc-500 mt-1 text-pretty">
          Your profile, GitHub access, password and daily limits.
        </p>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-zinc-200 gap-2 overflow-x-auto overflow-y-hidden [&>button]:shrink-0 [&>button]:whitespace-nowrap">
        <button
          onClick={() => setActiveTab("profile")}
          className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px cursor-pointer ${
            activeTab === "profile"
              ? "border-emerald-600 text-emerald-700"
              : "border-transparent text-zinc-500 hover:text-zinc-900"
          }`}
        >
          <User className="size-4" />
          Profile
        </button>
        <button
          onClick={() => setActiveTab("github")}
          className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px cursor-pointer ${
            activeTab === "github"
              ? "border-emerald-600 text-emerald-700"
              : "border-transparent text-zinc-500 hover:text-zinc-900"
          }`}
        >
          <Github className="size-4" />
          GitHub
        </button>
        <button
          onClick={() => setActiveTab("security")}
          className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px cursor-pointer ${
            activeTab === "security"
              ? "border-emerald-600 text-emerald-700"
              : "border-transparent text-zinc-500 hover:text-zinc-900"
          }`}
        >
          <Shield className="size-4" />
          Security
        </button>
        <button
          onClick={() => setActiveTab("usage")}
          className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px cursor-pointer ${
            activeTab === "usage"
              ? "border-emerald-600 text-emerald-700"
              : "border-transparent text-zinc-500 hover:text-zinc-900"
          }`}
        >
          <Activity className="size-4" />
          Usage
        </button>
      </div>

      {/* Tab 1: Profile */}
      {activeTab === "profile" && (
        <div className="bg-white border border-zinc-200 rounded-xl p-6 shadow-xs space-y-6">
          <div>
            <h2 className="text-lg font-semibold text-zinc-900 text-balance">Profile</h2>
            <p className="text-sm text-zinc-500 text-pretty">The name shown on your account.</p>
          </div>

          {profileMessage && (
            <div
              className={`p-3 rounded-lg flex items-center gap-2 text-sm ${
                profileMessage.type === "success"
                  ? "bg-green-50 border border-green-200 text-green-800"
                  : "bg-red-50 border border-red-200 text-red-700"
              }`}
            >
              {profileMessage.type === "success" ? <CheckCircle2 className="size-4" /> : <AlertCircle className="size-4" />}
              {profileMessage.text}
            </div>
          )}

          <form onSubmit={handleSaveProfile} className="space-y-4 max-w-xl">
            <div>
              <label htmlFor="settings-full-name" className="block text-xs font-semibold text-zinc-700 mb-1">
                Full name
              </label>
              <input id="settings-full-name"
                type="text"
                value={profileName}
                onChange={(e) => setProfileName(e.target.value)}
                placeholder="Ada Lovelace"
                className="w-full bg-white border border-zinc-200 rounded-lg px-3 py-2 text-zinc-900 text-sm focus:outline-none focus:border-emerald-500 shadow-xs"
              />
            </div>

            <div>
              <label htmlFor="settings-email-address" className="block text-xs font-semibold text-zinc-700 mb-1">
                Email address
              </label>
              <input id="settings-email-address"
                type="text"
                disabled
                value={profile?.email || authUser?.email || ""}
                className="w-full bg-zinc-100 border border-zinc-200 rounded-lg px-3 py-2 text-zinc-500 text-sm cursor-not-allowed"
              />
              <span className="text-[11px] text-zinc-500">Email cannot be changed directly.</span>
            </div>

            <div className="pt-2 flex items-center gap-4">
              <button
                type="submit"
                disabled={isSavingProfile}
                className="inline-flex items-center gap-2 px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-medium rounded-lg transition-colors disabled:opacity-50 cursor-pointer shadow-xs"
              >
                {isSavingProfile ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />}
                Save profile
              </button>
              {profile?.created_at && (
                <span className="text-xs text-zinc-500 tabular-nums">
                  Member since {new Date(profile.created_at).toLocaleDateString()}
                </span>
              )}
            </div>
          </form>
        </div>
      )}

      {/* Tab 2: GitHub Integration */}
      {activeTab === "github" && (
        <div className="bg-white border border-zinc-200 rounded-xl p-6 shadow-xs space-y-6">
          <div>
            <h2 className="text-lg font-semibold text-zinc-900 text-balance">GitHub access token</h2>
            <p className="text-sm text-zinc-500 text-pretty">
              A GitHub access token lets RepoGPT read your private repositories and post review comments.
              Create one on GitHub under Settings → Developer settings → Personal access tokens.
            </p>
          </div>

          {/* Scopes Reminder Banner */}
          <div className="bg-zinc-50 border border-zinc-200 rounded-lg p-4 flex items-start gap-3 text-sm text-zinc-800">
            <Github className="size-5 text-zinc-800 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-zinc-900">Permissions to give the token</p>
              <p className="text-xs text-emerald-700 mt-0.5 text-pretty">
                Tick <code className="bg-emerald-100 px-1.5 py-0.5 rounded text-emerald-900 font-mono text-[11px] border border-emerald-200">repo</code> (read your repositories and comment on pull requests) and <code className="bg-emerald-100 px-1.5 py-0.5 rounded text-emerald-900 font-mono text-[11px] border border-emerald-200">read:user</code> (see your GitHub username).
              </p>
            </div>
          </div>

          {githubMessage && (
            <div
              className={`p-3 rounded-lg flex items-center gap-2 text-sm ${
                githubMessage.type === "success"
                  ? "bg-green-50 border border-green-200 text-green-800"
                  : "bg-red-50 border border-red-200 text-red-700"
              }`}
            >
              {githubMessage.type === "success" ? <CheckCircle2 className="size-4" /> : <AlertCircle className="size-4" />}
              {githubMessage.text}
            </div>
          )}

          {/* Current Status */}
          <div className="flex items-center justify-between p-4 bg-zinc-50 rounded-lg border border-zinc-200">
            <div className="flex items-center gap-3">
              <div className="size-10 rounded-full bg-zinc-200 flex items-center justify-center text-zinc-700">
                <Github className="size-5" />
              </div>
              <div>
                <p className="text-sm font-medium text-zinc-900">
                  {profile?.has_pat ? (
                    <>
                      Token saved, ending in <span className="font-mono">{profile.pat_last4 || "····"}</span>
                    </>
                  ) : (
                    "No GitHub token saved"
                  )}
                </p>
                <p className="text-xs text-zinc-500">
                  {profile?.has_pat
                    ? "Stored encrypted. It is used for private repositories and publishing reviews."
                    : "Add a token below to index private repositories and publish reviews."}
                </p>
              </div>
            </div>
            {profile?.has_pat && (
              <button
                onClick={handleRevokePat}
                disabled={isRevokingPat}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-red-50 hover:bg-rose-100 text-red-700 border border-red-200 rounded-lg text-xs font-medium transition-colors cursor-pointer"
              >
                {isRevokingPat ? <Loader2 className="size-3.5 animate-spin" /> : <Trash2 className="size-3.5" />}
                Revoke token
              </button>
            )}
          </div>

          {/* PAT Input */}
          <div className="space-y-4 max-w-xl">
            <div>
              <label htmlFor="settings-personal-access-token-pat" className="block text-xs font-semibold text-zinc-700 mb-1">
                GitHub access token
              </label>
              <div className="relative">
                <input id="settings-personal-access-token-pat"
                  type={showPat ? "text" : "password"}
                  value={githubPat}
                  onChange={(e) => setGithubPat(e.target.value)}
                  placeholder="ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
                  className="w-full bg-white border border-zinc-200 rounded-lg pl-3 pr-10 py-2 text-zinc-900 text-sm font-mono focus:outline-none focus:border-emerald-500 shadow-xs"
                />
                <button
                  type="button"
                  aria-label={showPat ? "Hide personal access token" : "Show personal access token"}
                  onClick={() => setShowPat(!showPat)}
                  className="absolute right-3 top-2.5 text-zinc-500 hover:text-zinc-600 transition-colors cursor-pointer"
                >
                  {showPat ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={handleSavePat}
                disabled={isSavingPat || !githubPat}
                className="inline-flex items-center gap-2 px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-medium rounded-lg transition-colors disabled:opacity-50 cursor-pointer shadow-xs"
              >
                {isSavingPat ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />}
                Save token
              </button>
              <button
                type="button"
                onClick={handleTestPat}
                disabled={isTestingPat}
                className="inline-flex items-center gap-2 px-4 py-2 bg-white hover:bg-zinc-50 border border-zinc-200 text-zinc-700 text-sm font-medium rounded-lg transition-colors disabled:opacity-50 cursor-pointer shadow-xs"
              >
                {isTestingPat ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
                Test connection
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Tab 3: Security */}
      {activeTab === "security" && (
        <div className="bg-white border border-zinc-200 rounded-xl p-6 shadow-xs space-y-8">
          {/* Change Password Form */}
          <div className="space-y-6">
            <div>
              <h2 className="text-lg font-semibold text-zinc-900 text-balance">Password</h2>
              <p className="text-sm text-zinc-500 text-pretty">
                Changing your password signs you out on every other device.
              </p>
            </div>

            {securityMessage && (
              <div
                className={`p-3 rounded-lg flex items-center gap-2 text-sm ${
                  securityMessage.type === "success"
                    ? "bg-green-50 border border-green-200 text-green-800"
                    : "bg-red-50 border border-red-200 text-red-700"
                }`}
              >
                {securityMessage.type === "success" ? <CheckCircle2 className="size-4" /> : <AlertCircle className="size-4" />}
                {securityMessage.text}
              </div>
            )}

            <form onSubmit={handleChangePassword} className="space-y-4 max-w-xl">
              <div>
                <label htmlFor="settings-current-password" className="block text-xs font-semibold text-zinc-700 mb-1">
                  Current password
                </label>
                <input id="settings-current-password"
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="w-full bg-white border border-zinc-200 rounded-lg px-3 py-2 text-zinc-900 text-sm focus:outline-none focus:border-emerald-500 shadow-xs"
                  required
                />
              </div>

              <div>
                <label htmlFor="settings-new-password" className="block text-xs font-semibold text-zinc-700 mb-1">
                  New password (at least 10 characters)
                </label>
                <input id="settings-new-password"
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full bg-white border border-zinc-200 rounded-lg px-3 py-2 text-zinc-900 text-sm focus:outline-none focus:border-emerald-500 shadow-xs"
                  required
                />
              </div>

              <div>
                <label htmlFor="settings-confirm-new-password" className="block text-xs font-semibold text-zinc-700 mb-1">
                  Confirm new password
                </label>
                <input id="settings-confirm-new-password"
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="w-full bg-white border border-zinc-200 rounded-lg px-3 py-2 text-zinc-900 text-sm focus:outline-none focus:border-emerald-500 shadow-xs"
                  required
                />
              </div>

              <button
                type="submit"
                disabled={isChangingPassword}
                className="inline-flex items-center gap-2 px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-medium rounded-lg transition-colors disabled:opacity-50 cursor-pointer shadow-xs"
              >
                {isChangingPassword ? <Loader2 className="size-4 animate-spin" /> : <KeyRound className="size-4" />}
                Update password
              </button>
            </form>
          </div>

          <hr className="border-zinc-200" />

          {/* Active Sessions */}
          <div className="space-y-4">
            <div>
              <h2 className="text-lg font-semibold text-zinc-900 text-balance">Signed-in devices</h2>
              <p className="text-sm text-zinc-500 text-pretty">
                If you think someone else is using your account, sign out everywhere and change your password.
              </p>
            </div>

            <div className="flex items-center justify-between p-4 bg-zinc-50 rounded-lg border border-zinc-200">
              <div>
                <p className="text-sm font-medium text-zinc-900">This browser</p>
                <p className="text-xs text-emerald-700 font-medium">Signed in now</p>
              </div>
              <button
                onClick={handleLogoutAll}
                disabled={isLoggingOutAll}
                className="inline-flex items-center gap-1.5 px-3 py-2 bg-red-50 hover:bg-rose-100 text-red-700 border border-red-200 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 cursor-pointer"
              >
                {isLoggingOutAll ? <Loader2 className="size-3.5 animate-spin" /> : <LogOut className="size-3.5" />}
                Log out of all devices
              </button>
            </div>
          </div>

          <hr className="border-zinc-200" />
          <ApiTokenSection />

          <div className="border-t border-zinc-200 pt-6 space-y-3">
            <div>
              <h2 className="text-lg font-semibold text-red-800">Delete account</h2>
              <p className="text-sm text-zinc-600 text-pretty">
                Deletes your account, the repositories you own (with their code, index, chats and reviews), your
                chats on shared repositories, and your uploaded benchmarks. This cannot be undone.
              </p>
            </div>
            <form
              className="max-w-md space-y-3"
              onSubmit={async (e) => {
                e.preventDefault();
                if (deleteConfirm !== "DELETE") return;
                setIsDeletingAccount(true);
                try {
                  const res = await authFetch("/api/v1/users/me", {
                    method: "DELETE",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ password: deletePassword }),
                  });
                  if (!res.ok) throw new Error(await readApiError(res, "Could not delete the account"));
                  logout();
                  navigate("/", { replace: true });
                } catch (err) {
                  setSecurityMessage({ type: "error", text: (err as Error).message });
                  setIsDeletingAccount(false);
                }
              }}
            >
              <label htmlFor="settings-delete-confirm" className="block text-xs text-zinc-700">
                Type <span className="font-mono font-medium text-zinc-900">DELETE</span> to confirm
              </label>
              <input
                id="settings-delete-confirm"
                value={deleteConfirm}
                onChange={(e) => setDeleteConfirm(e.target.value)}
                autoComplete="off"
                className="w-full bg-white border border-zinc-200 rounded-lg px-3 py-2 text-zinc-900 text-sm focus:outline-none focus:border-red-600 shadow-xs"
              />
              <label htmlFor="settings-delete-password" className="block text-xs text-zinc-700">
                Your password
              </label>
              <input
                id="settings-delete-password"
                type="password"
                value={deletePassword}
                onChange={(e) => setDeletePassword(e.target.value)}
                autoComplete="current-password"
                className="w-full bg-white border border-zinc-200 rounded-lg px-3 py-2 text-zinc-900 text-sm focus:outline-none focus:border-red-600 shadow-xs"
              />
              <button
                type="submit"
                disabled={deleteConfirm !== "DELETE" || !deletePassword || isDeletingAccount}
                className="inline-flex items-center gap-1.5 px-3 py-2 bg-red-700 hover:bg-red-800 text-white rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 cursor-pointer"
              >
                {isDeletingAccount ? <Loader2 className="size-3.5 animate-spin" /> : <Trash2 className="size-3.5" />}
                Delete my account
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Tab 4: Usage & Quotas */}
      {activeTab === "usage" && (
        <div className="bg-white border border-zinc-200 rounded-xl p-6 shadow-xs space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-lg font-semibold text-zinc-900 text-balance">Daily limits</h2>
              <p className="text-sm text-zinc-500 text-pretty">
                Limits reset every day at midnight UTC.
              </p>
            </div>
            <button
              onClick={fetchUsage}
              disabled={isLoadingUsage}
              aria-label="Refresh"
              className="p-2 text-zinc-500 hover:text-zinc-900 rounded-lg hover:bg-zinc-100 transition-colors cursor-pointer"
            >
              <RefreshCw className={`size-4 ${isLoadingUsage ? "animate-spin" : ""}`} />
            </button>
          </div>

          {usage?.quotas ? (
            <div className="divide-y divide-zinc-200 border-t border-zinc-200">
              {(
                [
                  ["Questions asked", "questions", "questions"],
                  ["Repositories added", "ingestions", "repositories"],
                  ["Repositories synced", "syncs", "syncs"],
                  ["Reviews started", "reviews", "reviews"],
                  ["AI tokens used", "tokens", "tokens"],
                ] as const
              ).map(([title, key, unit]) => (
                <QuotaRow
                  key={key}
                  title={title}
                  current={usage.quotas[key]?.current}
                  limit={usage.quotas[key]?.limit}
                  unit={unit}
                />
              ))}
            </div>
          ) : (
            <p role="status" className="border-t border-zinc-200 pt-4 text-sm text-zinc-600">
              {isLoadingUsage ? "Loading your usage…" : "Could not load your usage. Use the refresh button to try again."}
            </p>
          )}
        </div>
      )}
    </div>
  );
};

interface QuotaRowProps {
  title: string;
  current?: number;
  limit?: number;
  unit: string;
}

const QuotaRow: React.FC<QuotaRowProps> = ({ title, current, limit, unit }) => {
  const known = current !== undefined && limit !== undefined;
  const percentage = known ? Math.min(100, Math.round((current / (limit || 1)) * 100)) : 0;

  return (
    <div className="space-y-2 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span className="text-sm font-medium text-zinc-900">{title}</span>
        <span className="text-xs text-zinc-600 tabular-nums">
          {known ? `${current.toLocaleString()} of ${limit.toLocaleString()} ${unit}` : "—"}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={title}
        aria-valuenow={percentage}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-200"
      >
        <div
          className={`h-full rounded-full ${percentage >= 90 ? "bg-red-700" : percentage >= 75 ? "bg-amber-500" : "bg-green-700"}`}
          style={{ width: `${percentage}%` }}
        />
      </div>
    </div>
  );
};
