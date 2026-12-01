import React, { useCallback, useRef, useState } from "react";
import { DialogOverlay } from "./DialogOverlay";

interface Ask {
  title: string;
  body?: string;
  confirmLabel: string;
  /** Red button for actions that delete or sign out. */
  danger?: boolean;
}

/**
 * A styled replacement for window.confirm: `if (await confirm({...})) doIt()`.
 * Render the returned `dialog` once in the component.
 */
export function useConfirm(): [(ask: Ask) => Promise<boolean>, React.ReactNode] {
  const [ask, setAsk] = useState<Ask | null>(null);
  const resolveRef = useRef<(ok: boolean) => void>(() => undefined);

  const confirm = useCallback(
    (next: Ask) =>
      new Promise<boolean>((resolve) => {
        resolveRef.current = resolve;
        setAsk(next);
      }),
    [],
  );
  const close = (ok: boolean) => {
    setAsk(null);
    resolveRef.current(ok);
  };

  const dialog = ask && (
    <DialogOverlay
      label={ask.title}
      onClose={() => close(false)}
      className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4"
    >
      <div className="w-full max-w-sm rounded-xl border border-zinc-200 bg-white p-5 shadow-overlay">
        <h2 className="text-base font-semibold text-zinc-950">{ask.title}</h2>
        {ask.body && <p className="mt-1.5 text-sm text-zinc-600 text-pretty">{ask.body}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            onClick={() => close(false)}
            className="cursor-pointer rounded-lg border border-zinc-200 bg-white px-3.5 py-1.5 text-sm font-medium text-zinc-700 hover:bg-zinc-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => close(true)}
            className={`cursor-pointer rounded-lg px-3.5 py-1.5 text-sm font-medium text-white ${
              ask.danger ? "bg-red-700 hover:bg-red-800" : "bg-emerald-700 hover:bg-emerald-800"
            }`}
          >
            {ask.confirmLabel}
          </button>
        </div>
      </div>
    </DialogOverlay>
  );

  return [confirm, dialog];
}
