import React, { useState, useEffect, useMemo, useCallback, useRef } from "react";
import { useParams, Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ReactFlow,
  MiniMap,
  Controls,
  Background,
  useNodesState,
  useEdgesState,
  Node,
  Edge,
  MarkerType,
  Handle,
  Position,
  BackgroundVariant,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useThemeStore } from "../../stores/themeStore";
import { layoutGraph } from "./elkLayout";
import {
  describeFile,
  edgeLabel,
  listNames,
  neighbourhood,
  summarise,
  type Link as Connection,
} from "./connections";
import { apiClient } from "../../api/client";
import {
  Search,
  Eye,
  ArrowRight,
  MessageSquare,
  FileCode,
  AlertTriangle,
  RefreshCw,
  X,
  Sliders,
} from "lucide-react";

interface GraphNodeData {
  id: string;
  label: string;
  pagerank: number;
  fan_in: number;
  fan_out: number;
  is_external: boolean;
  in_cycle: boolean;
  top_dir?: string;
  top_directory?: string;
  loc?: number;
  language?: string;
  isSelected?: boolean;
  /** Linked to the selected file: "in" uses it, "out" is used by it, "both" for a loop. */
  highlight?: "in" | "out" | "both";
  /** Another file is selected and this one is not linked to it. */
  dimmed?: boolean;
  /** Every node has the same importance (folder view), so the number says nothing. */
  hideRank?: boolean;
  /** Importance as a share of the most important file (0..1), drawn as halftone density. */
  rankShare?: number;
}

interface GraphEdgeData {
  source: string;
  target: string;
  type: string;
  heuristic: boolean;
  symbol?: string | null;
  symbols?: string[];
  in_cycle?: boolean;
}

const INSPECTOR_MIN = 320;
const INSPECTOR_DEFAULT = 384;
const INSPECTOR_WIDTH_KEY = "repogpt.graphInspectorWidth";

const HIGHLIGHT_TAG ={ in: "uses it", out: "used by it", both: "uses it · used by it" } as const;

interface GraphApiResponse {
  level: "file" | "directory";
  node_count?: number;
  edge_count?: number;
  total_nodes?: number;
  total_edges?: number;
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
  cycles: string[][];
  orphans?: string[];
  orphan_count?: number;
}

const DIR_COLORS: Record<string, { bg: string; border: string; text: string; dot: string }> = {
  // Folder groups read as ink weights, not hues (one-accent palette): solid, light, dashed.
  backend: { bg: "bg-white", border: "border-zinc-950", text: "text-zinc-950", dot: "bg-zinc-950" },
  app: { bg: "bg-white", border: "border-zinc-950", text: "text-zinc-950", dot: "bg-zinc-950" },
  services: { bg: "bg-white", border: "border-zinc-950", text: "text-zinc-950", dot: "bg-zinc-950" },
  models: { bg: "bg-white", border: "border-zinc-950", text: "text-zinc-950", dot: "bg-zinc-950" },
  frontend: { bg: "bg-zinc-100", border: "border-zinc-500", text: "text-zinc-800", dot: "bg-zinc-500" },
  api: { bg: "bg-zinc-100", border: "border-zinc-500", text: "text-zinc-800", dot: "bg-zinc-500" },
  tests: { bg: "bg-zinc-100", border: "border-zinc-500", text: "text-zinc-800", dot: "bg-zinc-500" },
  src: { bg: "bg-zinc-100", border: "border-zinc-500", text: "text-zinc-800", dot: "bg-zinc-500" },
  db: { bg: "bg-white", border: "border-dashed border-zinc-950", text: "text-zinc-950", dot: "bg-zinc-700" },
  default: { bg: "bg-white", border: "border-zinc-300", text: "text-zinc-800", dot: "bg-zinc-400" },
  external: { bg: "bg-zinc-50", border: "border-dashed border-zinc-400", text: "text-zinc-600", dot: "bg-zinc-400" },
};

function getDirColor(topDir?: string | null, isExternal?: boolean) {
  if (isExternal) return DIR_COLORS.external;
  const key = (topDir || "").toLowerCase();
  return DIR_COLORS[key] || DIR_COLORS.default;
}

// Custom Node Component
const CustomGraphNode: React.FC<{ data: GraphNodeData }> = ({ data }) => {
  const dirName = data.top_directory || data.top_dir || "root";
  const label = data.label === "<root>" ? "Top-level files" : data.label;
  const colors = getDirColor(dirName, data.is_external);

  return (
    <div
      className={`relative px-3 py-2 border transition-[opacity,box-shadow] duration-200 min-w-[200px] max-w-[280px] ${
        colors.bg
      } ${colors.border} ${
        data.isSelected
          ? "ring-2 ring-emerald-700 border-transparent shadow-[0_0_24px_var(--color-emerald-400)]"
          : data.highlight
            ? "ring-2 ring-emerald-500 shadow-[0_0_16px_var(--color-emerald-300)]"
            : data.in_cycle
              ? "ring-2 ring-rose-500"
              : ""
      } ${data.dimmed ? "opacity-30" : ""}`}
    >
      {data.highlight && (
        <span className="absolute -top-2.5 right-2 px-1.5 rounded bg-emerald-700 text-white text-[10px] font-semibold leading-4">
          {HIGHLIGHT_TAG[data.highlight]}
        </span>
      )}
      <Handle
        type="target"
        position={Position.Left}
        className="!size-2 !bg-zinc-950 !border-none"
      />

      <div className="flex items-center justify-between gap-1.5 mb-1">
        <div className="flex items-center gap-1.5 min-w-0">
          <span className={`size-2 rounded-full shrink-0 ${colors.dot}`} />
          <span className="text-xs font-medium text-zinc-500 truncate">
            {data.is_external ? "External" : dirName === "<root>" ? "top level" : dirName}
          </span>
        </div>

        {data.in_cycle && (
          <span
            title="This file is part of a loop of files that import each other"
            className="px-1.5 py-0.5 rounded text-xs font-bold bg-rose-50 text-rose-700 border border-rose-200"
          >
            Loop
          </span>
        )}
      </div>

      <div className="font-mono text-xs font-semibold text-zinc-900 truncate" title={data.id}>
        {label}
      </div>

      <div className="flex items-center justify-between mt-2 pt-1.5 border-t border-zinc-200 text-[11px] font-mono text-zinc-600 tabular-nums">
        <div className="flex items-center gap-2">
          <span title={`Used by ${data.fan_in} file${data.fan_in === 1 ? "" : "s"}`}>↓{data.fan_in}</span>
          <span title={`Uses ${data.fan_out} file${data.fan_out === 1 ? "" : "s"}`}>↑{data.fan_out}</span>
        </div>
        {!data.hideRank && (
          <span
            className="flex items-center gap-1.5 text-zinc-950 font-semibold"
            title="Importance: how much of the code depends on this file, directly or indirectly (PageRank)"
          >
            <span className="halftone-track inline-block h-2 w-12" aria-hidden="true">
              <span className="halftone-fill block" style={{ "--value": data.rankShare ?? 0 } as React.CSSProperties} />
            </span>
            {(data.pagerank * 100).toFixed(1)}%
          </span>
        )}
      </div>

      <Handle
        type="source"
        position={Position.Right}
        className="!size-2 !bg-zinc-950 !border-none"
      />
    </div>
  );
};

/** One side of the inspector: each linked file, and how it is linked (import, calls, HTTP). */
const ConnectionList: React.FC<{
  title: string;
  icon: React.ReactNode;
  links: Connection[];
  empty: string;
  onPick: (id: string) => void;
}> = ({ title, icon, links, empty, onPick }) => (
  <div>
    <span className="text-xs font-semibold text-zinc-900 mb-2 flex items-center gap-1.5">
      {icon}
      <span className="tabular-nums">
        {title} ({links.length})
      </span>
    </span>
    {links.length === 0 ? (
      <p className="text-[11px] text-zinc-500">{empty}</p>
    ) : (
      <div className="space-y-1">
        {links.map((l) => (
          <button
            key={l.file}
            onClick={() => onPick(l.file)}
            className="w-full text-left p-1.5 rounded bg-white border border-zinc-200 hover:border-emerald-400 text-xs cursor-pointer shadow-xs"
          >
            <span className="flex items-center justify-between gap-1">
              <span className="font-mono text-zinc-800 truncate" title={l.file}>
                {l.file}
              </span>
              <span className="flex gap-1 shrink-0">
                {l.imports && <span className="text-[10px] text-zinc-600">import</span>}
                {l.calls.length > 0 && <span className="text-[10px] font-bold text-zinc-700">Call</span>}
                {l.http.length > 0 && <span className="text-[10px] font-bold text-emerald-700">HTTP</span>}
              </span>
            </span>
            {(l.calls.length > 0 || l.http.length > 0) && (
              <span className="block mt-0.5 font-mono text-[11px] text-zinc-500 truncate">
                {listNames([...l.http, ...l.calls], 4)}
              </span>
            )}
          </button>
        ))}
      </div>
    )}
  </div>
);

const nodeTypes = {
  custom: CustomGraphNode,
};

export const GraphPage: React.FC = () => {
  const { repoId } = useParams<{ repoId: string }>();
  const navigate = useNavigate();
  const theme = useThemeStore((s) => s.theme);

  // Filter & Query States
  const [level, setLevel] = useState<"file" | "directory">("file");
  const [depth, setDepth] = useState<number>(3);
  const [focus, setFocus] = useState<string>("");
  const [includeExternal, setIncludeExternal] = useState<boolean>(false);
  const [includeCalls, setIncludeCalls] = useState<boolean>(true);
  // Files nothing imports and that import nothing (README, Dockerfile...) push the real map off screen.
  const [hideUnconnected, setHideUnconnected] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>("");

  // Selection & Inspector
  const [selectedNode, setSelectedNode] = useState<GraphNodeData | null>(null);

  // React Flow State
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [isLayouting, setIsLayouting] = useState<boolean>(false);

  // Fetch Graph API
  const { data: graphData, isLoading, refetch } = useQuery<GraphApiResponse>({
    queryKey: [
      "repo-graph",
      repoId,
      level,
      depth,
      focus,
      includeExternal,
      includeCalls,
    ],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/graph", {
        params: {
          path: { repo_id: repoId! },
          query: {
            level,
            depth: depth || undefined,
            focus: focus || undefined,
            hops: 1,
            include_external: includeExternal,
            include_calls: includeCalls,
          },
        },
      });
      if (res.error) throw new Error("Failed to load graph");
      return res.data as unknown as GraphApiResponse;
    },
    enabled: !!repoId,
  });

  // Layout Computation with ELK
  useEffect(() => {
    if (!graphData) return;

    let isMounted = true;
    const rawNodes = graphData.nodes || [];
    const rawEdges = graphData.edges || [];

    // Filter by search query if set
    const q = searchQuery.toLowerCase();
    const filteredNodes = rawNodes.filter(
      (n) =>
        (!q || n.id.toLowerCase().includes(q) || n.label.toLowerCase().includes(q)) &&
        // A searched-for file stays visible even when it has no connections.
        (!hideUnconnected || level !== "file" || q || n.fan_in > 0 || n.fan_out > 0)
    );
    const ranks = filteredNodes.map((n) => n.pagerank);
    const hideRank = ranks.length > 1 && Math.max(...ranks) - Math.min(...ranks) < 1e-6;
    const maxRank = Math.max(0, ...ranks);

    if (filteredNodes.length === 0) {
      setNodes([]);
      setEdges([]);
      setIsLayouting(false);
      return;
    }

    setIsLayouting(true);

    const visibleNodeIds = new Set(filteredNodes.map((n) => n.id));

    const visibleEdges = rawEdges.filter(
      (e) => visibleNodeIds.has(e.source) && visibleNodeIds.has(e.target)
    );

    const elkChildren = filteredNodes.map((n) => ({
      id: n.id,
      width: 220,
      height: 76,
    }));

    const elkEdges = visibleEdges.map((e, idx) => ({
      id: `e-${e.source}-${e.target}-${idx}`,
      sources: [e.source],
      targets: [e.target],
    }));

    const elkGraph = {
      id: "root",
      layoutOptions: {
        "elk.algorithm": "layered",
        "elk.direction": "RIGHT",
        "elk.spacing.nodeNode": "50",
        "elk.layered.spacing.nodeNodeBetweenLayers": "80",
        "elk.edgeRouting": "SPLINES",
      },
      children: elkChildren,
      edges: elkEdges,
    };

    layoutGraph(elkGraph)
      .then((layouted) => {
        if (!isMounted) return;

        const posMap = new Map<string, { x: number; y: number }>();
        for (const child of layouted.children || []) {
          posMap.set(child.id, { x: child.x || 0, y: child.y || 0 });
        }

        const flowNodes: Node[] = filteredNodes.map((n) => ({
          id: n.id,
          type: "custom",
          position: posMap.get(n.id) || { x: 0, y: 0 },
          data: {
            ...n,
            hideRank,
            rankShare: maxRank > 0 ? n.pagerank / maxRank : 0,
          },
        }));

        const flowEdges: Edge[] = visibleEdges.map((e, idx) => {
          const isCall = e.heuristic;
          const inCycle = e.in_cycle;

          return {
            id: `e-${e.source}-${e.target}-${idx}`,
            source: e.source,
            target: e.target,
            animated: inCycle,
            style: {
              stroke: inCycle ? "var(--color-red-600)" : isCall ? "var(--color-emerald-700)" : "var(--color-zinc-400)",
              strokeWidth: inCycle ? 2.5 : isCall ? 1.5 : 2,
              strokeDasharray: isCall ? "4 4" : undefined,
              opacity: 0.8,
            },
            markerEnd: {
              type: MarkerType.ArrowClosed,
              width: 14,
              height: 14,
              color: inCycle ? "var(--color-red-600)" : isCall ? "var(--color-emerald-700)" : "var(--color-zinc-400)",
            },
            data: e as unknown as Record<string, unknown>,
          };
        });

        setNodes(flowNodes);
        setEdges(flowEdges);
        setIsLayouting(false);
      })
      .catch((err) => {
        console.error("ELK Layout error:", err);
        // Fallback: simple grid positioning
        const flowNodes: Node[] = filteredNodes.map((n, idx) => ({
          id: n.id,
          type: "custom",
          position: { x: (idx % 6) * 260, y: Math.floor(idx / 6) * 120 },
          data: {
            ...n,
            hideRank,
            rankShare: maxRank > 0 ? n.pagerank / maxRank : 0,
          },
        }));
        setNodes(flowNodes);
        setIsLayouting(false);
      });

    return () => {
      isMounted = false;
    };
  }, [graphData, searchQuery, hideUnconnected, level]);

  // Handle Node Selection
  const onNodeClick = useCallback(
    (_: React.MouseEvent, node: Node) => {
      // The API's copy, not the drawn one (which carries highlight state).
      const raw = graphData?.nodes.find((n) => n.id === node.id);
      setSelectedNode(raw ?? (node.data as unknown as GraphNodeData));
    },
    [graphData]
  );

  useEffect(() => {
    if (!selectedNode) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelectedNode(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedNode]);

  const selectFile = useCallback(
    (id: string) => {
      const n = graphData?.nodes.find((item) => item.id === id);
      if (n) setSelectedNode(n);
    },
    [graphData]
  );

  // What the selected file is linked to, for the glow and the inspector.
  const nb = useMemo(
    () => (selectedNode && graphData?.edges ? neighbourhood(graphData.edges, selectedNode.id) : null),
    [selectedNode, graphData]
  );
  const summary = useMemo(
    () => (selectedNode && nb ? summarise(selectedNode, nb) : ""),
    [selectedNode, nb]
  );

  // The file's own functions and docstrings, for the longer summary. Same query (and cache)
  // as the Files page; folders and outside libraries have no file to read.
  const detailPath = selectedNode && level === "file" && !selectedNode.is_external ? selectedNode.id : null;
  const { data: fileDetail, isLoading: detailLoading } = useQuery({
    queryKey: ["file-detail", repoId, detailPath],
    queryFn: async () => {
      if (!repoId || !detailPath) return null;
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/files/{file_path}", {
        params: { path: { repo_id: repoId, file_path: detailPath } },
      });
      if (res.error) throw new Error("Failed to load file details");
      return res.data;
    },
    enabled: Boolean(repoId && detailPath),
    staleTime: 5 * 60_000,
  });

  const description = useMemo(() => {
    if (!selectedNode || !nb || !fileDetail || fileDetail.path !== selectedNode.id) return null;
    const ranked = (graphData?.nodes ?? [])
      .filter((n) => !n.is_external)
      .sort((a, b) => b.pagerank - a.pagerank);
    const position = ranked.findIndex((n) => n.id === selectedNode.id) + 1;
    return describeFile(
      selectedNode.id,
      fileDetail,
      nb,
      position > 0 ? { position, total: ranked.length } : undefined
    );
  }, [selectedNode, nb, fileDetail, graphData]);

  // The inspector's width; drag its left edge (or use the arrow keys on it) to resize.
  const drawerRef = useRef<HTMLDivElement>(null);
  const [drawerWidth, setDrawerWidth] = useState<number>(() => {
    const saved = Number(localStorage.getItem(INSPECTOR_WIDTH_KEY));
    return saved >= INSPECTOR_MIN ? saved : INSPECTOR_DEFAULT;
  });
  const clampWidth = useCallback((w: number) => {
    const room = (drawerRef.current?.parentElement?.clientWidth ?? window.innerWidth) - 64;
    return Math.round(Math.min(Math.max(w, INSPECTOR_MIN), Math.max(INSPECTOR_MIN, room)));
  }, []);
  const resizeTo = useCallback(
    (w: number, save: boolean) => {
      const next = clampWidth(w);
      setDrawerWidth(next);
      if (save) localStorage.setItem(INSPECTOR_WIDTH_KEY, String(next));
    },
    [clampWidth]
  );
  const onResizePointer = (e: React.PointerEvent<HTMLDivElement>) => {
    const right = drawerRef.current?.getBoundingClientRect().right;
    if (right === undefined) return;
    if (e.type === "pointerdown") e.currentTarget.setPointerCapture(e.pointerId);
    else if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    resizeTo(right - e.clientX, e.type === "pointerup");
  };
  const onResizeKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const step = e.shiftKey ? 96 : 24;
    if (e.key === "ArrowLeft") resizeTo(drawerWidth + step, true);
    else if (e.key === "ArrowRight") resizeTo(drawerWidth - step, true);
    else if (e.key === "Home") resizeTo(INSPECTOR_DEFAULT, true);
    else return;
    e.preventDefault();
  };

  // Highlighting is derived from the laid-out graph, so a click never re-runs the layout.
  const displayNodes = useMemo(() => {
    const usesIt = new Set(nb?.incoming.map((l) => l.file));
    const usedByIt = new Set(nb?.outgoing.map((l) => l.file));
    return nodes.map((n) => {
      const isSelected = n.id === selectedNode?.id;
      const inn = usesIt.has(n.id);
      const out = usedByIt.has(n.id);
      const highlight = isSelected ? undefined : inn && out ? "both" : inn ? "in" : out ? "out" : undefined;
      return {
        ...n,
        data: { ...n.data, isSelected, highlight, dimmed: !!selectedNode && !isSelected && !highlight },
      };
    });
  }, [nodes, nb, selectedNode]);

  const displayEdges = useMemo(() => {
    if (!selectedNode) return edges;
    return edges.map((edge) => {
      const linked = edge.source === selectedNode.id || edge.target === selectedNode.id;
      if (!linked) return { ...edge, animated: false, style: { ...edge.style, opacity: 0.1 } };
      return {
        ...edge,
        animated: true,
        zIndex: 1,
        label: edgeLabel(edge.data as unknown as GraphEdgeData),
        labelStyle: { fill: "var(--color-zinc-900)", fontSize: 11, fontFamily: "var(--font-mono)" },
        labelBgStyle: { fill: "var(--color-white)", stroke: "var(--color-emerald-500)" },
        labelBgPadding: [4, 2] as [number, number],
        labelBgBorderRadius: 3,
        style: { ...edge.style, stroke: "var(--color-emerald-600)", strokeWidth: 2.5, opacity: 1 },
        markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color: "var(--color-emerald-600)" },
      };
    });
  }, [edges, selectedNode]);

  return (
    <div className="flex flex-col flex-1 min-h-0 relative overflow-hidden bg-zinc-50">
      {/* Top Controls Toolbar */}
      <div className="px-6 py-3 border-b border-zinc-200 bg-white z-20 flex flex-wrap items-center justify-between gap-4 shadow-xs">
        {/* Left: View Level & Search */}
        <div className="flex items-center gap-3">
          <div className="flex items-center p-0.5 rounded-lg bg-zinc-100 border border-zinc-200">
            <button
              onClick={() => setLevel("file")}
              className={`px-3 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                level === "file"
                  ? "bg-white text-zinc-900 shadow-xs"
                  : "text-zinc-600 hover:text-zinc-900"
              }`}
            >
              Files
            </button>
            <button
              onClick={() => setLevel("directory")}
              className={`px-3 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                level === "directory"
                  ? "bg-white text-zinc-900 shadow-xs"
                  : "text-zinc-600 hover:text-zinc-900"
              }`}
            >
              Folders
            </button>
          </div>

          {/* Search within graph */}
          <div className="relative">
            <Search className="size-3.5 text-zinc-500 absolute left-3 top-2.5" />
            <input aria-label="Find a file in the graph"
              type="text"
              placeholder="Find a file…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-8 pr-3 py-1 text-xs bg-white border border-zinc-200 rounded-lg text-zinc-900 placeholder-zinc-500 focus:outline-none focus:border-emerald-500 w-48 shadow-xs"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery("")}
                aria-label="Clear search"
                className="absolute right-2.5 top-2 text-zinc-500 hover:text-zinc-700 cursor-pointer"
              >
                <X className="size-3" />
              </button>
            )}
          </div>
        </div>

        {/* Center: Graph Stats */}
        <div className="flex items-center gap-4 text-xs text-zinc-600 tabular-nums">
          <div className="flex items-center gap-1.5">
            <span className="size-2 rounded-full bg-emerald-700" />
            <span>
              {graphData?.total_nodes ?? graphData?.node_count ?? graphData?.nodes?.length ?? 0}{" "}
              files
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="size-2 rounded-full bg-zinc-400" />
            <span>
              {graphData?.total_edges ?? graphData?.edge_count ?? graphData?.edges?.length ?? 0}{" "}
              imports
            </span>
          </div>
          {graphData?.cycles && graphData.cycles.length > 0 && (
            <div className="flex items-center gap-1.5 text-rose-700 font-semibold">
              <AlertTriangle className="size-3.5" />
              <span>{graphData.cycles.length} import loops</span>
            </div>
          )}
        </div>

        {/* Right: Toggles & Depth */}
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-1.5 text-xs text-zinc-600 cursor-pointer">
            <input
              type="checkbox"
              checked={includeCalls}
              onChange={(e) => setIncludeCalls(e.target.checked)}
              className="rounded bg-white border-zinc-300 text-emerald-700 focus:ring-0"
            />
            <span title="Also show likely function calls between files (guessed from names, shown dashed)">Function calls</span>
          </label>

          {level === "file" && (
            <label className="flex items-center gap-1.5 text-xs text-zinc-600 cursor-pointer">
              <input
                type="checkbox"
                checked={hideUnconnected}
                onChange={(e) => setHideUnconnected(e.target.checked)}
                className="rounded bg-white border-zinc-300 text-emerald-700 focus:ring-0"
              />
              <span title="Hide files that nothing imports and that import nothing, such as README or Dockerfile">
                Hide unconnected files
              </span>
            </label>
          )}

          <label className="flex items-center gap-1.5 text-xs text-zinc-600 cursor-pointer">
            <input
              type="checkbox"
              checked={includeExternal}
              onChange={(e) => setIncludeExternal(e.target.checked)}
              className="rounded bg-white border-zinc-300 text-emerald-700 focus:ring-0"
            />
            <span title="Also show outside libraries such as fastapi or react">Libraries</span>
          </label>

          {/* Depth selector */}
          <div className="flex items-center gap-1.5 text-xs text-zinc-600">
            <Sliders className="size-3" />
            <span title="How many folder levels to show in the Folders view">Folder depth</span>
            <select id="graph-external-pkgs"
              value={depth}
              onChange={(e) => setDepth(Number(e.target.value))}
              className="bg-white border border-zinc-200 rounded px-2 py-0.5 text-xs text-zinc-800 focus:outline-none shadow-xs cursor-pointer"
            >
              <option value={1}>1</option>
              <option value={2}>2</option>
              <option value={3}>3</option>
              <option value={4}>4</option>
              <option value={5}>5</option>
            </select>
          </div>

          {focus && (
            <button
              onClick={() => setFocus("")}
              className="flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-white text-zinc-800 border border-zinc-300 hover:bg-emerald-100 transition-colors cursor-pointer"
            >
              <span>Showing: {focus.split("/").pop()}</span>
              <X className="size-3" />
            </button>
          )}

          <button
            onClick={() => refetch()}
            className="p-1.5 rounded-lg border border-zinc-200 bg-white text-zinc-600 hover:text-zinc-900 transition-colors cursor-pointer shadow-xs"
            title="Redraw the graph"
            aria-label="Redraw the graph"
          >
            <RefreshCw className={`size-3.5 ${isLoading || isLayouting ? "animate-spin text-emerald-700" : ""}`} />
          </button>
        </div>
      </div>
      <p className="px-6 py-2 border-b border-zinc-200 bg-white text-xs text-zinc-600 text-pretty">
        Each box is a file and each arrow means one file uses another (solid: import, dashed:
        function or HTTP call). ↓ is how many files use it, ↑ is how many it uses, and the % is
        its importance. Click a box to light up what it is connected to; Esc clears it.
      </p>

      {/* Main Canvas Area */}
      <div className="flex-1 relative w-full h-full">
        {isLoading || isLayouting ? (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-white">
            <RefreshCw className="size-8 text-emerald-700 animate-spin mb-3" />
            <p className="text-sm font-medium text-zinc-900 text-balance">Laying out the graph…</p>
            <p className="text-xs text-zinc-500 mt-1 text-pretty">Hierarchical dependency routing &amp; cycles</p>
          </div>
        ) : null}

        {!isLoading && !isLayouting && nodes.length === 0 && (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-zinc-50 text-center p-6">
            <div className="size-10 rounded-xl bg-white border border-zinc-200 flex items-center justify-center text-zinc-500 mb-3 shadow-xs">
              <FileCode className="size-5 text-emerald-700" />
            </div>
            <h3 className="text-sm font-semibold text-zinc-900 text-balance">No connections to show</h3>
            <p className="text-xs text-zinc-500 max-w-sm mt-1 text-pretty">
              {searchQuery
                ? `No file matches "${searchQuery}".`
                : "None of these files import each other. Untick \"Hide unconnected files\" to see them all, or tick \"Libraries\" to see the outside libraries they use."}
            </p>
          </div>
        )}

        <ReactFlow
          nodes={displayNodes}
          edges={displayEdges}
          nodeTypes={nodeTypes}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onNodeClick={onNodeClick}
          onPaneClick={() => setSelectedNode(null)}
          fitView
          colorMode={theme}
          attributionPosition="bottom-left"
          className="bg-zinc-50"
        >
          <Background color="var(--color-zinc-300)" gap={20} size={1} variant={BackgroundVariant.Dots} />
          <Controls className="!bg-white !border-zinc-200 !fill-zinc-700 shadow-xs" />
          {/* A small graph fits on screen; the minimap would only cover its corner (and the files there). */}
          {nodes.length > 40 && (
          <MiniMap
            nodeColor={(node) => {
              const data = node.data as unknown as GraphNodeData;
              if (data?.in_cycle) return "var(--color-red-600)";
              if (data?.is_external) return "var(--color-zinc-300)";
              return "var(--color-zinc-400)";
            }}
            className="!hidden md:!block !bg-white !border-zinc-200 !rounded-xl overflow-hidden shadow-xs"
          />
          )}
        </ReactFlow>

        {/* Side Inspector Drawer */}
        {selectedNode && (
          <div
            ref={drawerRef}
            style={{ "--inspector-w": `${drawerWidth}px` } as React.CSSProperties}
            className="absolute right-2 left-2 top-2 bottom-2 sm:left-auto sm:right-4 sm:top-4 sm:bottom-4 sm:w-(--inspector-w) sm:max-w-[calc(100%-2rem)] bg-white border border-zinc-200 rounded-xl shadow-overlay z-30 flex flex-col overflow-hidden animate-in-right"
          >
            <div
              role="separator"
              aria-orientation="vertical"
              aria-label="Resize file details (arrow keys; Home resets)"
              aria-valuenow={drawerWidth}
              aria-valuemin={INSPECTOR_MIN}
              tabIndex={0}
              title="Drag to resize; double-click to reset"
              onPointerDown={onResizePointer}
              onPointerMove={onResizePointer}
              onPointerUp={onResizePointer}
              onDoubleClick={() => resizeTo(INSPECTOR_DEFAULT, true)}
              onKeyDown={onResizeKey}
              className="group hidden sm:flex absolute inset-y-0 left-0 w-3 z-10 items-center justify-center cursor-col-resize touch-none focus-visible:outline-none"
            >
              <span className="h-12 w-1 rounded-full bg-zinc-300 group-hover:bg-emerald-500 group-focus-visible:bg-emerald-600 group-active:bg-emerald-600 transition-colors" />
            </div>
            {/* Drawer Header */}
            <div className="p-4 border-b border-zinc-200 flex items-start justify-between bg-zinc-50">
              <div className="min-w-0 pr-2">
                <div className="flex items-center gap-1.5 mb-1">
                  <span
                    className={`size-2 rounded-full ${
                      getDirColor(selectedNode.top_directory || selectedNode.top_dir, selectedNode.is_external).dot
                    }`}
                  />
                  <span className="text-xs font-medium text-zinc-500">
                    {selectedNode.is_external ? "External" : selectedNode.top_directory || selectedNode.top_dir || "root"}
                  </span>
                </div>
                <h3 className="font-mono text-sm font-bold text-zinc-900 truncate" title={selectedNode.id}>
                  {selectedNode.id}
                </h3>
              </div>
              <button
                onClick={() => setSelectedNode(null)}
                aria-label="Close file details"
                className="p-1 rounded-lg text-zinc-500 hover:text-zinc-700 hover:bg-zinc-200 transition-colors cursor-pointer"
              >
                <X className="size-4" />
              </button>
            </div>

            {/* Metrics Grid */}
            <div className="p-4 border-b border-zinc-200 grid grid-cols-3 gap-2 bg-zinc-50/50 text-center">
              <div className="p-2 rounded-lg bg-white border border-zinc-200 shadow-xs">
                <span className="text-[11px] text-zinc-500 block" title="PageRank">Importance</span>
                <span className="font-mono text-xs font-bold text-emerald-700 tabular-nums">
                  {(selectedNode.pagerank * 100).toFixed(2)}%
                </span>
              </div>
              <div className="p-2 rounded-lg bg-white border border-zinc-200 shadow-xs">
                <span className="text-[11px] text-zinc-500 block" title="Files that import or call this one">Used by</span>
                <span className="font-mono text-xs font-bold text-zinc-700 tabular-nums">
                  {nb?.incoming.length ?? selectedNode.fan_in}
                </span>
              </div>
              <div className="p-2 rounded-lg bg-white border border-zinc-200 shadow-xs">
                <span className="text-[11px] text-zinc-500 block" title="Files this one imports or calls">Uses</span>
                <span className="font-mono text-xs font-bold text-amber-700 tabular-nums">
                  {nb?.outgoing.length ?? selectedNode.fan_out}
                </span>
              </div>
            </div>

            {/* Cycle Warning */}
            {selectedNode.in_cycle && (
              <div role="alert" className="m-4 p-3 rounded-lg bg-rose-50 border border-rose-200 flex items-start gap-2.5 text-xs text-rose-700">
                <AlertTriangle className="size-4 shrink-0 mt-0.5" />
                <div>
                  <span className="font-semibold block">Part of an import loop</span>
                  <span className="text-[11px] text-rose-700 text-pretty">
                    This file and others import each other in a circle. That makes them hard to change or test separately.
                  </span>
                </div>
              </div>
            )}

            {/* Incoming & Outgoing Dependencies Lists */}
            <div className="flex-1 overflow-y-auto p-4 space-y-4">
              <section aria-label="Summary" aria-live="polite" className="space-y-2 text-xs leading-relaxed text-zinc-800 text-pretty">
                <h4 className="text-xs font-semibold text-zinc-900">Summary</h4>
                {description && <p>{description.overview}</p>}
                {summary && <p>{summary}</p>}
                {description?.usedElsewhere && <p>{description.usedElsewhere}</p>}
                {detailPath && detailLoading && <p className="text-zinc-500">Reading the file…</p>}
              </section>

              {description && description.inside.length > 0 && (
                <section aria-label="What's inside">
                  <h4 className="text-xs font-semibold text-zinc-900 mb-2">What&rsquo;s inside</h4>
                  <ul className="space-y-1.5">
                    {description.inside.map((item) => (
                      <li key={`${item.name}-${item.line}`} className="text-xs">
                        <span className="flex items-baseline gap-1.5 min-w-0">
                          <Link
                            to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(selectedNode.id)}`}
                            className="font-mono font-semibold text-zinc-900 hover:text-emerald-700 truncate"
                            title={`Open ${selectedNode.id} (line ${item.line})`}
                          >
                            {item.name}
                          </Link>
                          <span className="text-[10px] text-zinc-500 shrink-0">
                            {item.kind} · line {item.line}
                          </span>
                        </span>
                        {item.doc && <span className="block text-zinc-600 text-pretty">{item.doc}</span>}
                      </li>
                    ))}
                  </ul>
                  {description.insideMore > 0 && (
                    <p className="mt-1.5 text-[11px] text-zinc-500">and {description.insideMore} more in the file</p>
                  )}
                </section>
              )}

              <ConnectionList
                title="Used by"
                icon={<ArrowRight className="size-3.5 text-zinc-700 rotate-180" />}
                links={nb?.incoming ?? []}
                empty="No file uses this one. It may be a starting point, like main.py."
                onPick={selectFile}
              />
              <ConnectionList
                title="Uses"
                icon={<ArrowRight className="size-3.5 text-amber-700" />}
                links={nb?.outgoing ?? []}
                empty="This file does not use other project files."
                onPick={selectFile}
              />
            </div>

            {/* Drawer Actions Footer */}
            <div className="p-4 border-t border-zinc-200 bg-zinc-50 flex flex-col gap-2">
              <div className="flex flex-col gap-2">
                <button
                  onClick={() => {
                    setFocus(selectedNode.id);
                  }}
                  className="flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-white border border-zinc-200 text-zinc-800 hover:bg-zinc-100 transition-colors cursor-pointer shadow-xs"
                >
                  <Eye className="size-3.5 text-emerald-700" />
                  <span>Show only its neighbours</span>
                </button>

                {!selectedNode.is_external && (
                  <Link
                    to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(selectedNode.id)}`}
                    className="flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-white border border-zinc-200 text-zinc-800 hover:bg-zinc-100 transition-colors shadow-xs"
                  >
                    <FileCode className="size-3.5 text-zinc-700" />
                    <span>Open file</span>
                  </Link>
                )}
              </div>

              <button
                onClick={() =>
                  navigate(
                    `/app/repos/${repoId}/chat?q=${encodeURIComponent(
                      `What does ${selectedNode.id} do, and which files use it?`
                    )}`
                  )
                }
                className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold bg-emerald-700 text-white hover:bg-emerald-800 transition-colors shadow-xs cursor-pointer"
              >
                <MessageSquare className="size-3.5" />
                <span>Ask RepoGPT about this file</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
