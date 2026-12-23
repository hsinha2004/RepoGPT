import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ThemedToken } from "shiki/core";
import { Copy, Check, MessageSquareCode, Link2 } from "lucide-react";
import { toast } from "sonner";
import { grammarFor, highlight } from "./highlight";

interface CodeViewerProps {
  path: string;
  content: string;
  language: string;
  highlightRange: { start: number; end: number } | null;
  onSelectRange: (range: { start: number; end: number } | null) => void;
  onAskAboutSelection: (start: number, end: number) => void;
}

const LINES_PER_BLOCK = 100;
const LINE_HEIGHT = 24; // px, the h-6 below

/** Columns a line needs at most: tabs jump up to 8, non-Latin letters can be two wide. */
const width = (line: string) => line.replace(/\t/g, "        ").replace(/[\u0080-\uffff]/g, "xx").length;

interface LineBlockProps {
  first: number;
  lines: string[];
  tokens?: ThemedToken[][];
  /** The selected part of this block; null keeps every other block from drawing again. */
  from: number | null;
  to: number | null;
  onLineClick: (line: number, event: React.MouseEvent) => void;
}

const LineBlock = React.memo<LineBlockProps>(({ first, lines, tokens, from, to, onLineClick }) => (
  <div
    // The browser skips blocks outside the screen, and Ctrl+F still finds text in them.
    style={{ contentVisibility: "auto", containIntrinsicSize: `auto ${lines.length * LINE_HEIGHT}px` }}
  >
    {lines.map((line, index) => {
      const lineNum = first + index;
      const selected = from !== null && to !== null && lineNum >= from && lineNum <= to;
      return (
        <div
          key={lineNum}
          data-line={lineNum}
          className={`group flex h-6 leading-6 ${
            selected ? "bg-emerald-50/80 text-emerald-950" : "text-zinc-800 hover:bg-zinc-50"
          }`}
        >
          <span
            onClick={(e) => onLineClick(lineNum, e)}
            className={`w-14 shrink-0 cursor-pointer select-none border-r border-zinc-200 px-3 text-right text-[11px] tabular-nums ${
              selected
                ? "bg-emerald-100/60 font-semibold text-emerald-700"
                : "text-zinc-500 group-hover:text-zinc-700"
            }`}
          >
            {lineNum}
          </span>
          <span className="whitespace-pre px-4">
            {tokens?.[index]?.map((t, i) => (
              <span key={i} style={{ color: t.color }}>
                {t.content}
              </span>
            )) ?? line}
          </span>
        </div>
      );
    })}
  </div>
));

export const CodeViewer: React.FC<CodeViewerProps> = ({
  path,
  content,
  language,
  highlightRange,
  onSelectRange,
  onAskAboutSelection,
}) => {
  const [copied, setCopied] = useState(false);
  const codeRef = useRef<HTMLDivElement>(null);

  const lines = useMemo(() => content.split(/\r?\n/), [content]);
  const minWidth = useMemo(() => lines.reduce((longest, line) => Math.max(longest, width(line)), 0), [lines]);
  const blocks = useMemo(
    () =>
      Array.from({ length: Math.ceil(lines.length / LINES_PER_BLOCK) }, (_, i) =>
        lines.slice(i * LINES_PER_BLOCK, (i + 1) * LINES_PER_BLOCK)
      ),
    [lines]
  );

  const grammar = grammarFor(path, language);
  // Plain text first; the colours follow. If they cannot be loaded, the text simply stays plain.
  const { data: tokenBlocks } = useQuery({
    queryKey: ["highlight", grammar, content],
    queryFn: async () => {
      const tokens = await highlight(content, grammar!);
      return tokens && blocks.map((_, i) => tokens.slice(i * LINES_PER_BLOCK, (i + 1) * LINES_PER_BLOCK));
    },
    enabled: !!grammar,
    staleTime: Infinity,
    gcTime: 60_000,
    retry: false,
  });

  // Scroll to highlightRange start when it changes
  useEffect(() => {
    if (highlightRange && highlightRange.start) {
      codeRef.current
        ?.querySelector(`[data-line="${highlightRange.start}"]`)
        ?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [highlightRange]);

  const selection = useRef(highlightRange);
  selection.current = highlightRange;
  const select = useRef(onSelectRange);
  select.current = onSelectRange;
  const handleLineClick = useCallback((lineNum: number, event: React.MouseEvent) => {
    const current = selection.current;
    if (event.shiftKey && current) {
      select.current({ start: Math.min(current.start, lineNum), end: Math.max(current.end, lineNum) });
    } else if (current?.start === lineNum && current.end === lineNum) {
      select.current(null);
    } else {
      select.current({ start: lineNum, end: lineNum });
    }
  }, []);

  const copyPermalink = () => {
    let url = window.location.href.split("#")[0];
    if (highlightRange) {
      url +=
        highlightRange.start === highlightRange.end
          ? `#L${highlightRange.start}`
          : `#L${highlightRange.start}-L${highlightRange.end}`;
    }
    navigator.clipboard.writeText(url);
    toast.success("Link to these lines copied");
  };

  const copyCode = () => {
    let textToCopy = content;
    if (highlightRange) {
      textToCopy = lines
        .slice(highlightRange.start - 1, highlightRange.end)
        .join("\n");
    }
    navigator.clipboard.writeText(textToCopy);
    setCopied(true);
    toast.success("Code copied");
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="flex flex-col h-full bg-white font-mono text-xs select-text text-zinc-900">
      {/* Code Viewer Toolbar */}
      <div className="flex items-center justify-between px-4 py-2 bg-zinc-50 border-b border-zinc-200 text-zinc-600">
        <div className="flex items-center gap-2">
          <span className="text-[11px] text-zinc-500 font-sans tabular-nums">
            {lines.length} lines
          </span>
          {highlightRange && (
            <span className="text-[11px] text-zinc-800 font-sans bg-white px-2 py-0.5 rounded border border-zinc-300 font-medium tabular-nums">
              Lines {highlightRange.start}
              {highlightRange.end !== highlightRange.start && `–${highlightRange.end}`} selected
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {highlightRange && (
            <button
              onClick={() =>
                onAskAboutSelection(highlightRange.start, highlightRange.end)
              }
              className="flex items-center gap-1 px-2.5 py-1 bg-emerald-700 hover:bg-emerald-800 text-white rounded text-xs transition-colors font-sans cursor-pointer shadow-xs"
            >
              <MessageSquareCode className="size-3.5" />
              <span>Ask about selection</span>
            </button>
          )}

          <button
            onClick={copyPermalink}
            title="Copy a link to these lines"
            aria-label="Copy a link to these lines"
            className="flex items-center gap-1 px-2 py-1 bg-white border border-zinc-200 hover:bg-zinc-100 text-zinc-700 rounded text-xs transition-colors font-sans cursor-pointer shadow-xs"
          >
            <Link2 className="size-3.5" />
            <span>Copy link</span>
          </button>

          <button
            onClick={copyCode}
            title="Copy the code"
            aria-label="Copy the code"
            className="flex items-center gap-1 px-2 py-1 bg-white border border-zinc-200 hover:bg-zinc-100 text-zinc-700 rounded text-xs transition-colors font-sans cursor-pointer shadow-xs"
          >
            {copied ? (
              <Check className="size-3.5 text-green-700" />
            ) : (
              <Copy className="size-3.5" />
            )}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>
        </div>
      </div>

      {/* Code Text with Line Numbers */}
      <div ref={codeRef} className="flex-1 overflow-auto py-2 custom-scrollbar">
        <div style={{ minWidth: `calc(${minWidth}ch + 6rem)` }}>
          {blocks.map((block, i) => {
            const first = i * LINES_PER_BLOCK + 1;
            const last = first + block.length - 1;
            const hit = highlightRange && highlightRange.start <= last && highlightRange.end >= first;
            return (
              <LineBlock
                key={first}
                first={first}
                lines={block}
                tokens={tokenBlocks?.[i]}
                from={hit ? highlightRange.start : null}
                to={hit ? highlightRange.end : null}
                onLineClick={handleLineClick}
              />
            );
          })}
        </div>
      </div>
    </div>
  );
};
