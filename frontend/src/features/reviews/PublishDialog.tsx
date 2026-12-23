import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Send, X } from "lucide-react";
import { apiClient } from "../../api/client";
import { DialogOverlay } from "../../components/ui/DialogOverlay";
import type { ReviewDoc } from "./types";

interface PublishDialogProps {
  review: ReviewDoc;
  onClose: () => void;
}

/** Posts the accepted findings as a comment on the pull request. */
export const PublishDialog: React.FC<PublishDialogProps> = ({ review, onClose }) => {
  const queryClient = useQueryClient();
  const [token, setToken] = useState("");

  const publishMutation = useMutation({
    mutationFn: async () => {
      const res = await apiClient.POST("/api/v1/reviews/{review_id}/publish", {
        params: { path: { review_id: review.id } },
        body: { comments_only: true, include_general_summary: true, github_token: token || undefined },
      });
      if (res.error) {
        const message = (res.error as { error?: { message?: string } }).error?.message;
        throw new Error(message || "Failed to publish review to GitHub");
      }
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["review-detail", review.id] });
      onClose();
    },
  });

  return (
    <DialogOverlay label="Publish review to GitHub" onClose={onClose} className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4">
      <div className="w-full max-w-md rounded-xl bg-white border border-zinc-200 p-6 space-y-5 shadow-overlay">
        <div className="flex items-center justify-between border-b border-zinc-200 pb-3">
          <div className="flex items-center gap-2 text-zinc-900 font-semibold text-base">
            <Send className="w-4 h-4 text-emerald-700" />
            <span>Publish review to GitHub</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-zinc-500 hover:text-zinc-600 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-3 text-xs text-zinc-700 leading-relaxed">
          <p>
            RepoGPT will post a comment on the pull request with:
          </p>
          <ul className="list-disc pl-5 space-y-1 text-zinc-600">
            <li>the review summary</li>
            <li>
              <strong>
                the {review.findings.filter((f) => f.status === "accepted" || f.status === "edited").length} issue(s) you accepted
              </strong>
              , each on its line, with any suggested fix
            </li>
          </ul>
          <div className="p-3 rounded-xl bg-zinc-50 border border-zinc-200 text-zinc-800">
            RepoGPT only comments. It never approves, blocks, changes or merges the pull request.
          </div>

          <div className="space-y-1.5 pt-1">
            <label htmlFor="reviews-github-pat-with-write-pull-request-optio" className="text-xs font-medium text-zinc-700">
              GitHub token that can comment on pull requests (optional)
            </label>
            <input id="reviews-github-pat-with-write-pull-request-optio"
              type="password"
              placeholder="Leave empty to use your saved token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-white border border-zinc-200 text-xs text-zinc-900 placeholder-zinc-500 focus:outline-none focus:border-emerald-500 shadow-xs"
            />
          </div>
        </div>

        {publishMutation.isError && (
          <div role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
            {(publishMutation.error as Error).message}
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl text-xs font-medium text-zinc-600 hover:text-zinc-900 transition-colors cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => publishMutation.mutate()}
            disabled={publishMutation.isPending}
            className="flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold bg-emerald-700 text-white hover:bg-emerald-800 disabled:opacity-50 transition-colors shadow-xs cursor-pointer"
          >
            {publishMutation.isPending ? (
              <>
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                <span>Posting…</span>
              </>
            ) : (
              <>
                <Send className="w-3.5 h-3.5" />
                <span>Post to GitHub</span>
              </>
            )}
          </button>
        </div>
      </div>
    </DialogOverlay>
  );
};
