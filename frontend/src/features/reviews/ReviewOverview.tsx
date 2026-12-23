import React from "react";
import { Link } from "react-router";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeSanitize from "rehype-sanitize";
import { AlertTriangle, ExternalLink } from "lucide-react";
import { chatMarkdownComponents } from "../chat/markdown";
import { reviewTitle, severityBadge } from "./display";
import type { ReviewDoc } from "./types";

/** Warnings, risk level, summary and changed files of a finished review. */
export const ReviewOverview: React.FC<{ repoId?: string; review: ReviewDoc }> = ({ repoId, review }) => {
  return (
    <>
      {/* Commit Mismatch Warning */}
      {review.indexed_commit_mismatch && (
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-800 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0" />
            <span>
              <strong>Code may be out of date:</strong> this pull request is based on a newer version than the one RepoGPT read, so some line numbers may be off. Sync the repository to fix it.
            </span>
          </div>
          <Link
            to={`/app/repos/${repoId}/settings`}
            className="px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-amber-100 text-amber-800 hover:bg-amber-200 transition-colors whitespace-nowrap"
          >
            Sync repository
          </Link>
        </div>
      )}

      {review.commit_status_error && (
        <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-800 text-pretty">
          <strong>The result is not shown on GitHub:</strong> {review.commit_status_error}
        </p>
      )}

      {/* Review Overview Card */}
      <div className="p-6 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-zinc-200 pb-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2.5">
              <h2 className="text-lg font-bold text-zinc-900">
                {reviewTitle(review)}
              </h2>
              {review.source.pr_url && (
                <a
                  href={review.source.pr_url}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  className="text-xs text-emerald-700 hover:underline flex items-center gap-1"
                >
                  View on GitHub <ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
            <p className="text-xs text-zinc-500">
              Reviewed on {new Date(review.created_at).toLocaleString()}
            </p>
          </div>

          {/* Badges and KPI stats */}
          <div className="flex items-center gap-3">
            <div className="text-right">
              <div className="text-xs text-zinc-500 font-medium">
                Risk level
              </div>
              <span
                className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-bold capitalize border ${severityBadge(
                  review.risk_level
                )}`}
              >
                {review.risk_level}
              </span>
            </div>

            <div className="h-8 w-px bg-zinc-200" />

            <div className="text-right">
              <div className="text-xs text-zinc-500 font-medium">
                Accepted
              </div>
              <div className="text-xs font-semibold text-zinc-900 tabular-nums">
                {review.stats.accepted_count} / {review.stats.findings_count}
              </div>
            </div>
          </div>
        </div>

        {/* AI Summary */}
        {review.summary && (
          <div className="space-y-1.5">
            <h3 className="text-xs font-semibold text-zinc-700 text-balance">
              Summary
            </h3>
            <div className="markdown rounded-lg border border-zinc-200 bg-zinc-50 p-3.5 text-xs leading-relaxed text-zinc-700">
              <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSanitize]} components={chatMarkdownComponents}>
                {review.summary}
              </ReactMarkdown>
            </div>
          </div>
        )}

        {/* File Walkthrough */}
        {review.file_walkthrough.length > 0 && (
          <div className="space-y-1.5">
            <h3 className="text-xs font-semibold text-zinc-700 text-balance">
              Changed files ({review.file_walkthrough.length})
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
              {review.file_walkthrough.map((fw) => (
                <div
                  key={fw.path}
                  className="p-2.5 rounded-lg bg-zinc-50 border border-zinc-200 text-xs flex flex-wrap items-center justify-between"
                >
                  <span className="min-w-0 flex-1 font-mono text-zinc-700 truncate mr-2" title={fw.path}>
                    {fw.path}
                  </span>
                  <div className="flex items-center gap-1.5 text-[11px] shrink-0 font-mono">
                    <span className="text-green-700">+{fw.added_lines}</span>
                    <span className="text-red-700">-{fw.deleted_lines}</span>
                    {fw.findings_count > 0 && (
                      <span className="px-1.5 py-0.2 rounded bg-red-50 text-red-700 font-sans font-semibold border border-red-200">
                        {fw.findings_count}
                      </span>
                    )}
                  </div>
                  {fw.error && (
                    <p className="mt-1 w-full text-[11px] text-amber-800 text-pretty">
                      {fw.error}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </>
  );
};
