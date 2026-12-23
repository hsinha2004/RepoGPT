import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeSanitize from "rehype-sanitize";
import { chatMarkdownComponents } from "../chat/markdown";
import React, { useState } from "react";
import { useParams, useSearchParams, Link } from "react-router";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  GitPullRequest,
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Upload,
  RefreshCw,
  Download,
  Filter,
  Check,
  X,
  Edit2,
  ChevronRight,
  ArrowLeft,
  Send,
  Copy,
  Info,
  Clock,
  Wrench,
} from "lucide-react";
import { apiClient, getAccessToken, authFetch, downloadFile } from "../../api/client";
import { toast } from "sonner";
import { DialogOverlay } from "../../components/ui/DialogOverlay";

export interface FindingEvidence {
  source_id: string;
  path: string;
  start_line: number;
  end_line: number;
}

export interface ReviewFinding {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  side: "LEFT" | "RIGHT";
  category:
    | "bug"
    | "security"
    | "performance"
    | "error_handling"
    | "concurrency"
    | "api_contract"
    | "testing"
    | "maintainability"
    | "documentation";
  severity: "critical" | "high" | "medium" | "low" | "info";
  title: string;
  explanation: string;
  suggestion?: string | null;
  suggested_code?: string | null;
  evidence: FindingEvidence[];
  confidence: number;
  origin: "llm" | "static";
  status: "pending" | "accepted" | "rejected" | "edited";
  user_note?: string | null;
}

export interface ReviewStats {
  files_changed: number;
  lines_added: number;
  lines_deleted: number;
  findings_count: number;
  accepted_count: number;
  rejected_count: number;
}

export interface ReviewSource {
  type: "github" | "upload" | "webhook"; // webhook: a pull request too, started by GitHub
  pr_number?: number;
  pr_url?: string;
  base_sha?: string;
  head_sha?: string;
  patch_filename?: string;
}

export interface ReviewDoc {
  id: string;
  repo_id: string;
  user_id: string;
  source: ReviewSource;
  status: "pending" | "running" | "completed" | "failed";
  risk_level: "low" | "medium" | "high" | "critical";
  stats: ReviewStats;
  summary: string;
  file_walkthrough: Array<{
    path: string;
    added_lines: number;
    deleted_lines: number;
    findings_count: number;
    error?: string | null;
  }>;
  findings: ReviewFinding[];
  general_comments: Array<{
    path: string;
    title: string;
    comment: string;
  }>;
  published_to_github: boolean;
  github_review_id?: string | null;
  github_review_url?: string | null;
  error?: string | null;
  commit_status_error?: string | null;
  indexed_commit_mismatch: boolean;
  created_at: string;
  updated_at: string;
}

const reviewTitle = ({ source }: ReviewDoc) =>
  source.type === "upload" ? source.patch_filename || "Patch file" : `Pull request #${source.pr_number || ""}`;

export const ReviewsPage: React.FC = () => {
  const { repoId } = useParams<{ repoId: string }>();
  const queryClient = useQueryClient();

  // In the address, so that the link on GitHub and the Back button work.
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedReviewId = searchParams.get("review");
  const setSelectedReviewId = (id: string | null) => setSearchParams(id ? { review: id } : {});
  const [triggerTab, setTriggerTab] = useState<"github" | "upload">("github");
  const [prUrl, setPrUrl] = useState("");
  const [patToken, setPatToken] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  // Filters
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [fileFilter, setFileFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");

  // Edit Finding State
  const [editingFindingId, setEditingFindingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editExplanation, setEditExplanation] = useState("");
  const [editSuggestion, setEditSuggestion] = useState("");
  const [editSeverity, setEditSeverity] = useState<ReviewFinding["severity"]>("medium");
  const [editNote, setEditNote] = useState("");

  // Publish Modal State
  const [publishModalOpen, setPublishModalOpen] = useState(false);
  const [publishToken, setPublishToken] = useState("");
  const [copiedCodeId, setCopiedCodeId] = useState<string | null>(null);

  // 1. Fetch Repo Details
  useQuery({
    queryKey: ["repo", repoId],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}", {
        params: { path: { repo_id: repoId! } },
      });
      return res.data;
    },
    enabled: !!repoId,
  });

  // 2. Fetch Reviews List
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

  // 3. Fetch Selected Review Details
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
      setSelectedReviewId(newReview.id);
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
      setSelectedReviewId(newReview.id);
      setSelectedFile(null);
    },
  });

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
        params: { path: { review_id: selectedReviewId!, finding_id: findingId } },
        body: updates,
      });
      if (res.error) throw new Error("Could not save the change. Try again.");
      return res.data;
    },
    onError: (e: Error) => toast.error(e.message),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["review-detail", selectedReviewId] });
      queryClient.invalidateQueries({ queryKey: ["repo-reviews", repoId] });
      setEditingFindingId(null);
    },
  });

  // Publish to GitHub
  const publishMutation = useMutation({
    mutationFn: async () => {
      const res = await apiClient.POST("/api/v1/reviews/{review_id}/publish", {
        params: { path: { review_id: selectedReviewId! } },
        body: { comments_only: true, include_general_summary: true, github_token: publishToken || undefined },
      });
      if (res.error) {
        const message = (res.error as { error?: { message?: string } }).error?.message;
        throw new Error(message || "Failed to publish review to GitHub");
      }
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["review-detail", selectedReviewId] });
      setPublishModalOpen(false);
    },
  });

  const handleStartEdit = (f: ReviewFinding) => {
    setEditingFindingId(f.id);
    setEditTitle(f.title);
    setEditExplanation(f.explanation);
    setEditSuggestion(f.suggestion || "");
    setEditSeverity(f.severity);
    setEditNote(f.user_note || "");
  };

  const handleSaveEdit = (findingId: string) => {
    updateFindingMutation.mutate({
      findingId,
      updates: {
        title: editTitle,
        explanation: editExplanation,
        suggestion: editSuggestion,
        severity: editSeverity,
        user_note: editNote,
        status: "edited",
      },
    });
  };

  // Bulk accept/reject the pending findings currently shown by the filters, in one request.
  const bulkMutation = useMutation({
    mutationFn: async ({ ids, action }: { ids: string[]; action: "accepted" | "rejected" }) => {
      const token = getAccessToken();
      const res = await authFetch(`/api/v1/reviews/${selectedReviewId}/findings/bulk`, {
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
      queryClient.invalidateQueries({ queryKey: ["review-detail", selectedReviewId] });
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

  const handleCopyCode = (id: string, code: string) => {
    navigator.clipboard.writeText(code);
    setCopiedCodeId(id);
    setTimeout(() => setCopiedCodeId(null), 2000);
  };

  // Filtered Findings
  const filteredFindings = (review?.findings || []).filter((f) => {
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
  const uniqueFiles = Array.from(new Set((review?.findings || []).map((f) => f.path)));

  const severityBadge = (severity: string) => {
    switch (severity) {
      case "critical":
        return "bg-red-700 text-white border-red-700";
      case "high":
        return "bg-amber-50 text-amber-700 border-amber-200";
      case "medium":
        return "bg-yellow-50 text-yellow-800 border-yellow-200";
      case "low":
        return "bg-zinc-100 text-zinc-700 border-zinc-200";
      default:
        return "bg-zinc-100 text-zinc-600 border-zinc-200";
    }
  };

  const statusBadge = (status: string) => {
    switch (status) {
      case "accepted":
        return "bg-green-50 text-green-800 border-green-200";
      case "rejected":
        return "bg-zinc-100 text-zinc-500 line-through border-zinc-200";
      case "edited":
        return "bg-green-50 text-green-800 border-green-200";
      case "failed":
        return "bg-red-50 text-red-700 border-red-200";
      case "completed":
        return "bg-zinc-100 text-zinc-600 border-zinc-200";
      default:
        return "bg-amber-50 text-amber-700 border-amber-200";
    }
  };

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
          {/* Top Banner & Trigger Form */}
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

          {/* Past Reviews List */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-zinc-900 flex items-center gap-2">
                <Clock className="w-4 h-4 text-zinc-500" />
                Previous reviews ({reviews.length})
              </h2>
              <button
                type="button"
                onClick={() => refetchReviews()}
                className="text-xs text-zinc-500 hover:text-zinc-900 flex items-center gap-1.5 transition-colors cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Refresh</span>
              </button>
            </div>

            {listLoading ? (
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
                      onClick={() => setSelectedReviewId(rev.id)}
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
                  onClick={() => setPublishModalOpen(true)}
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

              {/* Actionable Findings Toolbar */}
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
                    {review?.findings?.length ? (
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
                    {filteredFindings.map((f) => {
                      const isEditing = editingFindingId === f.id;

                      return (
                        <div
                          key={f.id}
                          className={`p-5 rounded-xl border transition-colors ${
                            f.status === "rejected"
                              ? "bg-zinc-50 border-zinc-200 opacity-60"
                              : f.status === "accepted" || f.status === "edited"
                              ? "bg-white border-emerald-300 shadow-xs ring-1 ring-emerald-500/10"
                              : "bg-white border-zinc-200 shadow-xs"
                          }`}
                        >
                          {/* Finding Header */}
                          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                            <div className="space-y-1.5 flex-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <span
                                  className={`px-2 py-0.5 rounded text-xs font-bold border ${severityBadge(
                                    f.severity
                                  )}`}
                                >
                                  {f.severity}
                                </span>

                                <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-zinc-100 text-zinc-700 border border-zinc-200">
                                  {f.category}
                                </span>

                                <span
                                  className={`px-2 py-0.5 rounded text-[11px] font-semibold border ${statusBadge(
                                    f.status
                                  )}`}
                                >
                                  {f.status}
                                </span>

                                <span className="font-mono text-xs text-emerald-700 font-medium">
                                  {f.path}:{f.start_line}
                                  {f.end_line > f.start_line ? `-${f.end_line}` : ""}
                                </span>

                                <span className="text-[11px] text-zinc-500">
                                  ({Math.round(f.confidence * 100)}% sure)
                                </span>

                                {f.origin === "static" && (
                                  <span
                                    title="Found by an automatic code checker (Ruff or Bandit), not by the AI"
                                    className="px-1.5 py-0.5 rounded text-[11px] bg-zinc-100 text-zinc-700 border border-zinc-200"
                                  >
                                    Code checker
                                  </span>
                                )}
                              </div>

                              {!isEditing ? (
                                <h4 className="text-sm font-semibold text-zinc-900 pt-1">{f.title}</h4>
                              ) : (
                                <input aria-label="Finding title"
                                  type="text"
                                  value={editTitle}
                                  onChange={(e) => setEditTitle(e.target.value)}
                                  className="w-full px-3 py-1.5 rounded-lg bg-white border border-zinc-200 text-sm text-zinc-900 focus:outline-none focus:border-emerald-500"
                                />
                              )}
                            </div>

                            {/* Action Buttons */}
                            <div className="flex items-center gap-1.5 shrink-0">
                              {f.status !== "accepted" && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    updateFindingMutation.mutate({
                                      findingId: f.id,
                                      updates: { status: "accepted" },
                                    })
                                  }
                                  title="Accept finding"
                                  className="p-1.5 rounded-lg text-emerald-700 hover:bg-emerald-50 border border-emerald-200 transition-colors cursor-pointer"
                                >
                                  <Check className="w-4 h-4" />
                                </button>
                              )}

                              {f.status !== "rejected" && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    updateFindingMutation.mutate({
                                      findingId: f.id,
                                      updates: { status: "rejected" },
                                    })
                                  }
                                  title="Reject finding"
                                  className="p-1.5 rounded-lg text-red-700 hover:bg-red-50 border border-red-200 transition-colors cursor-pointer"
                                >
                                  <X className="w-4 h-4" />
                                </button>
                              )}

                              {!isEditing ? (
                                <button
                                  type="button"
                                  onClick={() => handleStartEdit(f)}
                                  title="Edit finding"
                                  className="p-1.5 rounded-lg text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 border border-zinc-200 transition-colors cursor-pointer"
                                >
                                  <Edit2 className="w-4 h-4" />
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  onClick={() => handleSaveEdit(f.id)}
                                  title="Save edits"
                                  className="px-2.5 py-1 rounded-lg text-xs font-semibold bg-emerald-700 text-white hover:bg-emerald-800 transition-colors cursor-pointer"
                                >
                                  Save
                                </button>
                              )}
                            </div>
                          </div>

                          {/* Body Content */}
                          <div className="pt-3 space-y-3 text-xs">
                            {!isEditing ? (
                              <p className="text-zinc-700 leading-relaxed whitespace-pre-line">
                                {f.explanation}
                              </p>
                            ) : (
                              <textarea aria-label="Finding explanation"
                                value={editExplanation}
                                onChange={(e) => setEditExplanation(e.target.value)}
                                rows={3}
                                className="w-full px-3 py-2 rounded-lg bg-white border border-zinc-200 text-xs text-zinc-900 focus:outline-none focus:border-emerald-500"
                              />
                            )}

                            {/* Suggestion & Code replacement */}
                            {f.suggestion && (
                              <div className="p-3 rounded-xl bg-zinc-50 border border-zinc-200 space-y-2">
                                <div className="text-[11px] font-semibold text-emerald-700 flex items-center gap-1.5">
                                  <Wrench className="w-3.5 h-3.5" />
                                  <span>Suggested fix</span>
                                </div>
                                <p className="text-zinc-700">{f.suggestion}</p>

                                {f.suggested_code && (
                                  <div className="relative pt-1">
                                    <pre className="p-3 rounded-lg bg-zinc-100 text-zinc-800 font-mono text-[11px] overflow-x-auto border border-zinc-200">
                                      <code>{f.suggested_code}</code>
                                    </pre>
                                    <button
                                      type="button"
                                      onClick={() => handleCopyCode(f.id, f.suggested_code!)}
                                      className="absolute top-3 right-3 p-1 rounded bg-white hover:bg-zinc-50 border border-zinc-200 text-zinc-600 hover:text-zinc-900 shadow-xs transition-colors cursor-pointer"
                                      title="Copy suggested code"
                                    >
                                      {copiedCodeId === f.id ? (
                                        <Check className="w-3.5 h-3.5 text-green-700" />
                                      ) : (
                                        <Copy className="w-3.5 h-3.5" />
                                      )}
                                    </button>
                                  </div>
                                )}
                              </div>
                            )}

                            {f.evidence.length > 0 && (
                              <p className="text-[11px] text-zinc-600">
                                Based on:{" "}
                                {f.evidence.map((e, i) => (
                                  <React.Fragment key={`${e.path}:${e.start_line}`}>
                                    {i > 0 && ", "}
                                    <Link
                                      to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(e.path)}#L${e.start_line}-L${e.end_line}`}
                                      className="font-mono text-emerald-700 hover:underline break-all"
                                    >
                                      {e.path}:{e.start_line}
                                      {e.end_line > e.start_line && `-${e.end_line}`}
                                    </Link>
                                  </React.Fragment>
                                ))}
                              </p>
                            )}

                            {/* User Note */}
                            {f.user_note && !isEditing && (
                              <div className="text-[11px] text-zinc-500 italic">
                                <strong>Reviewer note:</strong> {f.user_note}
                              </div>
                            )}

                            {isEditing && (
                              <input aria-label="Add reviewer note"
                                type="text"
                                placeholder="Add a note (optional)"
                                value={editNote}
                                onChange={(e) => setEditNote(e.target.value)}
                                className="w-full px-3 py-1.5 rounded-lg bg-white border border-zinc-200 text-xs text-zinc-900 focus:outline-none focus:border-emerald-500"
                              />
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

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

          {/* Publish Confirmation Modal */}
          {publishModalOpen && (
            <DialogOverlay label="Publish review to GitHub" onClose={() => setPublishModalOpen(false)} className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4">
              <div className="w-full max-w-md rounded-xl bg-white border border-zinc-200 p-6 space-y-5 shadow-overlay">
                <div className="flex items-center justify-between border-b border-zinc-200 pb-3">
                  <div className="flex items-center gap-2 text-zinc-900 font-semibold text-base">
                    <Send className="w-4 h-4 text-emerald-700" />
                    <span>Publish review to GitHub</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setPublishModalOpen(false)}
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
                        the {review?.findings.filter((f) => f.status === "accepted" || f.status === "edited").length} issue(s) you accepted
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
                      value={publishToken}
                      onChange={(e) => setPublishToken(e.target.value)}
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
                    onClick={() => setPublishModalOpen(false)}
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
          )}
        </div>
      )}
    </div>
  );
};
