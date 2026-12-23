import React, { useState } from "react";
import { DialogOverlay } from "../../components/ui/DialogOverlay";
import { PathPicker } from "../../components/ui/PathPicker";
import type { MessageUI } from "./types";

interface FeedbackDialogProps {
  repoId?: string;
  feedback: MessageUI["feedback"];
  onSubmit: (comment: string, files: string[]) => void;
  onClose: () => void;
}

/** Asks what was wrong with an answer. */
export const FeedbackDialog: React.FC<FeedbackDialogProps> = ({ repoId, feedback, onSubmit, onClose }) => {
  const [comment, setComment] = useState(feedback?.comment ?? "");
  const [files, setFiles] = useState<string[]>(feedback?.expected_files ?? []);

  return (
    <DialogOverlay label="Answer feedback" onClose={onClose} className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4">
      <div className="w-full max-w-sm rounded-xl border border-zinc-200 bg-white p-4 text-xs space-y-3 shadow-overlay">
        <h4 className="font-semibold text-zinc-900">What was wrong?</h4>
        <p className="text-zinc-600">
          If you know where the right answer is, pick the files. Your question then becomes part of
          this repository's search test, so it is noticed when the search finds them.
        </p>
        {repoId && (
          <PathPicker
            repoId={repoId}
            value={files}
            onChange={setFiles}
            max={5}
            label="Files with the right answer (optional)"
          />
        )}

        <textarea aria-label="Feedback comment"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          placeholder="Comment (optional)"
          rows={3}
          className="w-full rounded-md border border-zinc-200 bg-zinc-50 p-2 text-xs text-zinc-900 placeholder-zinc-500 focus:border-emerald-500 focus:bg-white focus:outline-none"
        />

        <div className="flex justify-end gap-2">
          <button
            onClick={onClose}
            className="rounded px-3 py-1.5 text-xs text-zinc-600 hover:bg-zinc-100 cursor-pointer"
          >
            Cancel
          </button>
          <button
            onClick={() => onSubmit(comment, files)}
            className="rounded bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-800 cursor-pointer shadow-xs"
          >
            Submit feedback
          </button>
        </div>
      </div>
    </DialogOverlay>
  );
};
