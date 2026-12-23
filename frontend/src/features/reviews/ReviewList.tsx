import React from "react";
import { ChevronRight, Clock, GitPullRequest, RefreshCw } from "lucide-react";
import { reviewTitle, severityBadge, statusBadge } from "./display";
import type { ReviewDoc } from "./types";

interface ReviewListProps {
  reviews: ReviewDoc[];
  isLoading: boolean;
  onRefresh: () => void;
  onOpen: (reviewId: string) => void;
}

/** The earlier reviews of this repository. */
export const ReviewList: React.FC<ReviewListProps> = ({ reviews, isLoading, onRefresh, onOpen }) => {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-zinc-900 flex items-center gap-2">
          <Clock className="w-4 h-4 text-zinc-500" />
          Previous reviews ({reviews.length})
        </h2>
        <button
          type="button"
          onClick={() => onRefresh()}
          className="text-xs text-zinc-500 hover:text-zinc-900 flex items-center gap-1.5 transition-colors cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh</span>
        </button>
      </div>

      {isLoading ? (
        <div className="p-12 text-center text-xs text-zinc-500 flex items-center justify-center gap-2 bg-white rounded-xl border border-zinc-200">
          <RefreshCw className="w-4 h-4 animate-spin text-emerald-700" />
          <span>Loading past reviews…</span>
        </div>
      ) : reviews.length === 0 ? (
        <div className="p-12 text-center rounded-xl bg-white border border-zinc-200 shadow-xs space-y-2">
          <GitPullRequest className="w-8 h-8 text-zinc-500 mx-auto" />
          <div className="text-sm font-medium text-zinc-900">No reviews recorded yet</div>
          <p className="text-xs text-zinc-500 max-w-sm mx-auto">
            Paste a pull request URL or upload a patch above to start one.
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-zinc-200 overflow-hidden rounded-xl border border-zinc-200 bg-white">
          {reviews.map((rev) => (
            <li key={rev.id}>
              <button
                type="button"
                onClick={() => onOpen(rev.id)}
                className="group flex w-full cursor-pointer items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-zinc-50"
              >
                <span className="min-w-0 space-y-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="break-all text-sm font-semibold text-zinc-900">
                      {reviewTitle(rev)}
                    </span>
                    {rev.status === "completed" ? (
                      <span className={`rounded border px-2 py-0.5 text-[11px] font-semibold capitalize ${severityBadge(rev.risk_level)}`}>
                        {rev.risk_level} risk
                      </span>
                    ) : (
                      <span className={`rounded border px-2 py-0.5 text-[11px] font-semibold capitalize ${statusBadge(rev.status)}`}>
                        {rev.status}
                      </span>
                    )}
                    {rev.published_to_github && (
                      <span className="rounded border border-green-200 bg-green-50 px-2 py-0.5 text-[11px] font-semibold text-green-800">
                        Posted to GitHub
                      </span>
                    )}
                    {rev.indexed_commit_mismatch && (
                      <span className="rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[11px] text-amber-700">
                        Code may be out of date
                      </span>
                    )}
                  </span>
                  <span className="flex flex-wrap gap-x-3 text-xs text-zinc-500 tabular-nums">
                    <span className="font-medium text-zinc-700">
                      {rev.stats.findings_count} issue{rev.stats.findings_count === 1 ? "" : "s"}
                      {rev.stats.findings_count > 0 && `, ${rev.stats.accepted_count} accepted`}
                    </span>
                    <span>
                      {rev.stats.files_changed} file{rev.stats.files_changed === 1 ? "" : "s"} (+{rev.stats.lines_added} / -{rev.stats.lines_deleted})
                    </span>
                    <span>{new Date(rev.created_at).toLocaleString()}</span>
                  </span>
                </span>
                <ChevronRight aria-hidden="true" className="size-4 shrink-0 text-zinc-400 group-hover:text-emerald-700" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};
