import React, { useState } from "react";
import { KeyRound, Loader2, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { apiClient } from "../../api/client";
import { useAuthStore } from "../../stores/authStore";
import { useConfirm } from "../../components/ui/useConfirm";

const code = "block overflow-x-auto whitespace-pre rounded-lg border border-zinc-200 bg-zinc-50 p-3 font-mono text-xs text-zinc-900";

/** The read-only token for Claude Code, Cursor and scripts. The server shows it only once. */
export const ApiTokenSection: React.FC = () => {
  const [confirm, confirmDialog] = useConfirm();
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const [token, setToken] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const last4 = user?.api_token_last4;

  const remember = (value: string | null) => {
    setToken(value);
    if (user) setUser({ ...user, api_token_last4: value ? value.slice(-4) : null });
  };

  const create = async () => {
    if (last4) {
      const ok = await confirm({
        title: "Replace your access token?",
        body: "The old token stops working at once. Tools that use it need the new one.",
        confirmLabel: "Replace token",
        danger: true,
      });
      if (!ok) return;
    }
    setBusy(true);
    try {
      const res = await apiClient.POST("/api/v1/users/me/api-token");
      if (!res.data) throw new Error();
      remember(res.data.token);
    } catch {
      toast.error("Could not create the token. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    const ok = await confirm({
      title: "Remove your access token?",
      body: "Tools that use it can no longer read your repositories.",
      confirmLabel: "Remove token",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      const res = await apiClient.DELETE("/api/v1/users/me/api-token");
      if (res.error) throw new Error();
      remember(null);
    } catch {
      toast.error("Could not remove the token. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const setup = `claude mcp add repogpt -e REPOGPT_URL=${window.location.origin} -e REPOGPT_TOKEN=${token ?? "rgpt_..."} -- python /path/to/repogpt_mcp.py`;

  return (
    <div className="space-y-4">
      {confirmDialog}
      <div>
        <h2 className="text-lg font-semibold text-zinc-900 text-balance">Use RepoGPT in Claude Code or Cursor</h2>
        <p className="text-sm text-zinc-500 text-pretty">
          With an access token, other tools can search and read your repositories. A token can only read: it cannot
          change, delete or import anything.
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-zinc-200 bg-zinc-50 p-4">
        <p className="text-sm font-medium text-zinc-900">
          {last4 ? (
            <>
              Token active, ending in <span className="font-mono">{last4}</span>
            </>
          ) : (
            "No access token yet"
          )}
        </p>
        <div className="flex items-center gap-2">
          {last4 && (
            <button
              type="button"
              onClick={remove}
              disabled={busy}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-700 transition-colors hover:bg-rose-100 disabled:opacity-50"
            >
              <Trash2 className="size-3.5" />
              Remove token
            </button>
          )}
          <button
            type="button"
            onClick={create}
            disabled={busy}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-emerald-800 disabled:opacity-50"
          >
            {busy ? <Loader2 className="size-3.5 animate-spin" /> : <KeyRound className="size-3.5" />}
            {last4 ? "Replace token" : "Create token"}
          </button>
        </div>
      </div>

      {token && (
        <div role="status" className="space-y-2">
          <p className="text-sm font-medium text-zinc-900">Copy the token now. It is not shown again.</p>
          <code className={code}>{token}</code>
        </div>
      )}

      <div className="space-y-2 text-sm text-zinc-700">
        <p>
          1.{" "}
          <a href="/repogpt_mcp.py" download className="font-medium text-emerald-700 hover:underline">
            Download repogpt_mcp.py
          </a>{" "}
          (needs Python 3.9 or newer, nothing else).
        </p>
        <p>2. For Claude Code, run this with the path of the downloaded file:</p>
        <code className={code}>{setup}</code>
      </div>
    </div>
  );
};
