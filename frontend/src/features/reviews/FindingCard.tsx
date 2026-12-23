import React, { useState } from "react";
import { Link } from "react-router";
import { Check, Copy, Edit2, Wrench, X } from "lucide-react";
import { severityBadge, statusBadge } from "./display";
import type { ReviewFinding } from "./types";

interface FindingCardProps {
  repoId?: string;
  finding: ReviewFinding;
  /** Rejects when the change could not be saved; the reason has been shown by then. */
  onUpdate: (updates: Partial<ReviewFinding>) => Promise<unknown>;
}

/** One finding: accept it, reject it or change its text. */
export const FindingCard: React.FC<FindingCardProps> = ({ repoId, finding: f, onUpdate }) => {
  const [isEditing, setIsEditing] = useState(false);
  const [title, setTitle] = useState("");
  const [explanation, setExplanation] = useState("");
  const [note, setNote] = useState("");
  const [isCopied, setIsCopied] = useState(false);

  const startEdit = () => {
    setTitle(f.title);
    setExplanation(f.explanation);
    setNote(f.user_note || "");
    setIsEditing(true);
  };
  const save = async (updates: Partial<ReviewFinding>) => {
    try {
      await onUpdate(updates);
      setIsEditing(false);
    } catch {
      // The page shows the reason; the text stays open so that nothing typed is lost.
    }
  };
  const copyCode = (code: string) => {
    navigator.clipboard.writeText(code);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 2000);
  };

  return (
    <div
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
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full px-3 py-1.5 rounded-lg bg-white border border-zinc-200 text-sm text-zinc-900 focus:outline-none focus:border-emerald-500"
            />
          )}
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-1.5 shrink-0">
          {f.status !== "accepted" && (
            <button
              type="button"
              onClick={() => void save({ status: "accepted" })}
              title="Accept finding"
              className="p-1.5 rounded-lg text-emerald-700 hover:bg-emerald-50 border border-emerald-200 transition-colors cursor-pointer"
            >
              <Check className="w-4 h-4" />
            </button>
          )}

          {f.status !== "rejected" && (
            <button
              type="button"
              onClick={() => void save({ status: "rejected" })}
              title="Reject finding"
              className="p-1.5 rounded-lg text-red-700 hover:bg-red-50 border border-red-200 transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          )}

          {!isEditing ? (
            <button
              type="button"
              onClick={() => startEdit()}
              title="Edit finding"
              className="p-1.5 rounded-lg text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 border border-zinc-200 transition-colors cursor-pointer"
            >
              <Edit2 className="w-4 h-4" />
            </button>
          ) : (
            <button
              type="button"
              onClick={() =>
                void save({ title, explanation, user_note: note, status: "edited" })
              }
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
            value={explanation}
            onChange={(e) => setExplanation(e.target.value)}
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
                  onClick={() => copyCode(f.suggested_code!)}
                  className="absolute top-3 right-3 p-1 rounded bg-white hover:bg-zinc-50 border border-zinc-200 text-zinc-600 hover:text-zinc-900 shadow-xs transition-colors cursor-pointer"
                  title="Copy suggested code"
                >
                  {isCopied ? (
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
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="w-full px-3 py-1.5 rounded-lg bg-white border border-zinc-200 text-xs text-zinc-900 focus:outline-none focus:border-emerald-500"
          />
        )}
      </div>
    </div>
  );
};
