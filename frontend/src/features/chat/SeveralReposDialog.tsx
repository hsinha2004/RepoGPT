import React, { useState } from "react";
import { DialogOverlay } from "../../components/ui/DialogOverlay";
import { useRepos } from "../../api/repos";

const MAX_EXTRA = 4;

interface SeveralReposDialogProps {
  repoId: string;
  onClose: () => void;
  onStart: (extraRepoIds: string[]) => void;
}

/** Starts a chat whose questions also search other repositories. */
export const SeveralReposDialog: React.FC<SeveralReposDialogProps> = ({ repoId, onClose, onStart }) => {
  const [chosen, setChosen] = useState<string[]>([]);
  const { data: repos, isLoading } = useRepos();
  const others = (repos ?? []).filter((r) => r.id !== repoId && r.commit_sha);

  return (
    <DialogOverlay
      label="Ask about several repositories"
      onClose={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4"
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onStart(chosen);
        }}
        className="w-full max-w-md space-y-3 rounded-xl border border-zinc-200 bg-white p-5 text-sm shadow-overlay"
      >
        <h2 className="text-base font-semibold text-zinc-950">Ask about several repositories</h2>
        <p className="text-zinc-600 text-pretty">
          Every question in this new chat also searches the repositories you choose here, up to {MAX_EXTRA}.
        </p>
        {isLoading ? (
          <p className="text-zinc-500">Loading repositories…</p>
        ) : others.length === 0 ? (
          <p className="text-zinc-600">There is no other imported repository yet.</p>
        ) : (
          <ul className="max-h-60 overflow-y-auto rounded-md border border-zinc-200">
            {others.map((r) => (
              <li key={r.id} className="border-b border-zinc-100 last:border-0">
                <label className="flex cursor-pointer items-center gap-2 px-3 py-2 hover:bg-zinc-50">
                  <input
                    type="checkbox"
                    checked={chosen.includes(r.id)}
                    disabled={!chosen.includes(r.id) && chosen.length >= MAX_EXTRA}
                    onChange={(e) =>
                      setChosen(e.target.checked ? [...chosen, r.id] : chosen.filter((id) => id !== r.id))
                    }
                    className="accent-emerald-700"
                  />
                  <span className="truncate text-zinc-900">{r.display_name}</span>
                </label>
              </li>
            ))}
          </ul>
        )}
        <div className="flex justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="cursor-pointer rounded-lg border border-zinc-200 bg-white px-3.5 py-1.5 font-medium text-zinc-700 hover:bg-zinc-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={chosen.length === 0}
            className="cursor-pointer rounded-lg bg-emerald-700 px-3.5 py-1.5 font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            Start chat
          </button>
        </div>
      </form>
    </DialogOverlay>
  );
};
