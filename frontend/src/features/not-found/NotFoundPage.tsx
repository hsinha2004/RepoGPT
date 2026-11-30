import React from "react";
import { Link, useLocation } from "react-router";

/** Shown for any URL that matches no route, inside or outside the app shell. */
export const NotFoundPage: React.FC<{ inApp?: boolean }> = ({ inApp = false }) => {
  const location = useLocation();
  return (
    <main className={`flex items-center justify-center px-4 ${inApp ? "py-24" : "min-h-dvh bg-zinc-50"}`}>
      <div className="max-w-md">
        <p className="font-mono text-sm text-zinc-500">404</p>
        <h1 className="mt-2 text-2xl font-bold tracking-tight text-zinc-950">This page does not exist</h1>
        <p className="mt-2 text-sm text-zinc-600 text-pretty">
          Nothing lives at <span className="break-all font-mono text-zinc-800">{location.pathname}</span>. The link may
          be out of date, or the repository may have been deleted.
        </p>
        <div className="mt-6 flex gap-3">
          <Link
            to={inApp ? "/app" : "/"}
            className="rounded-lg bg-emerald-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-emerald-800"
          >
            {inApp ? "Back to repositories" : "Go to the home page"}
          </Link>
        </div>
      </div>
    </main>
  );
};
