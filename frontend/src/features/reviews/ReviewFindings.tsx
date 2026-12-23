import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Check, CheckCircle2, Filter, X } from "lucide-react";
import { apiClient, authFetch, getAccessToken } from "../../api/client";
import { FindingCard } from "./FindingCard";
import type { ReviewDoc, ReviewFinding } from "./types";

/** The findings of a review, with filters and "accept all shown". */
export const ReviewFindings: React.FC<{ repoId?: string; review: ReviewDoc }> = ({ repoId, review }) => {
  const queryClient = useQueryClient();
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [fileFilter, setFileFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");

  // Update Finding Acceptance / Status / Content
  const updateFindingMutation = useMutation({
    mutationFn: async ({
      findingId,
      updates,
    }: {
      findingId: string;
      updates: Partial<ReviewFinding>;
    }) => {
      const res = await apiClient.PATCH("/api/v1/reviews/{review_id}/findings/{finding_id}", {
        params: { path: { review_id: review.id, finding_id: findingId } },
        body: updates,
      });
      if (res.error) throw new Error("Could not save the change. Try again.");
      return res.data;
    },
    onError: (e: Error) => toast.error(e.message),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["review-detail", review.id] });
      queryClient.invalidateQueries({ queryKey: ["repo-reviews", repoId] });
    },
  });

  // Bulk accept/reject the pending findings currently shown by the filters, in one request.
  const bulkMutation = useMutation({
    mutationFn: async ({ ids, action }: { ids: string[]; action: "accepted" | "rejected" }) => {
      const token = getAccessToken();
      const res = await authFetch(`/api/v1/reviews/${review.id}/findings/bulk`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ finding_ids: ids, status: action }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.error?.message || "Could not update the findings");
      }
      return { count: ids.length, action };
    },
    onSuccess: ({ count, action }) => {
      queryClient.invalidateQueries({ queryKey: ["review-detail", review.id] });
      queryClient.invalidateQueries({ queryKey: ["repo-reviews", repoId] });
      toast.success(`${count} finding${count === 1 ? "" : "s"} ${action}`);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const handleBulkAction = (action: "accepted" | "rejected") => {
    const ids = filteredFindings.filter((f) => f.status === "pending").map((f) => f.id);
    if (ids.length === 0) return;
    bulkMutation.mutate({ ids, action });
  };

  // Filtered Findings
  const filteredFindings = review.findings.filter((f) => {
    if (severityFilter !== "all" && f.severity !== severityFilter) return false;
    if (categoryFilter !== "all" && f.category !== categoryFilter) return false;
    if (statusFilter !== "all" && f.status !== statusFilter) return false;
    if (fileFilter !== "all" && f.path !== fileFilter) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      const match =
        f.title.toLowerCase().includes(q) ||
        f.explanation.toLowerCase().includes(q) ||
        f.path.toLowerCase().includes(q);
      if (!match) return false;
    }
    return true;
  });

  const pendingShown = filteredFindings.filter((f) => f.status === "pending").length;

  // Unique files for dropdown
  const uniqueFiles = Array.from(new Set(review.findings.map((f) => f.path)));

  return (
    <div className="space-y-3">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 p-3.5 rounded-xl bg-white border border-zinc-200 shadow-xs">
        {/* Left Filters */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 text-xs text-zinc-500 mr-1">
            <Filter className="w-3.5 h-3.5" />
            <span>Filters:</span>
          </div>

          <select aria-label="Filter findings by severity"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="px-2.5 py-1 rounded-lg bg-white border border-zinc-200 text-xs text-zinc-700 focus:outline-none focus:border-emerald-500"
          >
            <option value="all">All severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
            <option value="info">Info</option>
          </select>

          <select aria-label="Filter findings by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2.5 py-1 rounded-lg bg-white border border-zinc-200 text-xs text-zinc-700 focus:outline-none focus:border-emerald-500"
          >
            <option value="all">All statuses</option>
            <option value="pending">Pending</option>
            <option value="accepted">Accepted</option>
            <option value="rejected">Rejected</option>
            <option value="edited">Edited</option>
          </select>

          <select aria-label="Filter findings by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="px-2.5 py-1 rounded-lg bg-white border border-zinc-200 text-xs text-zinc-700 focus:outline-none focus:border-emerald-500"
          >
            <option value="all">All categories</option>
            <option value="security">Security</option>
            <option value="bug">Bug</option>
            <option value="performance">Performance</option>
            <option value="concurrency">Concurrency</option>
            <option value="api_contract">API contract</option>
            <option value="error_handling">Error handling</option>
            <option value="maintainability">Maintainability</option>
          </select>

          <select aria-label="Filter findings by file"
            value={fileFilter}
            onChange={(e) => setFileFilter(e.target.value)}
            className="px-2.5 py-1 rounded-lg bg-white border border-zinc-200 text-xs text-zinc-700 focus:outline-none focus:border-emerald-500 max-w-[160px] truncate"
          >
            <option value="all">All files</option>
            {uniqueFiles.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>

          <input aria-label="Search findings"
            type="text"
            placeholder="Search findings..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="px-2.5 py-1 rounded-lg bg-white border border-zinc-200 text-xs text-zinc-700 placeholder-zinc-500 focus:outline-none focus:border-emerald-500 w-36"
          />
        </div>

        {/* Bulk Actions */}
        <div className={`${pendingShown === 0 ? "hidden" : "flex"} items-center gap-2 self-end md:self-auto`}>
          <button
            type="button"
            onClick={() => handleBulkAction("accepted")}
            disabled={pendingShown === 0 || bulkMutation.isPending}
            title="Accept the pending findings shown by the current filters"
            className="flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium bg-emerald-50 border border-emerald-200 text-emerald-700 hover:bg-emerald-100 disabled:opacity-50 transition-colors cursor-pointer"
          >
            <Check className="w-3 h-3" />
            <span>Accept {pendingShown} pending</span>
          </button>
          <button
            type="button"
            onClick={() => handleBulkAction("rejected")}
            disabled={pendingShown === 0 || bulkMutation.isPending}
            title="Reject the pending findings shown by the current filters"
            className="flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium bg-red-50 border border-red-200 text-red-700 hover:bg-red-100 disabled:opacity-50 transition-colors cursor-pointer"
          >
            <X className="w-3 h-3" />
            <span>Reject {pendingShown} pending</span>
          </button>
        </div>
      </div>

      {/* Findings List */}
      {filteredFindings.length === 0 ? (
        <div className="p-12 text-center rounded-xl bg-white border border-zinc-200 shadow-xs space-y-2">
          <CheckCircle2 className="w-8 h-8 text-green-700 mx-auto" />
          {review.findings.length ? (
            <>
              <div className="text-sm font-medium text-zinc-900">No issues match these filters</div>
              <p className="text-xs text-zinc-500">
                Change the filters, or every issue here has already been handled.
              </p>
            </>
          ) : (
            <>
              <div className="text-sm font-medium text-zinc-900">No issues found in this change</div>
              <p className="text-xs text-zinc-500">The review found nothing to flag.</p>
            </>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {filteredFindings.map((f) => (
            <FindingCard
              key={f.id}
              repoId={repoId}
              finding={f}
              onUpdate={(updates) => updateFindingMutation.mutateAsync({ findingId: f.id, updates })}
            />
          ))}
        </div>
      )}
    </div>
  );
};
