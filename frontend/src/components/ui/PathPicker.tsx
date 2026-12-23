import React, { useId, useMemo, useState } from "react";
import { X } from "lucide-react";
import { useRepoFiles } from "../../api/repoFiles";

/** Folders (ending in "/") and files whose path contains the text, best matches first. */
export function matchPaths(files: string[], text: string, withFolders: boolean, limit = 8): string[] {
  const wanted = text.trim().toLowerCase();
  if (!wanted) return [];
  const folders = new Set<string>();
  if (withFolders) {
    for (const f of files) {
      for (let i = f.indexOf("/"); i !== -1; i = f.indexOf("/", i + 1)) folders.add(f.slice(0, i + 1));
    }
  }
  const nameStarts = (p: string) => p.replace(/\/$/, "").split("/").pop()!.toLowerCase().startsWith(wanted);
  return [...folders, ...files]
    .filter((p) => p.toLowerCase().includes(wanted))
    .sort((a, b) => Number(nameStarts(b)) - Number(nameStarts(a)) || a.length - b.length)
    .slice(0, limit);
}

interface PathPickerProps {
  repoId: string;
  value: string[];
  onChange: (paths: string[]) => void;
  max: number;
  folders?: boolean;
  label: string;
}

/** Pick files (and folders) of a repository: type a part of the name, click a match. */
export const PathPicker: React.FC<PathPickerProps> = ({ repoId, value, onChange, max, folders = false, label }) => {
  const id = useId();
  const [text, setText] = useState("");
  const { data, isLoading, isError } = useRepoFiles(repoId);
  const files = useMemo(() => (data ?? []).map((f) => String(f.path)), [data]);
  const matches = useMemo(
    () => matchPaths(files, text, folders).filter((p) => !value.includes(p)),
    [files, text, folders, value],
  );
  const add = (path: string) => {
    onChange([...value, path]);
    setText("");
  };

  return (
    <div className="space-y-1.5 text-xs">
      <label htmlFor={id} className="block text-zinc-600">
        {label}
      </label>
      {value.length > 0 && (
        <ul className="flex flex-wrap gap-1.5">
          {value.map((p) => (
            <li key={p} className="flex max-w-full items-center gap-1 rounded border border-zinc-300 bg-white py-0.5 pl-1.5 pr-0.5 font-mono text-[11px] text-zinc-800">
              <span className="truncate">{p}</span>
              <button
                type="button"
                aria-label={`Remove ${p}`}
                onClick={() => onChange(value.filter((v) => v !== p))}
                className="cursor-pointer rounded p-0.5 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900"
              >
                <X className="size-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {value.length < max && (
        <input
          id={id}
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              if (matches[0]) add(matches[0]);
            }
          }}
          placeholder={isLoading ? "Loading files…" : "Type a part of the name"}
          autoComplete="off"
          className="w-full rounded-md border border-zinc-200 bg-white px-2 py-1.5 text-xs text-zinc-900 placeholder-zinc-500 focus:border-emerald-500 focus:outline-none"
        />
      )}
      {text.trim() && (
        <ul className="max-h-40 overflow-y-auto rounded-md border border-zinc-200 bg-white">
          {matches.map((p) => (
            <li key={p}>
              <button
                type="button"
                onClick={() => add(p)}
                className="w-full cursor-pointer truncate px-2 py-1 text-left font-mono text-[11px] text-zinc-800 hover:bg-zinc-100"
              >
                {p}
              </button>
            </li>
          ))}
          {matches.length === 0 && (
            <li className="px-2 py-1 text-zinc-500">
              {isError ? "The files could not be loaded." : "No file with this name."}
            </li>
          )}
        </ul>
      )}
    </div>
  );
};
