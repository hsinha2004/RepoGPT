import React, { useCallback, useEffect, useState } from "react";
import { Navigate, useLocation } from "react-router";
import { AlertTriangle, Loader2, RotateCw } from "lucide-react";
import { authFetch, getAccessToken, performRefreshToken } from "../api/client";
import { ChangeTemporaryPasswordPage } from "../features/auth/PasswordPages";
import { useAuthStore } from "../stores/authStore";

type SessionState = "checking" | "ready" | "signed-out" | "unreachable" | "busy";

/**
 * Restores the session (from the HttpOnly refresh cookie) before rendering the app shell.
 * Signed-out visitors go to /login; if the server cannot be reached the visitor is told so,
 * instead of being shown the app with a placeholder identity.
 */
export const RequireAuth: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();
  const { user, setUser, logout } = useAuthStore();
  const [state, setState] = useState<SessionState>(user ? "ready" : "checking");

  const restore = useCallback(async () => {
    setState("checking");
    try {
      const token = getAccessToken() || (await performRefreshToken());
      if (!token) {
        // No session. Tell "signed out" apart from "server down" so we don't bounce to login.
        const health = await fetch("/api/v1/health/live").catch(() => null);
        setState(health?.ok ? "signed-out" : "unreachable");
        return;
      }
      const res = await authFetch("/api/v1/auth/me");
      if (res.ok) {
        setUser(await res.json());
        setState("ready");
      } else if (res.status === 401) {
        logout();
        setState("signed-out");
      } else {
        setState(res.status === 429 ? "busy" : "unreachable");
      }
    } catch {
      setState("unreachable");
    }
  }, [setUser, logout]);

  useEffect(() => {
    if (user) {
      setState("ready");
    } else {
      void restore();
    }
  }, [user, restore]);

  if (state === "ready" && user?.must_change_password) return <ChangeTemporaryPasswordPage />;
  if (state === "ready" && user) return <>{children}</>;

  if (state === "signed-out") {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }

  if (state === "unreachable" || state === "busy") {
    return (
      <main className="min-h-dvh bg-zinc-50 flex items-center justify-center px-4">
        <div role="alert" className="max-w-sm w-full bg-white border border-zinc-200 rounded-xl p-6 text-center">
          <AlertTriangle aria-hidden="true" className="w-6 h-6 text-amber-700 mx-auto mb-3" />
          <h1 className="text-base font-semibold text-zinc-900">
            {state === "busy" ? "Too many requests" : "Can't reach the RepoGPT server"}
          </h1>
          <p className="text-sm text-zinc-600 mt-1.5">
            {state === "busy"
              ? "Wait a minute, then try again."
              : "Your session couldn't be checked. Make sure the backend is running, then try again."}
          </p>
          <button
            type="button"
            onClick={() => void restore()}
            className="mt-4 inline-flex items-center gap-2 bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-medium px-4 py-2 rounded-lg cursor-pointer"
          >
            <RotateCw aria-hidden="true" className="w-4 h-4" />
            Retry
          </button>
        </div>
      </main>
    );
  }

  return (
    <div role="status" className="min-h-dvh bg-zinc-50 flex items-center justify-center gap-2 text-sm text-zinc-600">
      <Loader2 aria-hidden="true" className="w-4 h-4 animate-spin" />
      Restoring your session…
    </div>
  );
};
