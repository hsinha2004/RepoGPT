import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, GitPullRequest, RefreshCw, Send, ShieldAlert, Upload } from "lucide-react";
import { authFetch, getAccessToken } from "../../api/client";
import type { ReviewDoc } from "./types";

interface ReviewFormProps {
  repoId?: string;
  onStarted: (reviewId: string) => void;
}

/** Starts a review from a pull request link or a patch file. */
export const ReviewForm: React.FC<ReviewFormProps> = ({ repoId, onStarted }) => {
  const queryClient = useQueryClient();
  const [triggerTab, setTriggerTab] = useState<"github" | "upload">("github");
  const [prUrl, setPrUrl] = useState("");
  const [patToken, setPatToken] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  // Trigger Review from GitHub PR
  const prReviewMutation = useMutation({
    mutationFn: async () => {
      const token = getAccessToken();
      const res = await authFetch(`/api/v1/repos/${repoId}/reviews`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ pr_url: prUrl, github_token: patToken || undefined }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Request failed" }));
        throw new Error(err.error?.message || err.detail || "Failed to trigger PR review");
      }
      return (await res.json()) as ReviewDoc;
    },
    onSuccess: (newReview) => {
      queryClient.invalidateQueries({ queryKey: ["repo-reviews", repoId] });
      onStarted(newReview.id);
      setPrUrl("");
    },
  });

  // Trigger Review from Diff Upload
  const uploadReviewMutation = useMutation({
    mutationFn: async () => {
      if (!selectedFile) throw new Error("Choose a .diff or .patch file first");
      const formData = new FormData();
      formData.append("file", selectedFile);

      const token = getAccessToken();
      const res = await authFetch(`/api/v1/repos/${repoId}/reviews`, {
        method: "POST",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Upload failed" }));
        throw new Error(err.error?.message || err.detail || "Failed to trigger diff review");
      }
      return (await res.json()) as ReviewDoc;
    },
    onSuccess: (newReview) => {
      queryClient.invalidateQueries({ queryKey: ["repo-reviews", repoId] });
      onStarted(newReview.id);
      setSelectedFile(null);
    },
  });

  return (
    <div className="p-6 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-zinc-200 pb-4">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 flex items-center gap-2 text-balance">
            <GitPullRequest className="size-4 text-emerald-700" />
            Review a pull request
          </h2>
          <p className="text-xs text-zinc-500 text-pretty">
            RepoGPT reads the changes together with the code that uses them and lists possible bugs for you to accept or reject.
          </p>
        </div>

        {/* Tabs */}
        <div className="flex items-center p-1 rounded-xl bg-zinc-100 border border-zinc-200 self-start sm:self-auto">
          <button
            type="button"
            onClick={() => setTriggerTab("github")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
              triggerTab === "github"
                ? "bg-emerald-700 text-white shadow-xs"
                : "text-zinc-600 hover:text-zinc-900"
            }`}
          >
            GitHub PR URL
          </button>
          <button
            type="button"
            onClick={() => setTriggerTab("upload")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
              triggerTab === "upload"
                ? "bg-emerald-700 text-white shadow-xs"
                : "text-zinc-600 hover:text-zinc-900"
            }`}
          >
            Upload diff or patch
          </button>
        </div>
      </div>

      {triggerTab === "github" ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (prUrl) prReviewMutation.mutate();
          }}
          className="space-y-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="md:col-span-2 space-y-1.5">
              <label htmlFor="reviews-github-pull-request-url" className="text-xs font-medium text-zinc-700">
                GitHub pull request URL
              </label>
              <input id="reviews-github-pull-request-url"
                type="url"
                placeholder="https://github.com/owner/repository/pull/123"
                value={prUrl}
                onChange={(e) => setPrUrl(e.target.value)}
                required
                className="w-full px-3.5 py-2 rounded-xl bg-white border border-zinc-200 text-sm text-zinc-900 placeholder-zinc-500 focus:outline-none focus:border-emerald-500 shadow-xs"
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="reviews-github-pat-optional" className="text-xs font-medium text-zinc-700">
                GitHub token (optional)
              </label>
              <input id="reviews-github-pat-optional"
                type="password"
                placeholder="Leave empty to use your saved token"
                value={patToken}
                onChange={(e) => setPatToken(e.target.value)}
                className="w-full px-3.5 py-2 rounded-xl bg-white border border-zinc-200 text-sm text-zinc-900 placeholder-zinc-500 focus:outline-none focus:border-emerald-500 shadow-xs"
              />
            </div>
          </div>

          {prReviewMutation.isError && (
            <div role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{(prReviewMutation.error as Error).message}</span>
            </div>
          )}

          <div className="flex items-center justify-between pt-2">
            <div className="text-[11px] text-zinc-500 flex items-center gap-1.5">
              <ShieldAlert className="w-3.5 h-3.5 text-emerald-700" />
              Very large changes are cut short, and issues RepoGPT can't back up with code are left out.
            </div>
            <button
              type="submit"
              disabled={!prUrl || prReviewMutation.isPending}
              className="flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-medium bg-emerald-700 text-white hover:bg-emerald-800 disabled:opacity-50 transition-colors shadow-xs cursor-pointer"
            >
              {prReviewMutation.isPending ? (
                <>
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Starting review…</span>
                </>
              ) : (
                <>
                  <Send className="w-3.5 h-3.5" />
                  <span>Start review</span>
                </>
              )}
            </button>
          </div>
        </form>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (selectedFile) uploadReviewMutation.mutate();
          }}
          className="space-y-4"
        >
          <div className="border-2 border-dashed border-zinc-200 hover:border-emerald-500/50 rounded-xl p-6 text-center transition-colors bg-zinc-50/50">
            <input
              type="file"
              id="patch-upload"
              accept=".diff,.patch,text/plain"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              className="hidden"
            />
            <label htmlFor="patch-upload" className="cursor-pointer space-y-2 block">
              <div className="w-10 h-10 rounded-xl bg-zinc-50 text-zinc-800 flex items-center justify-center mx-auto border border-zinc-200">
                <Upload className="w-5 h-5" />
              </div>
              <div className="text-sm font-medium text-zinc-900">
                {selectedFile ? selectedFile.name : "Choose a .diff or .patch file"}
              </div>
              <p className="text-xs text-zinc-500">
                {selectedFile
                  ? `${(selectedFile.size / 1024).toFixed(1)} KB selected`
                  : "A unified diff, up to 2 MB"}
              </p>
            </label>
          </div>

          {uploadReviewMutation.isError && (
            <div role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{(uploadReviewMutation.error as Error).message}</span>
            </div>
          )}

          <div className="flex items-center justify-end pt-1">
            <button
              type="submit"
              disabled={!selectedFile || uploadReviewMutation.isPending}
              className="flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-medium bg-emerald-700 text-white hover:bg-emerald-800 disabled:opacity-50 transition-colors shadow-xs cursor-pointer"
            >
              {uploadReviewMutation.isPending ? (
                <>
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Starting review…</span>
                </>
              ) : (
                <>
                  <Upload className="w-3.5 h-3.5" />
                  <span>Upload and review</span>
                </>
              )}
            </button>
          </div>
        </form>
      )}
    </div>
  );
};
