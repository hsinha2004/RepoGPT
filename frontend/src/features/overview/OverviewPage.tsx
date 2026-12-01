import React, { useState } from "react";
import { useParams, Link, useNavigate } from "react-router";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../../api/client";
import ReactMarkdown from "react-markdown";
import { linkCitations } from "../chat/citations";
import { leadSentence } from "./lead";
import remarkGfm from "remark-gfm";
import rehypeSanitize from "rehype-sanitize";
import { toast } from "sonner";
import {
  RefreshCw,
  Code2,
  ShieldCheck,
  ExternalLink,
  Calendar,
  X,
  FileText,
  ArrowRight,
  MessageSquare,
} from "lucide-react";
import { DialogOverlay } from "../../components/ui/DialogOverlay";

interface OverviewSourceItem {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  symbol?: string | null;
  snippet?: string;
}

interface TechStackItem {
  name: string;
  category: string;
  evidence?: string;
}

interface EntryPointItem {
  path: string;
  kind: string;
  description: string;
  line: number;
}

interface ReadingOrderItem {
  step: number;
  path: string;
  category: string;
  reason: string;
}

interface OverviewData {
  repo_id: string;
  commit_sha?: string;
  markdown: string;
  suggested_questions: string[];
  tech_stack: TechStackItem[];
  entry_points: EntryPointItem[];
  reading_order: ReadingOrderItem[];
  sources: OverviewSourceItem[];
  updated_at?: string;
}

interface RepoDetails {
  id: string;
  display_name?: string;
  commit_sha?: string;
  source?: {
    type?: string;
    url?: string;
    ref?: string;
  };
  stats?: {
    loc?: number;
    files_indexed?: number;
    symbols?: number;
    chunks?: number;
    redactions?: number;
    languages?: Record<string, number>;
  };
}

interface RepoStats {
  total_files: number;
  total_loc: number;
  total_symbols: number;
  total_chunks: number;
  total_redactions: number;
  languages: Record<string, number>;
  file_counts_by_kind: Record<string, number>;
}

const LANGUAGE_COLORS: Record<string, string> = {
  python: "#3572A5",
  typescript: "#3178C6",
  javascript: "#F7DF1E",
  go: "#00ADD8",
  java: "#B07219",
  rust: "#DEA584",
  cpp: "#F34B7D",
  c: "#555555",
  csharp: "#178600",
  ruby: "#701516",
  php: "#4F5D95",
  markdown: "#083fa1",
  json: "#292929",
  yaml: "#cb171e",
  html: "#e34c26",
  dockerfile: "#384d54",
  generic: "#71717a",
  text: "#52525b",
};

export const OverviewPage: React.FC = () => {
  const { repoId } = useParams<{ repoId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [activeSource, setActiveSource] = useState<OverviewSourceItem | null>(null);

  // 1. Fetch Repository Details
  const { data: repo, isLoading: repoLoading } = useQuery<RepoDetails>({
    queryKey: ["repo", repoId],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}", {
        params: { path: { repo_id: repoId! } },
      });
      if (res.error) throw new Error("Failed to load repository");
      return res.data as unknown as RepoDetails;
    },
    enabled: !!repoId,
    retry: 1,
  });

  // 2. Fetch Overview Data
  const {
    data: overview,
    isLoading: overviewLoading,
    isRefetching: overviewRefetching,
  } = useQuery<OverviewData>({
    queryKey: ["repo-overview", repoId],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/overview", {
        params: { path: { repo_id: repoId! } },
      });
      if (res.error) throw new Error("Failed to load overview");
      return res.data as unknown as OverviewData;
    },
    enabled: !!repoId,
  });

  // 3. Fetch Stats Data
  const { data: stats } = useQuery<RepoStats>({
    queryKey: ["repo-stats", repoId],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/stats", {
        params: { path: { repo_id: repoId! } },
      });
      if (res.error) throw new Error("Failed to load repo stats");
      return res.data as unknown as RepoStats;
    },
    enabled: !!repoId,
  });

  // 4. Regenerate Mutation
  const regenerateMutation = useMutation({
    mutationFn: async () => {
      const res = await apiClient.POST("/api/v1/repos/{repo_id}/overview/regenerate", {
        params: { path: { repo_id: repoId! } },
      });
      if (res.error) throw new Error("Regeneration failed");
      return res.data;
    },
    onSuccess: () => {
      toast.success("Overview regenerated successfully");
      queryClient.invalidateQueries({ queryKey: ["repo-overview", repoId] });
    },
    onError: (err) => {
      toast.error(`Regeneration error: ${err.message}`);
    },
  });

  if (repoLoading || overviewLoading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[450px] text-center">
        <RefreshCw className="size-7 text-emerald-700 animate-spin mb-3" />
        <h3 className="text-base font-medium text-zinc-900 text-balance">Writing a summary of this repository…</h3>
        <p className="text-xs text-zinc-500 max-w-sm mt-1 text-pretty">
          Finding the main parts of the code, how they connect, and where to start reading.
        </p>
      </div>
    );
  }

  // Calculate languages breakdown percentages
  const languagesMap: Record<string, number> = stats?.languages || repo?.stats?.languages || {};
  const totalLangLoc = Object.values(languagesMap).reduce((a: number, b: number) => a + b, 0) || 1;
  const sortedLangs = Object.entries(languagesMap)
    .sort(([, a], [, b]) => (b as number) - (a as number))
    .map(([name, loc]) => ({
      name,
      loc: loc as number,
      pct: (((loc as number) / totalLangLoc) * 100).toFixed(1),
      color: LANGUAGE_COLORS[name.toLowerCase()] || "#10b981",
    }));

  // Group tech stack by category
  const techStack = overview?.tech_stack || [];
  const techByCategory: Record<string, TechStackItem[]> = {};
  for (const item of techStack) {
    const cat = item.category.toLowerCase();
    if (!techByCategory[cat]) techByCategory[cat] = [];
    techByCategory[cat].push(item);
  }

  // Sources map for citation lookup
  const sourcesMap = new Map<string, OverviewSourceItem>();
  if (overview?.sources) {
    for (const src of overview.sources) {
      sourcesMap.set(src.id, src);
    }
  }

  // The same source can be cited twice in one paragraph, so the key includes the position.
  const renderCitationPill = (citationId: string) => {
    const src = sourcesMap.get(citationId);
    return (
      <button
        type="button"
        onClick={() => src && setActiveSource(src)}
        aria-label={`View citation source ${citationId}`}
        className="inline-flex items-center px-1.5 py-0.5 mx-1 my-0.5 rounded text-[11px] font-mono font-medium bg-emerald-50 text-emerald-700 border border-emerald-200 hover:border-emerald-300 hover:bg-emerald-100 transition-colors cursor-pointer"
        title={src ? `${src.path}:${src.start_line}-${src.end_line}` : citationId}
      >
        {citationId}
      </button>
    );
  };

  const totalFiles = stats?.total_files ?? repo?.stats?.files_indexed ?? 0;
  const totalLoc = stats?.total_loc ?? repo?.stats?.loc ?? 0;
  const totalSymbols = stats?.total_symbols ?? repo?.stats?.symbols ?? 0;
  const totalChunks = stats?.total_chunks ?? repo?.stats?.chunks ?? 0;
  const totalRedactions = stats?.total_redactions ?? repo?.stats?.redactions ?? 0;

  return (
    <div className="space-y-6 max-w-6xl mx-auto pb-16">
      {/* Surface Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-zinc-200">
        <div className="flex items-center gap-3">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-2xl font-bold tracking-tight text-zinc-950 text-balance">
                {repo?.display_name || "Repository Overview"}
              </h1>
              {overview?.commit_sha && !overview.commit_sha.startsWith("upload") && (
                <span className="px-2 py-0.5 rounded font-mono text-[11px] tabular-nums bg-zinc-100 text-zinc-600 border border-zinc-200">
                  @{overview.commit_sha.slice(0, 7)}
                </span>
              )}
            </div>
            <p className="text-sm text-zinc-600 mt-1 text-pretty">
              {leadSentence(overview?.markdown) ??
                "What this code does, what it is built with, where it starts, and which files to read first."}
            </p>
          </div>
        </div>

        {/* Header Action Button */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => regenerateMutation.mutate()}
            disabled={regenerateMutation.isPending || overviewRefetching}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium bg-white border border-zinc-200 text-zinc-700 hover:text-zinc-950 hover:bg-zinc-50 hover:border-zinc-300 disabled:opacity-50 transition-colors cursor-pointer shadow-xs"
          >
            <RefreshCw
              className={`size-3.5 ${
                regenerateMutation.isPending || overviewRefetching ? "animate-spin text-emerald-700" : ""
              }`}
            />
            <span>Regenerate summary</span>
          </button>
        </div>
      </div>

      {/* Architecture Metrics Rail */}
      <div className="rounded-xl bg-white border border-zinc-200 shadow-xs p-4 divide-y divide-zinc-200 sm:divide-y-0 sm:divide-x sm:divide-zinc-200 grid grid-cols-2 sm:grid-cols-5 gap-3 sm:gap-0">
        <div className="px-3 sm:px-4 py-1.5">
          <span className="text-[11px] text-zinc-500 block font-medium">Files</span>
          <span className="text-base font-semibold text-zinc-900 tabular-nums block mt-0.5">
            {totalFiles}
          </span>
          <span className="text-[11px] text-zinc-500 block tabular-nums">
            {stats?.file_counts_by_kind?.code ?? totalFiles} code, {stats?.file_counts_by_kind?.doc ?? 0} docs
          </span>
        </div>

        <div className="px-3 sm:px-4 py-1.5">
          <span className="text-[11px] text-zinc-500 block font-medium">Lines of code</span>
          <span className="text-base font-semibold text-zinc-900 tabular-nums block mt-0.5">
            {totalLoc.toLocaleString()}
          </span>
          <span className="text-[11px] text-zinc-500 block">in all files</span>
        </div>

        <div className="px-3 sm:px-4 py-1.5">
          <span className="text-[11px] text-zinc-500 block font-medium">Functions and classes</span>
          <span className="text-base font-semibold text-zinc-900 tabular-nums block mt-0.5">
            {totalSymbols}
          </span>
          <span className="text-[11px] text-zinc-500 block">found in the code</span>
        </div>

        <div className="px-3 sm:px-4 py-1.5">
          <span className="text-[11px] text-zinc-500 block font-medium">Searchable pieces</span>
          <span className="text-base font-semibold text-zinc-900 tabular-nums block mt-0.5">
            {totalChunks}
          </span>
          <span className="text-[11px] text-zinc-500 block">small parts of code used to answer questions</span>
        </div>

        <div className="px-3 sm:px-4 py-1.5">
          <span className="text-[11px] text-zinc-500 block font-medium">Secrets hidden</span>
          <span className="text-base font-semibold text-zinc-900 tabular-nums block mt-0.5 flex items-center gap-1.5">
            <ShieldCheck className="size-3.5 shrink-0" />
            <span>{totalRedactions === 0 ? "None found" : totalRedactions}</span>
          </span>
          <span className="text-[11px] text-zinc-500 block">passwords and keys are never shown</span>
        </div>
      </div>

      {/* Language Proportion Bar */}
      {sortedLangs.length > 0 && (
        <div className="p-3.5 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-2.5">
          <div className="flex items-center justify-between text-xs text-zinc-600">
            <span className="flex items-center gap-1.5 font-medium text-zinc-900">
              <Code2 className="size-3.5 text-emerald-700" />
              <span>Languages</span>
            </span>
            <span className="text-[11px] text-zinc-500 tabular-nums">
              {totalLoc.toLocaleString()} lines
            </span>
          </div>

          <div className="h-2 w-full bg-zinc-100 border border-zinc-200 rounded-full overflow-hidden flex">
            {sortedLangs.map((lang) => (
              <div
                key={lang.name}
                style={{ width: `${lang.pct}%`, backgroundColor: lang.color }}
                className="h-full"
                title={`${lang.name}: ${lang.pct}% (${lang.loc.toLocaleString()} lines)`}
              />
            ))}
          </div>

          <div className="flex flex-wrap gap-3 pt-0.5">
            {sortedLangs.map((lang) => (
              <div key={lang.name} className="flex items-center gap-1.5 text-xs">
                <span
                  className="size-2 rounded-full shrink-0"
                  style={{ backgroundColor: lang.color }}
                />
                <span className="text-zinc-800 font-medium">{lang.name}</span>
                <span className="text-zinc-500 text-[11px] tabular-nums">{lang.pct}%</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Suggested Inquiries Prompt Ribbon */}
      {overview?.suggested_questions && overview.suggested_questions.length > 0 && (
        <div className="p-3.5 rounded-xl bg-emerald-50/50 border border-emerald-100 shadow-xs space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-900">
            <MessageSquare className="size-3.5 text-emerald-700" />
            <span>Ask about this repository</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {overview.suggested_questions.map((question, i) => (
              <button
                key={i}
                type="button"
                onClick={() =>
                  navigate(
                    `/app/repos/${repoId}/chat?prompt=${encodeURIComponent(question)}`
                  )
                }
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-zinc-200 text-xs text-zinc-700 hover:text-emerald-700 hover:border-emerald-300 hover:bg-emerald-50/40 transition-colors cursor-pointer text-left group shadow-xs"
              >
                <span>{question}</span>
                <ArrowRight className="size-3 text-zinc-500 group-hover:text-emerald-700 shrink-0 transition-transform group-hover:translate-x-0.5" />
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Main Architectural Content Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column (2 Cols): Markdown Architecture & Reading Roadmap */}
        <div className="lg:col-span-2 space-y-6">
          {/* Architecture Tour */}
          <div className="p-6 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-4">
            <div className="flex items-center justify-between border-b border-zinc-200 pb-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-zinc-900 text-balance">
                <span>Tour of the code</span>
              </div>
              {overview?.updated_at && (
                <div className="flex items-center gap-1.5 text-[11px] text-zinc-500 font-mono tabular-nums">
                  <Calendar className="size-3" />
                  <span>{new Date(overview.updated_at).toLocaleDateString()}</span>
                </div>
              )}
            </div>

            {/* Markdown Text Body */}
            <div className="markdown text-sm leading-relaxed text-zinc-700">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                rehypePlugins={[rehypeSanitize]}
                components={{
                  a({ href, children }) {
                    if (href?.startsWith("#cite-")) return renderCitationPill(href.slice(6));
                    return (
                      <a href={href} rel="noopener noreferrer nofollow" className="text-emerald-700 underline">
                        {children}
                      </a>
                    );
                  },
                  code({ children }) {
                    return <code className="rounded border border-zinc-200 bg-zinc-100 px-1 font-mono text-[12px] text-zinc-800">{children}</code>;
                  },
                }}
              >
                {overview?.markdown ? linkCitations(overview.markdown) : "No summary yet."}
              </ReactMarkdown>
            </div>
          </div>

          {/* Sequential Reading Roadmap */}
          {overview?.reading_order && overview.reading_order.length > 0 && (
            <div className="p-6 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-4">
              <div className="flex items-center justify-between border-b border-zinc-200 pb-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-zinc-900 text-balance">
                    <span>Read these files first</span>
                </div>
                <span className="text-[11px] text-zinc-500 font-mono tabular-nums">
                  {overview.reading_order.length} steps
                </span>
              </div>

              <ol className="divide-y divide-zinc-200">
                {overview.reading_order.map((step) => (
                  <li key={step.step} className="flex gap-3 py-2.5">
                    <span className="w-5 shrink-0 text-right text-xs text-zinc-500 tabular-nums">{step.step}.</span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-baseline gap-x-2">
                        <Link
                          to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(step.path)}`}
                          className="break-all font-mono text-xs font-semibold text-zinc-900 hover:text-emerald-800 hover:underline"
                        >
                          {step.path}
                        </Link>
                        <span className="text-[11px] text-zinc-500">{step.category.replace("_", " ")}</span>
                      </div>
                      <p className="mt-0.5 text-xs leading-relaxed text-zinc-600 text-pretty">{step.reason}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>

        {/* Right Column (1 Col): Technology Stack & Entry Points */}
        <div className="space-y-6">
          {/* Tech Stack */}
          <div className="p-5 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-zinc-900 border-b border-zinc-200 pb-3 text-balance">
              <span>Built with</span>
            </div>

            {Object.keys(techByCategory).length === 0 ? (
              <p className="text-xs text-zinc-500 text-pretty">No frameworks or tools detected.</p>
            ) : (
              <div className="space-y-3.5">
                {Object.entries(techByCategory).map(([cat, items]) => (
                  <div key={cat} className="space-y-1.5">
                    <span className="block text-[11px] font-semibold capitalize text-zinc-500">
                      {cat}
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {items.map((tech) => (
                        <div
                          key={tech.name}
                          className="px-2 py-1 rounded-md bg-zinc-50 border border-zinc-200 text-xs text-zinc-800"
                          title={tech.evidence ? `Evidence: ${tech.evidence}` : tech.name}
                        >
                          <span className="size-1.5 rounded-full bg-emerald-700" />
                          <span>{tech.name}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Application Entry Points */}
          <div className="p-5 rounded-xl bg-white border border-zinc-200 shadow-xs space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-zinc-900 border-b border-zinc-200 pb-3 text-balance">
              <span>Where the app starts</span>
            </div>

            {!overview?.entry_points || overview.entry_points.length === 0 ? (
              <p className="text-xs text-zinc-500 text-pretty">No starting file found.</p>
            ) : (
              <div className="space-y-2.5">
                {overview.entry_points.map((ep, idx) => (
                  <div
                    key={idx}
                    className="p-3 rounded-lg bg-zinc-50 border border-zinc-200 space-y-1.5 hover:border-zinc-300 hover:bg-white transition-colors"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Link
                        to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(ep.path)}#L${ep.line}`}
                        className="font-mono text-xs font-semibold text-zinc-900 hover:text-emerald-700 transition-colors truncate flex items-center gap-1"
                      >
                        <span className="truncate">{ep.path}</span>
                        <span className="text-[11px] text-zinc-500 tabular-nums">:{ep.line}</span>
                        <ExternalLink className="size-3 shrink-0 opacity-50" />
                      </Link>
                      <span className="px-1.5 py-0.5 rounded text-[11px] bg-emerald-50 border border-emerald-200 text-emerald-700 shrink-0">
                        {ep.kind.replace("_", " ")}
                      </span>
                    </div>
                    <p className="text-[11px] text-zinc-600 leading-relaxed text-pretty">
                      {ep.description}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Interactive Citation Snippet Drawer Modal */}
      {activeSource && (
        <DialogOverlay label="Source code" onClose={() => setActiveSource(null)} className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4">
          <div className="relative w-full max-w-2xl bg-white border border-zinc-200 rounded-xl shadow-overlay p-5 text-zinc-900">
            <div className="flex items-start justify-between pb-3 border-b border-zinc-200">
              <div>
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    [{activeSource.id}]
                  </span>
                  <span className="font-mono text-sm font-medium text-zinc-900">
                    {activeSource.path}
                  </span>
                </div>
                <span className="text-xs text-zinc-500 font-mono block mt-1 tabular-nums">
                  Lines {activeSource.start_line}–{activeSource.end_line}
                  {activeSource.symbol ? ` · Symbol: ${activeSource.symbol}` : ""}
                </span>
              </div>
              <button
                onClick={() => setActiveSource(null)}
                aria-label="Close citation details"
                className="text-zinc-500 hover:text-zinc-700 transition-colors p-1 rounded-md"
              >
                <X className="size-5" />
              </button>
            </div>

            <div className="my-4 max-h-[350px] overflow-y-auto rounded-lg bg-zinc-50 border border-zinc-200 p-3">
              {activeSource.snippet ? (
                <pre className="font-mono text-xs text-zinc-800 leading-relaxed whitespace-pre-wrap">
                  {activeSource.snippet}
                </pre>
              ) : (
                <p className="text-xs text-zinc-500 italic">
                  The code this part of the summary is based on.
                </p>
              )}
            </div>

            <div className="flex items-center justify-between pt-2">
              <Link
                to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(activeSource.path)}#L${activeSource.start_line}`}
                onClick={() => setActiveSource(null)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-emerald-700 text-white hover:bg-emerald-800 transition-colors shadow-xs"
              >
                <FileText className="size-3.5" />
                <span>Open file</span>
              </Link>
              <button
                onClick={() => setActiveSource(null)}
                className="px-3 py-1.5 rounded-lg text-xs font-medium bg-white border border-zinc-200 text-zinc-700 hover:text-zinc-950 hover:bg-zinc-50 transition-colors cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </DialogOverlay>
      )}
    </div>
  );
};
