import React, { useState } from "react";
import {
  FileCode,
  GitFork,
  ShieldCheck,
  ShieldAlert,
  MessageSquare,
} from "lucide-react";
import { useNavigate } from "react-router";
import { ImpactPanel } from "./ImpactPanel";

interface FileInfoHeaderProps {
  repoId: string;
  path: string;
  language: string;
  loc: number;
  sizeBytes: number;
  redactionCount: number;
  imports: string[];
  onSelectFile: (path: string) => void;
}

export const FileInfoHeader: React.FC<FileInfoHeaderProps> = ({
  repoId,
  path,
  language,
  loc,
  sizeBytes,
  redactionCount,
  imports,
  onSelectFile,
}) => {
  const navigate = useNavigate();
  const [showImpact, setShowImpact] = useState(false);

  const handleAskAboutFile = () => {
    navigate(`/app/repos/${repoId}/chat?file=${encodeURIComponent(path)}`);
  };

  return (
    <div className="flex flex-col gap-2 p-3 bg-white border-b border-zinc-200 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <FileCode className="size-4 shrink-0 text-emerald-700" />
          <h2 className="min-w-0 break-all font-mono text-sm font-semibold text-zinc-900">{path}</h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            aria-expanded={showImpact}
            onClick={() => setShowImpact(!showImpact)}
            className={`flex items-center gap-1.5 px-3 py-1 border rounded text-xs transition-colors font-medium cursor-pointer shadow-xs ${
              showImpact
                ? "border-zinc-950 bg-zinc-950 text-white"
                : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-100"
            }`}
          >
            <GitFork className="size-3.5" />
            <span>What breaks if this changes?</span>
          </button>
          <button
            onClick={handleAskAboutFile}
            className="flex items-center gap-1.5 px-3 py-1 bg-emerald-700 hover:bg-emerald-800 text-white rounded text-xs transition-colors font-medium cursor-pointer shadow-xs"
          >
            <MessageSquare className="size-3.5" />
            <span>Ask about this file</span>
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-500">
        <span className="px-2 py-0.5 bg-zinc-100 border border-zinc-200 rounded text-zinc-700 capitalize text-[11px]">
          {language}
        </span>
        <span>·</span>
        <span className="tabular-nums">{loc.toLocaleString()} lines</span>
        <span>·</span>
        <span className="tabular-nums">{(sizeBytes / 1024).toFixed(1)} KB</span>

        <span>·</span>
        {redactionCount > 0 ? (
          <span className="flex items-center gap-1 px-2 py-0.5 bg-amber-50 text-amber-700 border border-amber-200 rounded text-[11px] tabular-nums">
            <ShieldAlert className="size-3 text-amber-700" />
            <span title="Passwords, keys and tokens found in this file are hidden before anyone sees them">{redactionCount} secret{redactionCount === 1 ? "" : "s"} hidden</span>
          </span>
        ) : (
          <span className="flex items-center gap-1 text-[11px] text-zinc-500">
            <ShieldCheck className="size-3 text-green-700" />
            <span>No secrets found</span>
          </span>
        )}

        {imports.length > 0 && (
          <div className="hidden items-center gap-1 ml-auto overflow-hidden max-w-[40%] lg:flex">
            <span className="text-zinc-500 text-[11px] shrink-0">Uses:</span>
            <div className="flex items-center gap-1 overflow-x-auto custom-scrollbar">
              {imports.slice(0, 5).map((imp) => (
                <span
                  key={imp}
                  className="px-1.5 py-0.2 bg-zinc-100 border border-zinc-200 text-zinc-600 rounded text-[11px] font-mono shrink-0"
                >
                  {imp}
                </span>
              ))}
              {imports.length > 5 && (
                <span className="text-[11px] text-zinc-500 shrink-0">
                  +{imports.length - 5} more
                </span>
              )}
            </div>
          </div>
        )}
      </div>

      {showImpact && <ImpactPanel repoId={repoId} path={path} onSelectFile={onSelectFile} />}
    </div>
  );
};
