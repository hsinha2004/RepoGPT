import React, { useEffect, useState, useMemo } from "react";
import { useParams, useNavigate, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "../../api/client";
import { useRepoFiles } from "../../api/repoFiles";
import { FileTree, TreeFileItem } from "./FileTree";
import { CodeViewer } from "./CodeViewer";
import { SymbolOutline, SymbolItem } from "./SymbolOutline";
import { FileInfoHeader } from "./FileInfoHeader";
import { Loader2, FileCode, AlertCircle, ArrowLeft } from "lucide-react";

export const ExplorerPage: React.FC = () => {
  const { repoId } = useParams<{ repoId: string }>();
  const navigate = useNavigate();
  const location = useLocation();

  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [selectedSymbol, setSelectedSymbol] = useState<string | null>(null);
  const [highlightRange, setHighlightRange] = useState<{ start: number; end: number } | null>(
    null
  );

  // Parse deep link hash e.g. #L10-L40 or #L15
  useEffect(() => {
    const hash = location.hash;
    if (hash && hash.startsWith("#L")) {
      const match = hash.slice(2).match(/^(\d+)(?:-L?(\d+))?$/);
      if (match) {
        const start = parseInt(match[1], 10);
        const end = match[2] ? parseInt(match[2], 10) : start;
        setHighlightRange({ start, end });
      }
    }
  }, [location.hash]);

  // Query parameter support: ?file=...
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const fileParam = params.get("file");
    if (fileParam && fileParam !== selectedPath) {
      setSelectedPath(fileParam);
    }
  }, [location.search, selectedPath]);

  // 1. Fetch Files list
  const {
    data: filesData,
    isLoading: filesLoading,
    error: filesError,
  } = useRepoFiles(repoId);

  // 2. Fetch Skipped Files list
  const { data: skippedData } = useQuery({
    queryKey: ["repo-skipped-files", repoId],
    queryFn: async () => {
      if (!repoId) return [];
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/skipped-files", {
        params: { path: { repo_id: repoId } },
      });
      if (res.error) return [];
      return res.data as unknown as { path: string; reason: string }[];
    },
    enabled: Boolean(repoId),
  });

  const treeFiles = useMemo<TreeFileItem[]>(() => {
    if (!filesData) return [];
    return filesData.map((f) => ({
      id: f.id,
      path: f.path,
      language: f.language,
      loc: f.loc,
      kind: f.kind,
      isSkipped: false,
    }));
  }, [filesData]);

  const treeSkipped = useMemo<TreeFileItem[]>(() => {
    if (!skippedData) return [];
    return skippedData.map((s) => ({
      path: s.path,
      isSkipped: true,
      skipReason: s.reason,
    }));
  }, [skippedData]);

  // Set default selected file if none selected
  useEffect(() => {
    if (!selectedPath && treeFiles.length > 0) {
      // Pick first non-empty file or README if present
      const readme = treeFiles.find((f) => f.path.toLowerCase().includes("readme"));
      setSelectedPath(readme ? readme.path : treeFiles[0].path);
    }
  }, [selectedPath, treeFiles]);

  // 3. Fetch File Detail
  const { data: fileDetail, isLoading: detailLoading, isError: detailFailed } = useQuery({
    queryKey: ["file-detail", repoId, selectedPath],
    queryFn: async () => {
      if (!repoId || !selectedPath) return null;
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/files/{file_path}", {
        params: {
          path: {
            repo_id: repoId,
            file_path: selectedPath,
          },
        },
      });
      if (res.error) throw new Error("Failed to load file details");
      return res.data;
    },
    enabled: Boolean(repoId && selectedPath),
  });

  // Phones show one pane at a time.
  const [showTree, setShowTree] = useState(false);

  const handleSelectFile = (path: string) => {
    setShowTree(false);
    setSelectedPath(path);
    setSelectedSymbol(null);
    setHighlightRange(null);
    navigate(`/app/repos/${repoId}/explorer?file=${encodeURIComponent(path)}`, {
      replace: true,
    });
  };

  const handleSelectSymbol = (symbol: SymbolItem) => {
    setSelectedSymbol(symbol.qualified_name);
    setHighlightRange({ start: symbol.start_line, end: symbol.end_line });
    const rangeHash =
      symbol.start_line === symbol.end_line
        ? `#L${symbol.start_line}`
        : `#L${symbol.start_line}-L${symbol.end_line}`;
    window.history.replaceState(null, "", rangeHash);
  };

  const handleAskAboutSelection = (start: number, end: number) => {
    if (!repoId || !selectedPath) return;
    navigate(
      `/app/repos/${repoId}/chat?file=${encodeURIComponent(
        selectedPath
      )}&lines=${start}-${end}`
    );
  };

  if (filesLoading) {
    return (
      <div className="flex flex-1 min-h-0 items-center justify-center">
        <div className="flex flex-col items-center gap-3 text-zinc-500">
          <Loader2 className="size-6 animate-spin text-emerald-700" />
          <span className="text-sm">Loading files…</span>
        </div>
      </div>
    );
  }

  if (filesError) {
    return (
      <div className="flex flex-1 min-h-0 items-center justify-center p-6">
        <div role="alert" className="flex items-center gap-2 p-4 bg-rose-50 border border-rose-200 text-rose-700 rounded text-sm text-pretty shadow-xs">
          <AlertCircle className="size-5 text-rose-700 shrink-0" />
          <span>Could not load the files. If the repository is still importing, wait for it to finish and reload.</span>
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 min-h-0 flex overflow-hidden bg-white">
      {/* Left: File Tree Explorer (260px) */}
      <div className={`${showTree ? "block w-full max-md:animate-in-left" : "hidden"} h-full shrink-0 md:block md:w-64`}>
        <FileTree
          files={treeFiles}
          skippedFiles={treeSkipped}
          selectedPath={selectedPath}
          onSelectFile={handleSelectFile}
        />
      </div>

      {/* Center: File Info Header & Code Viewer */}
      <div className={`${showTree ? "hidden md:flex" : "flex"} flex-1 flex-col h-full min-w-0`}>
        <button
          type="button"
          onClick={() => setShowTree(true)}
          className="shrink-0 border-b border-zinc-200 bg-zinc-50 px-3 py-2 text-left text-xs font-medium text-emerald-800 md:hidden"
        >
          <ArrowLeft aria-hidden="true" className="mr-1 inline size-3.5" />
          All files
        </button>
        {selectedPath && fileDetail ? (
          <>
            <FileInfoHeader
              repoId={repoId || ""}
              path={fileDetail.path}
              language={fileDetail.language}
              loc={fileDetail.loc}
              sizeBytes={fileDetail.size_bytes}
              redactionCount={fileDetail.redaction_count}
              imports={fileDetail.imports || []}
              onSelectFile={handleSelectFile}
            />
            <div className="flex-1 min-h-0">
              <CodeViewer
                path={fileDetail.path}
                content={fileDetail.content}
                language={fileDetail.language}
                highlightRange={highlightRange}
                onSelectRange={setHighlightRange}
                onAskAboutSelection={handleAskAboutSelection}
              />
            </div>
          </>
        ) : detailLoading ? (
          <div className="flex-1 flex items-center justify-center">
            <Loader2 className="size-6 animate-spin text-emerald-700" />
          </div>
        ) : detailFailed ? (
          <p role="alert" className="flex-1 p-6 text-sm text-red-700 text-pretty">
            Could not open {selectedPath}. It may have been removed or skipped when the code was read.
          </p>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-zinc-500 gap-2">
            <FileCode className="size-8 text-zinc-500" />
            <p className="text-xs text-pretty">Pick a file on the left to read it.</p>
          </div>
        )}
      </div>

      {/* Right: Symbol Outline (240px) */}
      {fileDetail && fileDetail.symbols && fileDetail.symbols.length > 0 && (
        <div className="w-64 shrink-0 h-full hidden lg:block">
          <SymbolOutline
            symbols={fileDetail.symbols}
            selectedSymbol={selectedSymbol}
            onSelectSymbol={handleSelectSymbol}
          />
        </div>
      )}
    </div>
  );
};
