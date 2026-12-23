import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { AlertCircle, Loader2 } from "lucide-react";
import { authFetch, readApiError, setAccessToken } from "../../api/client";
import { SlideLink } from "../../components/layout/SlideLink";
import { useAuthStore } from "../../stores/authStore";
import { AuthLayout } from "./AuthLayout";

const Field: React.FC<{ label: string } & React.InputHTMLAttributes<HTMLInputElement>> = ({ label, ...input }) => (
  <label className="block text-xs font-medium text-zinc-700">
    {label}
    <input
      required
      {...input}
      className="mt-1.5 w-full bg-zinc-50 border border-zinc-200 focus:bg-white focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 rounded-lg px-3 py-2 text-sm font-normal text-zinc-900 placeholder-zinc-500 outline-none transition-all"
    />
  </label>
);

interface PasswordFormProps {
  button: string;
  /** Throws an error with a message for the reader. */
  onSubmit: () => Promise<void>;
  children: React.ReactNode;
}

const PasswordForm: React.FC<PasswordFormProps> = ({ button, onSubmit, children }) => {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError(null);
        try {
          await onSubmit();
        } catch (err) {
          setError(
            err instanceof TypeError ? "Can't reach RepoGPT right now. Try again in a moment." : (err as Error).message,
          );
        } finally {
          setBusy(false);
        }
      }}
    >
      {error && (
        <div role="alert" className="p-3 rounded-lg bg-red-50 border border-red-200 flex items-center gap-2 text-sm text-red-700">
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {children}
      <button
        type="submit"
        disabled={busy}
        className="w-full bg-emerald-700 hover:bg-emerald-800 text-white font-medium py-2.5 rounded-lg text-sm transition-all flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
      >
        {busy && <Loader2 className="size-4 animate-spin" />}
        {button}
      </button>
    </form>
  );
};

const BackToSignIn = () => (
  <div className="mt-6 pt-6 border-t border-zinc-200 text-center text-xs text-zinc-600">
    <SlideLink to="/login" back className="text-emerald-700 hover:text-emerald-800 font-semibold">
      Back to sign in
    </SlideLink>
  </div>
);

async function post(url: string, body: object): Promise<Response> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await readApiError(res, "That did not work. Try again in a moment."));
  return res;
}

function assertSame(password: string, again: string) {
  if (password !== again) throw new Error("The two passwords are not the same.");
}

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  return (
    <AuthLayout title="Forgot your password?" subtitle="We send a link that lets you choose a new one">
      {sent ? (
        <p role="status" className="text-sm text-zinc-700 text-pretty">
          If {email} has an account here, a link is on its way. It works once, for one hour. Look in the
          spam folder too.
        </p>
      ) : (
        <PasswordForm
          button="Send link"
          onSubmit={async () => {
            await post("/api/v1/auth/forgot-password", { email });
            setSent(true);
          }}
        >
          <Field
            label="Email address"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="name@example.com"
          />
        </PasswordForm>
      )}
      <BackToSignIn />
    </AuthLayout>
  );
};

export const ResetPasswordPage: React.FC = () => {
  // The token comes after "#", which browsers never send to a server.
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "");
  useEffect(() => window.history.replaceState(null, "", window.location.pathname), []);
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [done, setDone] = useState(false);

  return (
    <AuthLayout title="Choose a new password" subtitle="Every device that was signed in is signed out">
      {done ? (
        <p role="status" className="text-sm text-zinc-700">
          Your password is changed. You can sign in with it now.
        </p>
      ) : !token ? (
        <p role="alert" className="text-sm text-zinc-700">
          This link is not complete. Open it from the email again, or{" "}
          <SlideLink to="/forgot-password" className="text-emerald-700 font-semibold">
            ask for a new one
          </SlideLink>
          .
        </p>
      ) : (
        <PasswordForm
          button="Save password"
          onSubmit={async () => {
            assertSame(password, again);
            await post("/api/v1/auth/reset-password", { token, new_password: password });
            setDone(true);
          }}
        >
          <Field label="New password" type="password" autoComplete="new-password" minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 10 characters" />
          <Field label="New password again" type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} />
        </PasswordForm>
      )}
      <BackToSignIn />
    </AuthLayout>
  );
};

/** Shown instead of the app while an administrator's temporary password is still set. */
export const ChangeTemporaryPasswordPage: React.FC = () => {
  const navigate = useNavigate();
  const { user, setUser, logout } = useAuthStore();
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");

  return (
    <AuthLayout title="Choose your own password" subtitle="An administrator gave you a temporary one">
      <PasswordForm
        button="Save password"
        onSubmit={async () => {
          assertSame(password, again);
          const res = await authFetch("/api/v1/users/me/password", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ current_password: current, new_password: password }),
          });
          if (!res.ok) throw new Error(await readApiError(res, "The password could not be changed."));
          const { access_token } = await res.json();
          if (access_token) setAccessToken(access_token);
          if (user) setUser({ ...user, must_change_password: false });
        }}
      >
        <Field label="Temporary password" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        <Field label="New password" type="password" autoComplete="new-password" minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 10 characters" />
        <Field label="New password again" type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} />
      </PasswordForm>
      <div className="mt-6 pt-6 border-t border-zinc-200 text-center">
        <button
          type="button"
          onClick={() => {
            void authFetch("/api/v1/auth/logout", { method: "POST" });
            logout();
            navigate("/login");
          }}
          className="text-xs font-semibold text-emerald-700 hover:text-emerald-800 cursor-pointer"
        >
          Sign out
        </button>
      </div>
    </AuthLayout>
  );
};
