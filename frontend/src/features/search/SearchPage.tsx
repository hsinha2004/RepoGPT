import React, { useState, useEffect } from "react";
import { useParams, useSearchParams, Link } from "react-router";
import { useMutation } from "@tanstack/react-query";
import { apiClient } from "../../api/client";
import {
  Search,
  Compass,
  FileCode,
  Clock,
  ExternalLink,
  Copy,
  Check,
  Code2,
  Filter,
} from "lucide-react";
import { STRATEGIES, StrategyId, questionTypeLabel, stepLabel, strategyLabel } from "../../components/plainLanguage";

const SNIPPET_KIND: Record<string, string> = {
  code: "Code",
  doc: "Docs",
  docs: "Docs",
  config: "Config",
  summary: "File summary",
};

type StrategyOption = "auto" | "keyword" | "vector" | "hybrid" | "hybrid_rerank";

interface RouteResultUI {
  intent: string;
  strategy: string;
  weights: { bm25: number; vector: number };
  enrich: { symbol_lookup: boolean; graph_expand: boolean; summary_scope: boolean };
  identifiers: string[];
  search_queries: string[];
  reason: string;
}

interface RetrievedChunkUI {
  chunk_id: string;
  repo_id: string;
  commit_sha: string;
  path: string;
  language: string;
  chunk_type: string;
  symbol_name?: string | null;
  symbol_kind?: string | null;
  parent_symbol?: string | null;
  start_line: number;
  end_line: number;
  part: number;
  parts: number;
  text: string;
  embed_text: string;
  token_count: number;
  score: number;
  ranks: {
    bm25?: number | null;
    vector?: number | null;
    symbol?: number | null;
    graph?: number | null;
  };
  rerank_score?: number | null;
}

interface SearchResponseUI {
  query: string;
  route: RouteResultUI;
  results: RetrievedChunkUI[];
  context: string;
  total_candidates: number;
  latency_ms: Record<string, number>;
}

const SAMPLE_QUERIES = [
  "Where is authentication implemented?",
  "AuthService.login",
  "How does a request flow from API to database?",
  "Tech stack and repository architecture",
  "How to configure environment variables and docker",
  "TaskService.create_task",
];

export const SearchPage: React.FC = () => {
  const { repoId } = useParams<{ repoId: string }>();
  const [searchParams] = useSearchParams();
  const qParam = searchParams.get("q") || "";

  const [query, setQuery] = useState(qParam);
  const [strategy, setStrategy] = useState<StrategyOption>("auto");
  const [filePattern, setFilePattern] = useState("");
  const [language, setLanguage] = useState("");
  const [showFilters, setShowFilters] = useState(false);
  const [activeTab, setActiveTab] = useState<"results" | "context">("results");
  const [copiedContext, setCopiedContext] = useState(false);

  // Search Mutation
  const searchMutation = useMutation({
    mutationFn: async (overrideQuery?: string) => {
      const activeQuery = overrideQuery !== undefined ? overrideQuery : query;
      if (!repoId || !activeQuery.trim()) return null;
      const res = await apiClient.POST("/api/v1/repos/{repo_id}/search", {
        params: { path: { repo_id: repoId } },
        body: {
          query: activeQuery.trim(),
          strategy: strategy,
          top_k: 12,
          file_pattern: filePattern.trim() || undefined,
          language: language.trim() || undefined,
        },
      });
      if (res.error) {
        throw new Error("Search failed: " + JSON.stringify(res.error));
      }
      return res.data as SearchResponseUI;
    },
  });

  useEffect(() => {
    if (qParam && qParam.trim() && repoId) {
      setQuery(qParam);
      searchMutation.mutate(qParam);
    }
  }, [qParam, repoId]);

  const handleSearch = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!query.trim()) return;
    searchMutation.mutate(query);
  };

  const handleSelectSample = (sample: string) => {
    setQuery(sample);
    searchMutation.mutate(sample);
  };

  const handleCopyContext = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedContext(true);
    setTimeout(() => setCopiedContext(false), 2000);
  };

  const data = searchMutation.data;

  const getIntentBadgeColor = (intent: string) => {
    switch (intent) {
      case "locate":
        return "bg-emerald-50 text-emerald-700 border-emerald-200";
      case "explain":
        return "bg-blue-50 text-blue-700 border-blue-200";
      case "flow":
        return "bg-purple-50 text-purple-700 border-purple-200";
      case "architecture":
        return "bg-amber-50 text-amber-700 border-amber-200";
      case "dependency":
        return "bg-indigo-50 text-indigo-700 border-indigo-200";
      case "config":
        return "bg-zinc-100 text-zinc-700 border-zinc-300";
      case "general":
        return "bg-zinc-100 text-zinc-700 border-zinc-200";
      case "out_of_scope":
        return "bg-rose-50 text-rose-700 border-rose-200";
      default:
        return "bg-zinc-100 text-zinc-700 border-zinc-200";
    }
  };

  return (
    <div className="space-y-6 pb-12 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col gap-1 border-b border-zinc-200 pb-4">
        <div className="flex items-center justify-between mt-2">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-zinc-950 text-balance">Search</h1>
            <p className="text-sm text-zinc-600 mt-1 max-w-2xl text-pretty">
              Type a question or a function name to find the matching code. Under the results you
              can see how RepoGPT searched.
            </p>
          </div>
          <Link
            to={`/app/repos/${repoId}/explorer`}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-zinc-200 text-xs font-medium text-zinc-700 hover:text-zinc-950 hover:bg-zinc-50 transition-colors shadow-xs"
          >
            <Code2 className="size-4" />
            Browse files
          </Link>
        </div>
      </div>

      {/* Search Input Bar */}
      <div className="bg-white border border-zinc-200 rounded-xl p-4 shadow-xs">
        <form onSubmit={handleSearch} className="space-y-3">
          <div className="flex flex-col md:flex-row gap-3 items-stretch md:items-center">
            <div className="relative flex-1">
              <Search className="absolute left-3.5 top-3 size-5 text-zinc-500" />
              <input aria-label="Question or function name"
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="e.g. Where is login handled?  or  AuthService.login"
                className="w-full pl-11 pr-4 py-2.5 rounded-lg bg-white border border-zinc-200 text-zinc-900 placeholder-zinc-500 text-sm focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 transition-colors shadow-xs"
              />
            </div>

            {/* Strategy Picker */}
            <div className="flex items-center gap-2">
              <select aria-label="Search method"
                title={STRATEGIES[strategy as StrategyId].help}
                value={strategy}
                onChange={(e) => setStrategy(e.target.value as StrategyOption)}
                className="px-3 py-2.5 rounded-lg bg-white border border-zinc-200 text-zinc-800 text-sm focus:outline-none focus:border-emerald-500 transition-colors cursor-pointer shadow-xs"
              >
                {(["auto", "hybrid_rerank", "hybrid", "vector", "keyword"] as StrategyId[]).map((id) => (
                  <option key={id} value={id}>
                    {id === "auto" ? "Automatic (recommended)" : STRATEGIES[id].label}
                  </option>
                ))}
              </select>

              <button
                type="button"
                onClick={() => setShowFilters(!showFilters)}
                aria-label="Show filters"
                className={`p-2.5 rounded-lg border transition-colors cursor-pointer shadow-xs ${
                  showFilters
                    ? "bg-emerald-50 border-emerald-300 text-emerald-700"
                    : "bg-white border-zinc-200 text-zinc-500 hover:text-zinc-800 hover:bg-zinc-50"
                }`}
                title="Filter by file or language"
              >
                <Filter className="size-4" />
              </button>

              <button
                type="submit"
                disabled={searchMutation.isPending || !query.trim()}
                className="px-5 py-2.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white font-medium text-sm transition-colors shadow-xs flex items-center gap-2 cursor-pointer"
              >
                {searchMutation.isPending ? (
                  <>
                    <div className="size-4 border-2 border-white/20 border-t-white rounded-full animate-spin" />
                    Searching...
                  </>
                ) : (
                  <>
                    <Search className="size-4" />
                    Search
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Optional Filters */}
          {showFilters && (
            <div className="pt-3 border-t border-zinc-200 flex flex-wrap gap-4 items-center text-xs">
              <div className="flex items-center gap-2">
                <span className="text-zinc-600">Only files matching</span>
                <input aria-label="Only files matching"
                  type="text"
                  value={filePattern}
                  onChange={(e) => setFilePattern(e.target.value)}
                  placeholder="e.g. *.py, src/*"
                  className="px-2.5 py-1.5 rounded bg-zinc-50 border border-zinc-200 text-zinc-900 text-xs placeholder-zinc-500 focus:outline-none focus:border-emerald-500 font-mono"
                />
              </div>

              <div className="flex items-center gap-2">
                <span className="text-zinc-600">Language</span>
                <input aria-label="Language filter"
                  type="text"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  placeholder="e.g. python, typescript"
                  className="px-2.5 py-1.5 rounded bg-zinc-50 border border-zinc-200 text-zinc-900 text-xs placeholder-zinc-500 focus:outline-none focus:border-emerald-500 font-mono"
                />
              </div>

              {(filePattern || language) && (
                <button
                  type="button"
                  onClick={() => {
                    setFilePattern("");
                    setLanguage("");
                  }}
                  className="text-xs text-emerald-700 hover:underline cursor-pointer"
                >
                  Clear filters
                </button>
              )}
            </div>
          )}
        </form>

        {/* Sample Queries */}
        {!data && (
          <div className="mt-4 pt-3 border-t border-zinc-100">
            <div className="flex items-center gap-1.5 text-xs text-zinc-500 mb-2">
              <span>Try an example</span>
            </div>
            <div className="flex flex-wrap gap-2">
              {SAMPLE_QUERIES.map((sq) => (
                <button
                  key={sq}
                  type="button"
                  onClick={() => handleSelectSample(sq)}
                  className="px-2.5 py-1 rounded-md bg-zinc-50 hover:bg-emerald-50 border border-zinc-200 hover:border-emerald-300 text-xs text-zinc-700 hover:text-emerald-700 transition-colors cursor-pointer shadow-xs"
                >
                  {sq}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Error Banner */}
      {searchMutation.isError && (
        <div role="alert" className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm text-pretty shadow-xs">
          The search didn't work. Make sure this repository has finished importing, then try again.
        </div>
      )}

      {/* Results Section */}
      {data && (
        <div className="space-y-6">
          {/* Router Decision Banner */}
          <div className="bg-white border border-zinc-200 rounded-xl p-5 shadow-xs space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-200 pb-3">
              <div className="flex items-center gap-2">
                <Compass className="size-5 text-emerald-700" />
                <h3 className="text-sm font-semibold text-zinc-900 text-balance">How RepoGPT searched</h3>
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`px-2.5 py-0.5 rounded-full text-xs font-medium border ${getIntentBadgeColor(
                    data.route.intent
                  )}`}
                >
                  {questionTypeLabel(data.route.intent)}
                </span>
                <span
                  title={STRATEGIES[data.route.strategy as StrategyId]?.help}
                  className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200"
                >
                  {strategyLabel(data.route.strategy)}
                </span>
              </div>
            </div>

            <p className="text-sm text-zinc-700 italic text-pretty">
              &ldquo;{data.route.reason}&rdquo;
            </p>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1 text-xs">
              {/* Identifiers */}
              <div className="space-y-1.5">
                <span className="text-zinc-500 font-medium">Code names in your question</span>
                <div className="flex flex-wrap gap-1.5">
                  {data.route.identifiers.length > 0 ? (
                    data.route.identifiers.map((ident) => (
                      <span
                        key={ident}
                        className="px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-700 font-mono text-[11px]"
                      >
                        {ident}
                      </span>
                    ))
                  ) : (
                    <span className="text-zinc-500">None</span>
                  )}
                </div>
              </div>

              {/* Enrichments & Weights */}
              <div className="space-y-1.5">
                <span className="text-zinc-500 font-medium">Extra steps</span>
                <div className="flex flex-wrap gap-1.5 text-[11px] tabular-nums">
                  {data.route.enrich.symbol_lookup && (
                    <span className="px-1.5 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-700">
                      Looked up function names
                    </span>
                  )}
                  {data.route.enrich.graph_expand && (
                    <span className="px-1.5 py-0.5 rounded bg-zinc-100 border border-zinc-300 text-zinc-700">
                      Followed imports
                    </span>
                  )}
                  {data.route.enrich.summary_scope && (
                    <span className="px-1.5 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-700">
                      Used file summaries
                    </span>
                  )}
                  <span
                    title="How much each method counted when combining results"
                    className="px-1.5 py-0.5 rounded bg-zinc-100 border border-zinc-200 text-zinc-600"
                  >
                    Exact words {Math.round(data.route.weights.bm25 * 100)}% · Meaning{" "}
                    {Math.round(data.route.weights.vector * 100)}%
                  </span>
                </div>
              </div>

              {/* Latency Telemetry */}
              <div className="space-y-1.5">
                <span className="text-zinc-500 font-medium flex items-center gap-1">
                  <Clock className="size-3.5 text-zinc-500" />
                  Time taken
                </span>
                <div className="flex flex-wrap gap-1.5 text-[11px] text-zinc-700 tabular-nums">
                  {Object.entries(data.latency_ms).map(([k, v]) => (
                    <span key={k} className="px-1.5 py-0.5 rounded bg-zinc-50 border border-zinc-200">
                      {stepLabel(k)}: {Math.round(v)} ms
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* View Mode Tabs */}
          <div className="flex items-center justify-between border-b border-zinc-200 pb-2">
            <div className="flex items-center gap-4">
              <button
                type="button"
                onClick={() => setActiveTab("results")}
                className={`pb-2 text-sm font-medium transition-colors relative cursor-pointer ${
                  activeTab === "results"
                    ? "text-zinc-900 border-b-2 border-emerald-600 font-semibold"
                    : "text-zinc-500 hover:text-zinc-800"
                }`}
              >
                Matching code ({data.results.length})
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("context")}
                className={`pb-2 text-sm font-medium transition-colors relative cursor-pointer ${
                  activeTab === "context"
                    ? "text-zinc-900 border-b-2 border-emerald-600 font-semibold"
                    : "text-zinc-500 hover:text-zinc-800"
                }`}
              >
                What the AI would see
              </button>
            </div>
            <span className="text-xs text-zinc-500 tabular-nums">
              Checked {data.total_candidates} code snippets
            </span>
          </div>

          {/* Tab 1: Retrieved Chunks List */}
          {activeTab === "results" && (
            <div className="space-y-4">
              {data.results.length === 0 ? (
                <div className="p-12 text-center text-zinc-500 border border-dashed border-zinc-200 rounded-xl text-pretty bg-white">
                  No code matched. Try other words, or switch the search method to Automatic.
                </div>
              ) : (
                data.results.map((chunk, idx) => (
                  <div
                    key={chunk.chunk_id}
                    className="bg-white border border-zinc-200 hover:border-zinc-300 rounded-xl p-4 transition-colors shadow-xs space-y-3"
                  >
                    {/* Header */}
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-mono text-xs font-semibold tabular-nums">
                          #{idx + 1}
                        </span>
                        <FileCode className="size-4 text-zinc-500" />
                        <span className="font-mono text-xs text-zinc-900 font-medium">
                          {chunk.path}:{chunk.start_line}-{chunk.end_line}
                        </span>
                        {chunk.symbol_name && (
                          <span className="px-2 py-0.5 rounded bg-zinc-100 border border-zinc-300 text-zinc-700 font-mono text-[11px]">
                            {chunk.symbol_name}
                            {chunk.symbol_kind ? ` (${chunk.symbol_kind})` : ""}
                          </span>
                        )}
                        <span className="px-1.5 py-0.5 rounded bg-zinc-100 border border-zinc-200 text-zinc-600 text-xs">
                          {SNIPPET_KIND[chunk.chunk_type] ?? chunk.chunk_type}
                        </span>
                      </div>

                      {/* Explorer Deep Link */}
                      <Link
                        to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(
                          chunk.path
                        )}#L${chunk.start_line}-L${chunk.end_line}`}
                        className="flex items-center gap-1 text-xs text-emerald-700 hover:text-emerald-700 font-medium transition-colors"
                      >
                        <span>Open file</span>
                        <ExternalLink className="size-3" />
                      </Link>
                    </div>

                    {/* Rank pills & Scores */}
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="text-zinc-500 font-medium">Match score</span>
                      <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-mono font-medium tabular-nums">
                        {chunk.rerank_score !== null && chunk.rerank_score !== undefined
                          ? `${chunk.rerank_score.toFixed(2)} (double-checked)`
                          : chunk.score.toFixed(3)}
                      </span>

                      {chunk.ranks.bm25 && (
                        <span title="Position in the exact-word search" className="px-1.5 py-0.5 rounded bg-zinc-100 border border-zinc-200 text-zinc-700 text-[11px] tabular-nums">
                          Words #{chunk.ranks.bm25}
                        </span>
                      )}
                      {chunk.ranks.vector && (
                        <span title="Position in the similar-meaning search" className="px-1.5 py-0.5 rounded bg-zinc-100 border border-zinc-200 text-zinc-700 text-[11px] tabular-nums">
                          Meaning #{chunk.ranks.vector}
                        </span>
                      )}
                      {chunk.ranks.symbol && (
                        <span title="Position in the function-name lookup" className="px-1.5 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-700 text-[11px] tabular-nums">
                          Name #{chunk.ranks.symbol}
                        </span>
                      )}
                      {chunk.ranks.graph && (
                        <span title="Found by following imports" className="px-1.5 py-0.5 rounded bg-zinc-100 border border-zinc-300 text-zinc-700 text-[11px] tabular-nums">
                          Imports #{chunk.ranks.graph}
                        </span>
                      )}
                    </div>

                    {/* Code Snippet with line numbers */}
                    <div className="bg-zinc-50 border border-zinc-200 rounded-lg p-3 font-mono text-xs overflow-x-auto max-h-60 leading-relaxed text-zinc-800">
                      <pre>
                        {chunk.text.split("\n").map((line, lIdx) => {
                          const lineNum = chunk.start_line + lIdx;
                          return (
                            <div key={lIdx} className="table-row">
                              <span className="table-cell pr-4 text-zinc-500 select-none text-right tabular-nums">
                                {lineNum}
                              </span>
                              <span className="table-cell">{line}</span>
                            </div>
                          );
                        })}
                      </pre>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {/* Tab 2: Formatted XML Context */}
          {activeTab === "context" && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs text-zinc-600 text-pretty">
                  This is the code, with its line numbers, that RepoGPT gives the AI when you ask this question in Chat.
                </span>
                <button
                  type="button"
                  onClick={() => handleCopyContext(data.context)}
                  aria-label="Copy this text"
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-zinc-200 hover:bg-zinc-50 text-xs text-zinc-700 hover:text-zinc-950 transition-colors cursor-pointer shadow-xs"
                >
                  {copiedContext ? (
                    <>
                      <Check className="size-3.5 text-emerald-700" />
                      <span>Copied!</span>
                    </>
                  ) : (
                    <>
                      <Copy className="size-3.5" />
                      <span>Copy</span>
                    </>
                  )}
                </button>
              </div>

              <div className="bg-zinc-50 border border-zinc-200 rounded-xl p-4 font-mono text-xs text-zinc-800 overflow-x-auto max-h-[600px] whitespace-pre">
                {data.context}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
