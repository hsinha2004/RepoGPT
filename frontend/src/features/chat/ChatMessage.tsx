import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeSanitize from "rehype-sanitize";
import { toast } from "sonner";
import { AlertTriangle, Compass, Copy, Loader2, RotateCw, ShieldAlert, ThumbsDown, ThumbsUp } from "lucide-react";
import { questionTypeLabel } from "../../components/plainLanguage";
import { linkCitations } from "./citations";
import { chatMarkdownComponents } from "./markdown";
import type { LiveAnswer, MessageUI } from "./types";

/** Tells which files and folders a question was limited to. */
const OnlyIn: React.FC<{ paths?: string[] }> = ({ paths }) =>
  paths?.length ? (
    <p className="mt-2 border-t border-zinc-200 pt-1.5 text-[11px] text-zinc-600">
      Only in <span className="font-mono break-all">{paths.join(", ")}</span>
    </p>
  ) : null;

export const LiveAnswerView: React.FC<{ answer: LiveAnswer }> = ({ answer }) => (
  <div className="flex flex-col items-start gap-2">
    <div className="flex items-center gap-2 text-[11px] text-zinc-500">
      <span>RepoGPT</span>
      <span>•</span>
      <span className="flex items-center gap-1 text-emerald-700 font-medium">
        <Loader2 className="size-3 animate-spin" />
        {answer.status}
      </span>
    </div>

    <div className="w-full max-w-[70ch] text-[15px] leading-7 text-zinc-900">
      {answer.route && (
        <div className="mb-2 flex items-center gap-2 border-b border-zinc-100 pb-2 text-[11px]">
          <span className="flex items-center gap-1 rounded bg-zinc-100 border border-zinc-200 px-2 py-0.5 text-zinc-700">
            <Compass className="size-3 text-emerald-700" />
            {questionTypeLabel(answer.route.intent)}
          </span>
        </div>
      )}

      <div className="markdown">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          rehypePlugins={[rehypeSanitize]}
          components={chatMarkdownComponents}
        >
          {answer.content ? linkCitations(answer.content) : "Writing the answer…"}
        </ReactMarkdown>
      </div>
    </div>
  </div>
);
/** The question that belongs to the answer being written. */
export const LiveQuestionView: React.FC<{ answer: LiveAnswer }> = ({ answer }) => (
  <div className="flex flex-col items-end gap-2">
    <div className="text-[11px] text-zinc-500">You</div>
    <div className="max-w-2xl whitespace-pre-wrap border border-zinc-200 bg-zinc-100 px-4 py-3 text-sm leading-relaxed text-zinc-950">
      {answer.question}
      <OnlyIn paths={answer.paths} />
    </div>
  </div>
);

interface ChatMessageProps {
  message: MessageUI;
  /** Another answer is being written, so this one cannot be written again now. */
  isBusy: boolean;
  /** The reader clicked the answer; `sourceId` is set when it was a citation. */
  onInspect: (sourceId?: string) => void;
  onRegenerate: () => void;
  onHelpful: () => void;
  onUnhelpful: () => void;
}

/** One saved question or answer. */
export const ChatMessage: React.FC<ChatMessageProps> = ({
  message: m,
  isBusy,
  onInspect,
  onRegenerate,
  onHelpful,
  onUnhelpful,
}) => {
  const isAssistant = m.role === "assistant";
  return (
    <div
      onClick={(e) => {
        if (!isAssistant) return;
        const cite = (e.target as HTMLElement).closest<HTMLElement>("[data-cite]");
        if (cite) e.preventDefault();
        onInspect(cite?.dataset.cite);
      }}
      className={`flex flex-col gap-2 ${isAssistant ? "items-start" : "items-end"}`}
    >
      {/* Sender Header */}
      <div className="flex items-center gap-2 text-[11px] text-zinc-500">
        <span>{isAssistant ? "RepoGPT" : "You"}</span>
        <span>•</span>
        <span className="tabular-nums">{new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
        {isAssistant && !m.cached && m.latency_ms?.total != null && (
          <span className="tabular-nums" title="How long this answer took">• {(m.latency_ms.total / 1000).toFixed(m.latency_ms.total < 10_000 ? 1 : 0)} s</span>
        )}
        {isAssistant && m.cached && (
          <span
            title="Someone asked this exact question before, so the saved answer was reused instantly."
            className="rounded bg-zinc-100 border border-zinc-200 px-1.5 py-0.5 text-[11px] text-zinc-700 font-medium"
          >
            Reused answer
          </span>
        )}
        {isAssistant && m.status === "stopped" && (
          <span className="text-zinc-600">Stopped before finishing</span>
        )}
        {isAssistant && m.status === "error" && (
          <span className="text-red-700">Generation failed</span>
        )}
      </div>

      {/* Message Bubble */}
      <div
        className={
          isAssistant
            ? "w-full max-w-[70ch] text-[15px] leading-7 text-zinc-900"
            : "max-w-2xl border border-zinc-200 bg-zinc-100 px-4 py-3 text-sm leading-relaxed text-zinc-950"
        }
      >
        {/* Metadata Header for Assistant */}
        {isAssistant && (
          <div className="mb-2 flex flex-wrap items-center gap-2 border-b border-zinc-100 pb-2 text-[11px]">
            {/* Route Intent Badge */}
            {m.route && (
              <span
                title={m.route.reason}
                className="flex items-center gap-1 rounded bg-zinc-100 border border-zinc-200 px-2 py-0.5 text-zinc-700"
              >
                <Compass className="size-3 text-emerald-700" />
                {questionTypeLabel(m.route.intent)}
              </span>
            )}

            {/* Confidence Badge */}
            {m.confidence && (
              <span
                title="How sure RepoGPT is that this answer matches the code. Open Evidence → Confidence for details."
                className={`flex items-center gap-1 rounded px-2 py-0.5 font-semibold border ${
                  m.confidence.label === "High"
                    ? "bg-green-50 text-green-700 border-green-200"
                    : m.confidence.label === "Medium"
                    ? "bg-amber-50 text-amber-700 border-amber-200"
                    : m.confidence.label === "Low"
                    ? "bg-red-50 text-red-700 border-red-200"
                    : "bg-zinc-100 text-zinc-600 border-zinc-200"
                }`}
              >
                <ShieldAlert className="h-3 w-3" />
                {m.confidence.label === "N/A" ? "Confidence not rated" : `${m.confidence.label} confidence (${(m.confidence.score * 100).toFixed(0)}%)`}
              </span>
            )}

            {/* Zero Citations Warning */}
            {(!m.citations || m.citations.length === 0) &&
              m.status === "complete" &&
              m.route?.intent !== "general" &&
              m.route?.intent !== "out_of_scope" && (
                <span className="flex items-center gap-1 text-amber-700 font-medium">
                  <AlertTriangle className="h-3 w-3" />
                  No supporting citations
                </span>
              )}
          </div>
        )}

        {/* Markdown Content */}
        {isAssistant && m.status === "streaming" && !m.content && (
          <p className="text-zinc-500">Writing the answer…</p>
        )}
        <div className={isAssistant ? "markdown" : "whitespace-pre-wrap"}>
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            rehypePlugins={[rehypeSanitize]}
            components={chatMarkdownComponents}
          >
            {isAssistant ? linkCitations(m.content) : m.content}
          </ReactMarkdown>
        </div>
        {!isAssistant && <OnlyIn paths={m.paths} />}
        {m.trace?.warnings?.map((w) => (
          <p key={w} className="mt-2 flex items-start gap-1.5 text-xs leading-5 text-amber-800">
            <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
            {w}
          </p>
        ))}

        {/* Assistant Action Bar */}
        {isAssistant && (
          <div className="mt-3 flex items-center justify-between border-t border-zinc-100 pt-2 text-zinc-500">
            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  navigator.clipboard.writeText(m.content);
                  toast.success("Answer copied to clipboard");
                }}
                title="Copy answer"
                aria-label="Copy answer to clipboard"
                className="rounded p-1 hover:bg-zinc-100 hover:text-zinc-800 cursor-pointer"
              >
                <Copy className="size-3" />
              </button>
              <button
                onClick={onRegenerate}
                disabled={isBusy || m.status === "streaming"}
                title="Answer again"
                aria-label="Regenerate answer"
                className="rounded p-1 hover:bg-zinc-100 hover:text-zinc-800 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <RotateCw className="size-3" />
              </button>
            </div>

            {/* Feedback buttons */}
            <div className="flex items-center gap-1">
              <button
                onClick={onHelpful}
                aria-label="Mark answer as helpful"
                className={`rounded p-1 hover:bg-zinc-100 cursor-pointer ${
                  m.feedback?.rating === "up" ? "text-emerald-700" : "hover:text-zinc-800"
                }`}
              >
                <ThumbsUp className="size-3" />
              </button>
              <button
                onClick={onUnhelpful}
                aria-label="Mark answer as unhelpful"
                className={`rounded p-1 hover:bg-zinc-100 cursor-pointer ${
                  m.feedback?.rating === "down" ? "text-red-700" : "hover:text-zinc-800"
                }`}
              >
                <ThumbsDown className="size-3" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
