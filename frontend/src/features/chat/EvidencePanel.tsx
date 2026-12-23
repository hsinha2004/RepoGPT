import React from "react";
import { Link } from "react-router";
import { ChevronRight, Clock, ExternalLink } from "lucide-react";
import { questionTypeLabel, stepLabel, strategyLabel } from "../../components/plainLanguage";
import { relativeRelevance } from "./relevance";
import type { ConfidenceUI, LiveAnswer, MessageUI, SourceUI } from "./types";

export type EvidenceTab = "sources" | "trace" | "confidence";

const TABS: { id: EvidenceTab; label: string }[] = [
  { id: "sources", label: "Sources" },
  { id: "trace", label: "Steps" },
  { id: "confidence", label: "Confidence" },
];

const FACTORS: { key: keyof ConfidenceUI["factors"]; label: string; title: string }[] = [
  { key: "r", label: "Found code matches the question", title: "Retrieval relevance (R), 35% of the score" },
  { key: "c", label: "Citations point to real code", title: "Citation validity (C), 20% of the score" },
  { key: "k", label: "Sentences backed by a citation", title: "Citation coverage (K), 15% of the score" },
  { key: "g", label: "Answer agrees with the code", title: "Grounding check (G), 30% of the score" },
];

interface EvidencePanelProps {
  repoId?: string;
  /** Set when the chat searches several repositories: tells which one a source is from. */
  repoNames?: Map<string, string>;
  answer?: LiveAnswer | MessageUI;
  timings: Record<string, number>;
  tab: EvidenceTab;
  onTab: (tab: EvidenceTab) => void;
  onClose: () => void;
}

/** The code, the steps and the confidence behind one answer. */
export const EvidencePanel: React.FC<EvidencePanelProps> = ({
  repoId,
  repoNames,
  answer,
  timings,
  tab,
  onTab,
  onClose,
}) => {
  // Sources the answer actually cites come first, so each key's source is visible without scrolling.
  const rawSources = answer?.sources || [];
  const citedIds = new Set((answer?.citations || []).map((c) => c.source_id));
  const rawRelevance = relativeRelevance(rawSources.map((s) => s.scores));
  const order = rawSources
    .map((_, i) => i)
    .sort((a, b) => Number(citedIds.has(rawSources[b].id)) - Number(citedIds.has(rawSources[a].id)));
  const sources = order.map((i) => rawSources[i]);
  const relevance = order.map((i) => rawRelevance[i]);
  const route = answer?.route || null;
  const confidence = answer?.confidence || null;

  return (
    <aside className="absolute inset-y-0 right-0 z-20 flex w-full flex-col border-l border-zinc-200 bg-white shadow-overlay max-xl:animate-in-right sm:w-96 xl:static xl:shrink-0 xl:shadow-none">
      {/* Header & Tabs */}
      <div className="flex items-center justify-between border-b border-zinc-200 p-3">
        <div className="flex items-center text-xs" role="tablist" aria-label="Evidence">
          {TABS.map(({ id, label }) => (
            <button
              key={id}
              onClick={() => onTab(id)}
              role="tab"
              aria-selected={tab === id}
              className={`border-b-2 px-2.5 py-1.5 font-medium transition-colors cursor-pointer ${
                tab === id
                  ? "border-zinc-950 text-zinc-950"
                  : "border-transparent text-zinc-600 hover:text-zinc-950"
              }`}
            >
              {id === "sources" ? `${label} (${sources.length})` : label}
            </button>
          ))}
        </div>

        <button
          onClick={() => onClose()}
          aria-label="Close evidence"
          className="rounded p-1 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-700 cursor-pointer"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-y-auto p-3">
        {/* --- Tab 1: Sources --- */}
        {tab === "sources" && (
          <div className="divide-y divide-zinc-200">
            {sources.length === 0 ? (
              <div className="p-6 text-center text-xs text-zinc-500">
                Ask a question. The code snippets the answer is based on will show up here.
              </div>
            ) : (
              sources.map((s: SourceUI, idx: number) => (
                <div
                  key={idx}
                  id={`source-${s.id}`}
                  className="space-y-2 py-3 text-xs first:pt-0"
                >
                  <div className="flex items-center justify-between">
                    <span
                      title={citedIds.has(s.id) ? "Cited in the answer" : "Found, but not cited"}
                      className={`px-1.5 py-0.5 font-mono text-[11px] font-bold ${
                        citedIds.has(s.id) ? "bg-emerald-700 text-white" : "border border-zinc-300 text-zinc-600"
                      }`}
                    >
                      {s.id}
                    </span>
                    <Link
                      to={`/app/repos/${s.repo_id || repoId}/explorer?file=${encodeURIComponent(
                        s.path
                      )}#L${s.start_line}-L${s.end_line}`}
                      className="flex items-center gap-1 text-[11px] text-emerald-700 hover:underline font-medium"
                    >
                      Open file <ExternalLink className="size-3" />
                    </Link>
                  </div>

                  <div className="text-[11px] text-zinc-900 font-mono break-all tabular-nums">
                    {repoNames && s.repo_id && (
                      <span className="text-emerald-800">{repoNames.get(s.repo_id) ?? "Repository"} · </span>
                    )}
                    {s.path}:{s.start_line}-{s.end_line}
                  </div>

                  {/* Relevance as halftone density, compared with the best match in this answer. */}
                  <div
                    className="relative flex items-center gap-2"
                    title="How relevant this snippet was, compared with the best match in this answer"
                  >
                    <div className="halftone-track h-2.5 flex-1 text-zinc-950" aria-hidden="true">
                      <div className="halftone-fill" style={{ "--value": relevance[idx] } as React.CSSProperties} />
                    </div>
                    <span className="w-14 text-right text-xl leading-none font-semibold text-zinc-950 tabular-nums">
                      <span className="sr-only">Relevance </span>
                      {Math.round(relevance[idx] * 100)}%
                    </span>
                  </div>

                  {s.symbol && (
                    <div className="text-[11px] text-zinc-500">
                      In: <code className="text-zinc-800 bg-white px-1 py-0.5 rounded border border-zinc-200">{s.symbol}</code>
                    </div>
                  )}

                  {/* Snippet box */}
                  <pre className="max-h-28 overflow-y-auto rounded bg-white border border-zinc-200 p-2 font-mono text-[11px] text-zinc-700 whitespace-pre-wrap">
                    {s.snippet}
                  </pre>
                </div>
              ))
            )}
          </div>
        )}

        {/* --- Tab 2: Steps --- */}
        {tab === "trace" && (
          <div className="space-y-4 text-xs">
            {route ? (
              <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 space-y-2 shadow-xs">
                <div className="text-xs font-medium text-zinc-500">
                  How RepoGPT handled your question
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span className="text-zinc-500">Question type</span>
                  <span className="text-zinc-900 font-medium text-right">{questionTypeLabel(route.intent)}</span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span className="text-zinc-500">Search method</span>
                  <span className="text-zinc-900 font-medium text-right">{strategyLabel(route.strategy)}</span>
                </div>
                <div className="flex flex-col gap-1 pt-1 border-t border-zinc-200">
                  <span className="text-zinc-500">Why</span>
                  <span className="text-zinc-700 text-[11px] leading-relaxed">
                    {route.reason}
                  </span>
                </div>
              </div>
            ) : (
              <div className="p-6 text-center text-xs text-zinc-500">
                Ask a question to see how it was answered.
              </div>
            )}

            {/* Timing Breakdown */}
            {Object.keys(timings).length > 0 && (
              <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 space-y-2 shadow-xs">
                <div className="text-xs font-medium text-zinc-500 flex items-center gap-1.5">
                  <Clock className="size-3.5" />
                  Time taken
                </div>
                {Object.entries(timings).map(([stage, ms]) => (
                  <div key={stage} className="flex items-center justify-between text-[11px]">
                    <span className="text-zinc-500">{stepLabel(stage)}</span>
                    <span className="font-mono text-zinc-900 tabular-nums">{Math.round(Number(ms))} ms</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* --- Tab 3: Confidence --- */}
        {tab === "confidence" && (
          <div className="space-y-4 text-xs">
            {confidence ? (
              <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 space-y-3 shadow-xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-zinc-500">
                    How sure RepoGPT is
                  </span>
                  <span className="font-mono text-sm font-bold text-zinc-900 tabular-nums">
                    {(confidence.score * 100).toFixed(0)}%
                  </span>
                </div>

                {/* Factors Breakdown Progress Bars */}
                <div className="space-y-2 pt-2 border-t border-zinc-200">
                  {FACTORS.map(({ key, label, title }) => {
                    const value = confidence.factors[key];
                    if (value == null) return null;
                    const percent = `${(value * 100).toFixed(0)}%`;
                    return (
                      <div key={key}>
                        <div className="flex justify-between text-[11px] text-zinc-600 mb-1">
                          <span title={title}>{label}</span>
                          <span className="tabular-nums font-mono font-medium">{percent}</span>
                        </div>
                        <div className="h-1.5 w-full bg-zinc-200 rounded-full overflow-hidden">
                          <div className="h-full bg-emerald-700" style={{ width: `${value * 100}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : (
              <div className="p-6 text-center text-xs text-zinc-500">
                Ask a question to see how sure RepoGPT is about the answer.
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
};
