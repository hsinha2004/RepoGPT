import React, { useState } from "react";
import { useParams, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, ArrowLeft, Download, Info, RefreshCw, Send } from "lucide-react";
import { apiClient, downloadFile } from "../../api/client";
import { PublishDialog } from "./PublishDialog";
import { ReviewFindings } from "./ReviewFindings";
import { ReviewForm } from "./ReviewForm";
import { ReviewList } from "./ReviewList";
import { ReviewOverview } from "./ReviewOverview";
import type { ReviewDoc } from "./types";

export const ReviewsPage: React.FC = () => {
  const { repoId } = useParams<{ repoId: string }>();

  // In the address, so that the link on GitHub and the Back button work.
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedReviewId = searchParams.get("review");
  const setSelectedReviewId = (id: string | null) => setSearchParams(id ? { review: id } : {});
  const [isPublishing, setIsPublishing] = useState(false);

  const {
    data: reviews = [],
    isLoading: listLoading,
    refetch: refetchReviews,
  } = useQuery<ReviewDoc[]>({
    queryKey: ["repo-reviews", repoId],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/reviews", {
        params: { path: { repo_id: repoId! } },
      });
      if (res.error) throw new Error("Failed to load reviews");
      return (res.data as unknown as ReviewDoc[]) || [];
    },
    enabled: !!repoId,
    // Reviews run on a background worker; keep the list fresh until they finish.
    refetchInterval: (query) =>
      (query.state.data ?? []).some((r) => r.status === "pending" || r.status === "running")
        ? 2000
        : false,
  });

  const {
    data: review,
    isLoading: reviewLoading,
    isError: reviewFailedToLoad,
  } = useQuery<ReviewDoc>({
    queryKey: ["review-detail", selectedReviewId],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/reviews/{review_id}", {
        params: { path: { review_id: selectedReviewId! } },
      });
      if (res.error) throw new Error("Failed to load review details");
      return res.data as unknown as ReviewDoc;
    },
    enabled: !!selectedReviewId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "pending" || status === "running" ? 1500 : false;
    },
  });

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-20">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-zinc-200 pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-zinc-950 text-balance">Reviews</h1>
          <p className="text-sm text-zinc-600 mt-1 max-w-2xl text-pretty">
            Get an AI review of a pull request or a patch file, then post the issues you agree with
            to GitHub.
          </p>
        </div>
      </div>

      {/* Main Review View Toggle */}
      {!selectedReviewId ? (
        <div className="space-y-6">
          <ReviewForm repoId={repoId} onStarted={setSelectedReviewId} />
          <ReviewList
            reviews={reviews}
            isLoading={listLoading}
            onRefresh={() => void refetchReviews()}
            onOpen={setSelectedReviewId}
          />
        </div>
      ) : (
        /* Detailed Review Findings View */
        <div className="space-y-6">
          {/* Header Action Bar */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-zinc-200 pb-4">
            <button
              type="button"
              onClick={() => setSelectedReviewId(null)}
              className="inline-flex items-center gap-2 text-xs font-medium text-zinc-600 hover:text-zinc-900 transition-colors cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
              <span>Back to all reviews</span>
            </button>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  downloadFile(
                    `/api/v1/reviews/${selectedReviewId}/export?format=markdown`,
                    `review_${selectedReviewId}.md`
                  ).catch((e: Error) => toast.error(e.message))
                }
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-white border border-zinc-200 text-zinc-700 hover:bg-zinc-50 hover:text-zinc-900 transition-colors shadow-xs cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Export Markdown</span>
              </button>

              <button
                type="button"
                onClick={() =>
                  downloadFile(
                    `/api/v1/reviews/${selectedReviewId}/export?format=json`,
                    `review_${selectedReviewId}.json`
                  ).catch((e: Error) => toast.error(e.message))
                }
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-white border border-zinc-200 text-zinc-700 hover:bg-zinc-50 hover:text-zinc-900 transition-colors shadow-xs cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Export JSON</span>
              </button>

              {review && review.source.type !== "upload" && (
                <button
                  type="button"
                  onClick={() => setIsPublishing(true)}
                  disabled={
                    review.published_to_github ||
                    (review.stats.accepted_count === 0 &&
                      !review.findings.some((f) => f.status === "accepted" || f.status === "edited"))
                  }
                  className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-emerald-700 text-white hover:bg-emerald-800 disabled:opacity-50 transition-colors shadow-xs cursor-pointer"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>
                    {review.published_to_github ? "Published on GitHub" : "Publish to GitHub"}
                  </span>
                </button>
              )}
            </div>
          </div>

          {reviewFailedToLoad ? (
            <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
              This review could not be loaded. It may have been deleted, or you do not have access to it.
            </p>
          ) : reviewLoading || !review ? (
            <div className="p-16 text-center text-xs text-zinc-500 flex items-center justify-center gap-2 bg-white rounded-xl border border-zinc-200">
              <RefreshCw className="w-4 h-4 animate-spin text-emerald-700" />
              <span>Loading review details...</span>
            </div>
          ) : review.status === "pending" || review.status === "running" ? (
            <div
              role="status"
              className="flex items-start gap-3 rounded-xl border border-zinc-200 bg-white p-6"
            >
              <RefreshCw className="mt-0.5 size-4 shrink-0 animate-spin text-emerald-700" />
              <div className="space-y-1">
                <p className="text-sm font-medium text-zinc-900">
                  {review.status === "pending" ? "Waiting for a worker" : "Reviewing the changes"}
                </p>
                <p className="text-xs text-zinc-600">
                  {review.source.type !== "upload"
                    ? "Fetching the pull request, mapping each change to its functions and gathering context. "
                    : "Mapping each change to its functions and gathering context. "}
                  This usually takes under a minute; the page updates on its own.
                </p>
              </div>
            </div>
          ) : review.status === "failed" ? (
            <div
              role="alert"
              className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-6"
            >
              <AlertTriangle className="mt-0.5 size-4 shrink-0 text-red-700" />
              <div className="space-y-1">
                <p className="text-sm font-medium text-red-900">This review failed</p>
                <p className="text-xs text-red-800">
                  {review.error || "Something went wrong while reviewing the changes."} Start a
                  new review to try again.
                </p>
              </div>
            </div>
          ) : (
            <>
              <ReviewOverview repoId={repoId} review={review} />
              <ReviewFindings key={review.id} repoId={repoId} review={review} />

              {/* General Comments (Unanchored issues) */}
              {review.general_comments.length > 0 && (
                <div className="p-5 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-3">
                  <h3 className="text-xs font-semibold text-zinc-700 flex items-center gap-2 text-balance">
                    <Info className="size-4 text-emerald-700" />
                    About the change as a whole ({review.general_comments.length})
                  </h3>
                  <div className="space-y-2">
                    {review.general_comments.map((gc, i) => (
                      <div key={i} className="p-3 rounded-xl bg-zinc-50 border border-zinc-200 space-y-1">
                        <div className="text-xs font-semibold text-zinc-900">{gc.title}</div>
                        <p className="text-xs text-zinc-600">
                          {gc.comment} <span className="font-mono">({gc.path})</span>
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}

          {isPublishing && review && <PublishDialog review={review} onClose={() => setIsPublishing(false)} />}
        </div>
      )}
    </div>
  );
};
