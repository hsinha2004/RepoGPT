import React, { useState, useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { useParams, useNavigate, useSearchParams, Link } from "react-router";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../../api/client";
import { streamSSE } from "../../api/sse";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeSanitize from "rehype-sanitize";
import { toast } from "sonner";
import {
  MessageSquare,
  Plus,
  Send,
  Square,
  RotateCw,
  Copy,
  ThumbsUp,
  ThumbsDown,
  Download,
  Trash2,
  Edit2,
  ChevronRight,
  Layers,
  ExternalLink,
  ShieldAlert,
  SlidersHorizontal,
  Search,
  AlertTriangle,
  Clock,
  Compass,
  Loader2,
} from "lucide-react";
import { DialogOverlay } from "../../components/ui/DialogOverlay";
import { useConfirm } from "../../components/ui/useConfirm";
import { relativeRelevance } from "./relevance";
import { linkCitations, stripCitations } from "./citations";
import { prefillFromParams } from "./prefill";
import { STRATEGIES, StrategyId, questionTypeLabel, stepLabel, strategyLabel } from "../../components/plainLanguage";

type StrategyOption = "auto" | "keyword" | "vector" | "hybrid" | "hybrid_rerank";

interface CitationUI {
  source_id: string;
  path: string;
  start_line: number;
  end_line: number;
  symbol?: string | null;
}

interface SourceUI {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  symbol?: string | null;
  language?: string;
  chunk_type?: string;
  snippet: string;
  scores?: {
    rrf?: number;
    rerank?: number | null;
  };
}

interface ConfidenceUI {
  score: number;
  label: "High" | "Medium" | "Low" | "N/A";
  factors: {
    r: number;
    c: number;
    k: number;
    g?: number | null;
  };
  insufficient?: boolean;
}

interface RouteUI {
  intent: string;
  strategy: string;
  weights: { bm25: number; vector: number };
  enrich: { symbol_lookup: boolean; graph_expand: boolean; summary_scope: boolean };
  identifiers: string[];
  search_queries: string[];
  reason: string;
}

interface MessageUI {
  id: string;
  conversation_id: string;
  user_id: string;
  role: "user" | "assistant";
  content: string;
  status: "streaming" | "complete" | "stopped" | "error";
  route?: RouteUI | null;
  sources?: SourceUI[];
  citations?: CitationUI[];
  confidence?: ConfidenceUI | null;
  usage?: { prompt_tokens?: number; completion_tokens?: number; cost_usd?: number | null } | null;
  latency_ms?: Record<string, number>;
  trace?: Record<string, unknown>;
  cached?: boolean;
  feedback?: { rating: "up" | "down"; comment?: string | null; at: string } | null;
  created_at: string;
}

interface ConversationUI {
  id: string;
  repo_id: string;
  user_id: string;
  title: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

const GENERIC_QUESTIONS = ["What does this project do?", "Where does the app start?"];

export const chatMarkdownComponents = {
  code({ className: _className, children, ...props }: any) {
    return (
      <code
        className="rounded bg-zinc-100 border border-zinc-200 px-1 py-0.5 font-mono text-[11px] text-zinc-800"
        {...props}
      >
        {children}
      </code>
    );
  },
  a({ href, children, ...props }: any) {
    if (typeof href === "string" && href.startsWith("#cite-")) {
      const id = href.slice("#cite-".length);
      return (
        <a
          href={`#source-${id}`}
          data-cite={id}
          aria-label={`Show source ${id}`}
          className="mx-0.5 inline-block bg-emerald-700 px-1 align-baseline font-mono text-[11px] font-semibold text-white hover:bg-emerald-900"
        >
          {children}
        </a>
      );
    }
    const isSafe =
      href &&
      (href.startsWith("https://") ||
        href.startsWith("http://") ||
        href.startsWith("/") ||
        href.startsWith("#"));
    if (!isSafe) {
      return <span>{children}</span>;
    }
    const isExternal = href.startsWith("http://") || href.startsWith("https://");
    return (
      <a
        href={href}
        target={isExternal ? "_blank" : undefined}
        rel={isExternal ? "noopener noreferrer nofollow" : undefined}
        className="text-emerald-700 underline font-medium hover:text-emerald-700"
        {...props}
      >
        {children}
      </a>
    );
  },
};

export const ChatPage: React.FC = () => {
  const [confirm, confirmDialog] = useConfirm();
  const { repoId, conversationId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [searchParams, setSearchParams] = useSearchParams();
  const [inputMessage, setInputMessage] = useState(() => prefillFromParams(searchParams) ?? "");
  // A linked question starts a new chat instead of jumping to the latest conversation.
  const startFreshRef = useRef(inputMessage !== "");
  const composerRef = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (!startFreshRef.current) return;
    setSearchParams({}, { replace: true });
    composerRef.current?.focus();
  }, [setSearchParams]);
  const [selectedStrategy, setSelectedStrategy] = useState<StrategyOption>("auto");
  const [searchFilter, setSearchFilter] = useState("");
  // Side by side only where there is room; on smaller screens the panels open over the chat.
  const [isEvidenceOpen, setIsEvidenceOpen] = useState(() => window.matchMedia?.("(min-width: 1280px)").matches ?? true);
  const [isListOpen, setIsListOpen] = useState(false);
  const [evidenceTab, setEvidenceTab] = useState<"sources" | "trace" | "confidence">("sources");

  // Streaming State
  const [isStreaming, setIsStreaming] = useState(false);
  // Shown at once; the saved copy replaces it when the conversation reloads.
  const [pending, setPending] = useState<{ convId: string; text: string } | null>(null);
  const pendingQuestion = pending && pending.convId === conversationId ? pending.text : null;
  const [streamingStatus, setStreamingStatus] = useState<string | null>(null);
  const [streamingContent, setStreamingContent] = useState("");
  const [streamingSources, setStreamingSources] = useState<SourceUI[]>([]);
  const [streamingRoute, setStreamingRoute] = useState<RouteUI | null>(null);
  const [streamingCitations, setStreamingCitations] = useState<CitationUI[]>([]);
  const [streamingConfidence, setStreamingConfidence] = useState<ConfidenceUI | null>(null);
  const [streamingTimings, setStreamingTimings] = useState<Record<string, number>>({});
  const abortControllerRef = useRef<AbortController | null>(null);

  // Active message selected for inspection in Evidence panel
  const [activeMessageId, setActiveMessageId] = useState<string | null>(null);

  // Rename modal state
  const [editingConvId, setEditingConvId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");

  // Feedback modal state
  const [feedbackMsgId, setFeedbackMsgId] = useState<string | null>(null);
  const [feedbackRating, setFeedbackRating] = useState<"up" | "down">("up");
  const [feedbackComment, setFeedbackComment] = useState("");

  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  // 1. Fetch conversations for this repository
  const { data: convsData, isLoading: isLoadingConvs } = useQuery({
    queryKey: ["conversations", repoId],
    queryFn: async () => {
      if (!repoId) return { items: [] };
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/conversations", {
        params: { path: { repo_id: repoId } },
      });
      if (res.error) throw new Error("Failed to load conversations");
      return res.data as { items: ConversationUI[] };
    },
    enabled: !!repoId,
  });

  const conversations = convsData?.items || [];

  // Same cache as the Overview page, which shows these questions too.
  const { data: overview } = useQuery({
    queryKey: ["repo-overview", repoId],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/overview", {
        params: { path: { repo_id: repoId! } },
      });
      if (res.error) throw new Error("Failed to load overview");
      return res.data;
    },
    enabled: !!repoId,
    retry: false,
  });
  const suggested = (overview as { suggested_questions?: string[] } | undefined)?.suggested_questions ?? [];
  const sampleQuestions = suggested.length > 0 ? suggested.slice(0, 4) : GENERIC_QUESTIONS;

  // If no conversationId is set, redirect to the most recent conversation if one exists
  useEffect(() => {
    if (!conversationId && conversations.length > 0 && repoId && !startFreshRef.current) {
      navigate(`/app/repos/${repoId}/chat/${conversations[0].id}`, { replace: true });
    }
  }, [conversationId, conversations, navigate, repoId]);

  // 2. Fetch active conversation detail and messages
  const { data: activeConvDetail, isLoading: isLoadingMessages } = useQuery({
    queryKey: ["conversation", conversationId],
    queryFn: async () => {
      if (!conversationId) return null;
      const res = await apiClient.GET("/api/v1/conversations/{conversation_id}", {
        params: { path: { conversation_id: conversationId } },
      });
      if (res.error) throw new Error("Failed to load conversation");
      return res.data as { conversation: ConversationUI; messages: MessageUI[] };
    },
    enabled: !!conversationId,
  });

  const messages = activeConvDetail?.messages || [];

  // Auto-scroll to bottom when messages update or streaming
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingContent, streamingStatus]);

  // 3. Create conversation mutation
  const createConvMutation = useMutation({
    mutationFn: async (title?: string) => {
      if (!repoId) throw new Error("Repository ID is required");
      const res = await apiClient.POST("/api/v1/repos/{repo_id}/conversations", {
        params: { path: { repo_id: repoId } },
        body: { title: title || "New Conversation" },
      });
      if (res.error) throw new Error("Failed to create conversation");
      return res.data as ConversationUI;
    },
    onSuccess: (newConv) => {
      queryClient.invalidateQueries({ queryKey: ["conversations", repoId] });
      navigate(`/app/repos/${repoId}/chat/${newConv.id}`);
      toast.success("New conversation started");
    },
    onError: (err) => {
      toast.error(`Failed to create conversation: ${err.message}`);
    },
  });

  // 4. Rename conversation mutation
  const renameConvMutation = useMutation({
    mutationFn: async ({ id, title }: { id: string; title: string }) => {
      const res = await apiClient.PATCH("/api/v1/conversations/{conversation_id}", {
        params: { path: { conversation_id: id } },
        body: { title },
      });
      if (res.error) throw new Error("Failed to rename conversation");
      return res.data as ConversationUI;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["conversations", repoId] });
      queryClient.invalidateQueries({ queryKey: ["conversation", conversationId] });
      setEditingConvId(null);
      toast.success("Conversation renamed");
    },
    onError: (err) => {
      toast.error(`Rename failed: ${err.message}`);
    },
  });

  // 5. Delete conversation mutation
  const deleteConvMutation = useMutation({
    mutationFn: async (id: string) => {
      const res = await apiClient.DELETE("/api/v1/conversations/{conversation_id}", {
        params: { path: { conversation_id: id } },
      });
      if (res.error) throw new Error("Failed to delete conversation");
      return id;
    },
    onSuccess: (deletedId) => {
      queryClient.invalidateQueries({ queryKey: ["conversations", repoId] });
      toast.success("Conversation deleted");
      if (conversationId === deletedId) {
        navigate(`/app/repos/${repoId}/chat`);
      }
    },
    onError: (err) => {
      toast.error(`Delete failed: ${err.message}`);
    },
  });

  // 6. Submit feedback mutation
  const feedbackMutation = useMutation({
    mutationFn: async ({
      msgId,
      rating,
      comment,
    }: {
      msgId: string;
      rating: "up" | "down";
      comment?: string;
    }) => {
      const res = await apiClient.POST("/api/v1/messages/{message_id}/feedback", {
        params: { path: { message_id: msgId } },
        body: {
          rating,
          comment: comment || null,
        },
      });
      if (res.error) throw new Error("Failed to submit feedback");
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["conversation", conversationId] });
      setFeedbackMsgId(null);
      setFeedbackComment("");
      toast.success("Feedback submitted. Thank you!");
    },
    onError: (err) => {
      toast.error(`Feedback failed: ${err.message}`);
    },
  });

  // The layout's specimen strip exposes a slot for page actions; it exists once the layout has mounted.
  const [stripActions, setStripActions] = useState<HTMLElement | null>(null);
  useEffect(() => setStripActions(document.getElementById("strip-actions")), []);

  // 7. Export conversation handler
  const handleExport = async (cId: string) => {
    try {
      const res = await apiClient.GET("/api/v1/conversations/{conversation_id}/export", {
        params: { path: { conversation_id: cId } },
      });
      if (res.error) throw new Error("Failed to export conversation");
      const exportData = res.data as { markdown: string; filename: string };
      const blob = new Blob([exportData.markdown], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = exportData.filename;
      link.click();
      URL.revokeObjectURL(url);
      toast.success("Conversation exported as Markdown");
    } catch (e: any) {
      toast.error(`Export failed: ${e.message}`);
    }
  };

  // 8. Stream Message Sender
  const handleSendMessage = async (textToSend?: string) => {
    const text = (textToSend ?? inputMessage).trim();
    if (!text || isStreaming) return;

    let targetConvId = conversationId;
    if (!targetConvId) {
      try {
        const newConv = await createConvMutation.mutateAsync("New Conversation");
        targetConvId = newConv.id;
      } catch {
        return;
      }
    }

    setInputMessage("");
    setPending({ convId: targetConvId, text });
    setIsStreaming(true);
    setStreamingContent("");
    setStreamingStatus("Reading your question…");
    setStreamingSources([]);
    setStreamingRoute(null);
    setStreamingCitations([]);
    setStreamingConfidence(null);
    setStreamingTimings({});

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      await streamSSE({
        url: `/api/v1/conversations/${targetConvId}/messages`,
        method: "POST",
        body: {
          content: text,
          strategy: selectedStrategy,
        },
        signal: controller.signal,
        onEvent: (event) => {
          if (event.event === "meta") {
            // Meta event with message IDs
          } else if (event.event === "status") {
            const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
            setStreamingStatus(data.detail || data.stage);
          } else if (event.event === "route") {
            const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
            setStreamingRoute(data);
          } else if (event.event === "sources") {
            const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
            setStreamingSources(data || []);
          } else if (event.event === "token") {
            const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
            setStreamingContent((prev) => prev + (data.text || ""));
          } else if (event.event === "citations") {
            const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
            setStreamingCitations(data.valid || []);
            // Tokens arrive before verification; show the verified text, which may add or drop
            // citation tags.
            const removed: string[] = data.removed || [];
            if (typeof data.text === "string" && data.text) {
              setStreamingContent(data.text);
            } else if (removed.length > 0) {
              setStreamingContent((prev) => stripCitations(prev, removed));
            }
          } else if (event.event === "confidence") {
            const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
            setStreamingConfidence(data);
          } else if (event.event === "done") {
            const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
            setStreamingTimings(data.latency_ms || {});
            setIsStreaming(false);
            setStreamingStatus(null);
            queryClient.invalidateQueries({ queryKey: ["conversation", targetConvId] });
            queryClient.invalidateQueries({ queryKey: ["conversations", repoId] });
          } else if (event.event === "error") {
            const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
            toast.error(data.message || "An error occurred during generation");
            setIsStreaming(false);
            setStreamingStatus(null);
          }
        },
        onError: (err) => {
          if (err.name !== "AbortError") {
            toast.error(`Stream error: ${err.message}`);
          }
          setIsStreaming(false);
          setStreamingStatus(null);
        },
        onDone: () => {
          setIsStreaming(false);
          setStreamingStatus(null);
          queryClient.invalidateQueries({ queryKey: ["conversation", targetConvId] });
        },
      });
    } catch (e: any) {
      if (e.name !== "AbortError") {
        toast.error(`Message error: ${e.message}`);
      }
      setIsStreaming(false);
      setStreamingStatus(null);
    }
  };

  const handleStopStreaming = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
      setIsStreaming(false);
      setStreamingStatus(null);
      toast.info("Stopped. The answer so far was saved.");
      queryClient.invalidateQueries({ queryKey: ["conversation", conversationId] });
    }
  };

  // Inspect message in Evidence panel
  const activeMessage =
    (messages as MessageUI[]).find((m: MessageUI) => m.id === activeMessageId) ||
    (messages as MessageUI[])[messages.length - 1];
  // Sources the answer actually cites come first, so each key's source is visible without scrolling.
  const rawSources = isStreaming ? streamingSources : activeMessage?.sources || [];
  const citedIds = new Set((isStreaming ? streamingCitations : activeMessage?.citations || []).map((c) => c.source_id));
  const rawRelevance = relativeRelevance(rawSources.map((s) => s.scores));
  const sourceOrder = rawSources
    .map((_, i) => i)
    .sort((a, b) => Number(citedIds.has(rawSources[b].id)) - Number(citedIds.has(rawSources[a].id)));
  const displayedSources = sourceOrder.map((i) => rawSources[i]);
  const sourceRelevance = sourceOrder.map((i) => rawRelevance[i]);
  const displayedRoute = isStreaming ? streamingRoute : activeMessage?.route || null;
  const displayedConfidence = isStreaming
    ? streamingConfidence
    : activeMessage?.confidence || null;
  const displayedTimings = isStreaming ? streamingTimings : activeMessage?.latency_ms || {};

  const filteredConversations = (conversations as ConversationUI[]).filter((c: ConversationUI) =>
    c.title.toLowerCase().includes(searchFilter.toLowerCase())
  );

  return (
    <div className="relative flex flex-1 min-h-0 w-full overflow-hidden bg-white text-zinc-900">
      {confirmDialog}
      {stripActions &&
        conversationId &&
        createPortal(
          <button
            type="button"
            onClick={() => void handleExport(conversationId)}
            className="inline-flex items-center gap-1.5 border border-zinc-950 bg-white px-3 py-1.5 text-xs font-medium text-zinc-950 hover:bg-zinc-950 hover:text-white transition-colors cursor-pointer"
          >
            <Download className="size-3.5" />
            Export chat
          </button>,
          stripActions,
        )}
      {/* ======================================================== */}
      {/* 1. LEFT PANE: CONVERSATION LIST (Sidebar)              */}
      {/* ======================================================== */}
      <aside
        className={`${isListOpen ? "flex absolute inset-0 z-30 max-md:animate-in-left" : "hidden"} flex-col border-r border-zinc-200 bg-zinc-50 md:static md:flex md:w-56 md:shrink-0 xl:w-72`}
      >
        {/* Header & New Chat button */}
        <div className="flex flex-col gap-3 p-3 border-b border-zinc-200">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-medium text-zinc-500">
              Conversations
            </h2>
            <button
              type="button"
              onClick={() => setIsListOpen(false)}
              className="ml-auto mr-2 rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700 md:hidden"
            >
              Close
            </button>
            <button
              onClick={() => { setIsListOpen(false); createConvMutation.mutate("New Conversation"); }}
              disabled={createConvMutation.isPending}
              className="flex items-center gap-1.5 rounded-md bg-emerald-700 px-2.5 py-1 text-xs font-medium text-white transition-colors hover:bg-emerald-800 cursor-pointer shadow-xs"
            >
              <Plus className="size-3.5" />
              New chat
            </button>
          </div>

          {/* Search bar */}
          <div className="relative">
            <Search className="absolute left-2.5 top-2 size-3.5 text-zinc-500" />
            <input aria-label="Search conversations"
              type="text"
              placeholder="Search chats"
              value={searchFilter}
              onChange={(e) => setSearchFilter(e.target.value)}
              className="w-full rounded-md border border-zinc-200 bg-white py-1.5 pl-8 pr-3 text-xs text-zinc-900 placeholder-zinc-500 focus:border-emerald-500 focus:outline-none shadow-xs"
            />
          </div>
        </div>

        {/* Scrollable List */}
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {isLoadingConvs ? (
            <div className="p-4 text-center text-xs text-zinc-500">Loading chats…</div>
          ) : filteredConversations.length === 0 ? (
            <div className="p-6 text-center text-xs text-zinc-500">
              {searchFilter.trim()
                ? `No chats match "${searchFilter.trim()}".`
                : "No conversations yet. Start one with New chat."}
            </div>
          ) : (
            filteredConversations.map((c: ConversationUI) => {
              const isActive = c.id === conversationId;
              return (
                <div
                  key={c.id}
                  role="button"
                  tabIndex={0}
                  aria-current={isActive ? "true" : undefined}
                  onClick={() => { setIsListOpen(false); navigate(`/app/repos/${repoId}/chat/${c.id}`); }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && e.target === e.currentTarget) { setIsListOpen(false); navigate(`/app/repos/${repoId}/chat/${c.id}`); }
                  }}
                  className={`group relative flex cursor-pointer items-center justify-between rounded-lg px-3 py-2 text-xs transition-colors ${
                    isActive
                      ? "bg-white font-medium text-zinc-900 border border-zinc-200 shadow-xs"
                      : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900"
                  }`}
                >
                  <div className="flex min-w-0 flex-1 items-center gap-2 overflow-hidden group-hover:pr-16 group-focus-within:pr-16">
                    <MessageSquare
                      className={`size-3.5 shrink-0 ${
                        isActive ? "text-emerald-700" : "text-zinc-500"
                      }`}
                    />
                    {editingConvId === c.id ? (
                      <input aria-label="Conversation title"
                        type="text"
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            renameConvMutation.mutate({ id: c.id, title: editTitle });
                          } else if (e.key === "Escape") {
                            setEditingConvId(null);
                          }
                        }}
                        autoFocus
                        onClick={(e) => e.stopPropagation()}
                        className="w-full rounded bg-white px-1.5 py-0.5 text-xs text-zinc-900 border border-emerald-500 outline-none"
                      />
                    ) : (
                      <span className="truncate">{c.title}</span>
                    )}
                  </div>

                  {/* Actions on hover */}
                  <div className="absolute right-2 flex items-center gap-1 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        setEditingConvId(c.id);
                        setEditTitle(c.title);
                      }}
                      title="Rename"
                      aria-label="Rename conversation"
                      className="rounded p-1 text-zinc-500 hover:bg-zinc-200 hover:text-zinc-900"
                    >
                      <Edit2 className="size-3" />
                    </button>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleExport(c.id);
                      }}
                      title="Export Markdown"
                      aria-label="Export conversation as Markdown"
                      className="rounded p-1 text-zinc-500 hover:bg-zinc-200 hover:text-zinc-900"
                    >
                      <Download className="size-3" />
                    </button>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        void confirm({
                          title: "Delete this chat?",
                          body: `"${c.title}" and its answers will be deleted.`,
                          confirmLabel: "Delete chat",
                          danger: true,
                        }).then((ok) => ok && deleteConvMutation.mutate(c.id));
                      }}
                      title="Delete"
                      aria-label="Delete conversation"
                      className="rounded p-1 text-zinc-500 hover:bg-zinc-200 hover:text-red-700"
                    >
                      <Trash2 className="size-3" />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </aside>

      {/* ======================================================== */}
      {/* 2. MIDDLE PANE: MESSAGE THREAD & COMPOSER               */}
      {/* ======================================================== */}
      <section aria-label="Chat" className="flex min-w-0 flex-1 flex-col overflow-hidden bg-zinc-50/50">
        {/* Top Header Bar */}
        <header className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-zinc-200 bg-white px-3 sm:px-4">
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setIsListOpen(true)}
              className="flex shrink-0 items-center gap-1 rounded-md border border-zinc-200 bg-white px-2 py-1 text-xs text-zinc-700 md:hidden"
            >
              <MessageSquare className="size-3.5" />
              Chats
            </button>
            <span className="truncate text-xs font-semibold text-zinc-900">
              {activeConvDetail?.conversation?.title || "New chat"}
            </span>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {/* Strategy selector dropdown */}
            <div className="flex items-center gap-1.5">
              <SlidersHorizontal className="hidden size-3.5 text-zinc-500 sm:block" />
              <select aria-label="Search method"
                title={STRATEGIES[selectedStrategy as StrategyId].help}
                value={selectedStrategy}
                onChange={(e) => setSelectedStrategy(e.target.value as StrategyOption)}
                className="max-w-36 rounded-md border border-zinc-200 bg-white px-2 py-1 text-xs text-zinc-800 outline-none focus:border-emerald-500 shadow-xs cursor-pointer sm:max-w-none"
              >
                {(["auto", "hybrid_rerank", "hybrid", "vector", "keyword"] as StrategyId[]).map((id) => (
                  <option key={id} value={id}>
                    {id === "auto" ? "Automatic search" : STRATEGIES[id].label}
                  </option>
                ))}
              </select>
            </div>

            {/* Toggle Evidence panel button */}
            <button
              onClick={() => setIsEvidenceOpen(!isEvidenceOpen)}
              aria-label="Evidence"
              aria-pressed={isEvidenceOpen}
              title={isEvidenceOpen ? "Hide the code behind the answer" : "Show the code behind the answer"}
              className={`flex items-center gap-1 rounded-md border border-zinc-200 px-2.5 py-1 text-xs transition-colors cursor-pointer shadow-xs ${
                isEvidenceOpen
                  ? "bg-zinc-100 text-zinc-900 font-medium"
                  : "bg-white text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900"
              }`}
            >
              <Layers className="size-3.5" />
              <span className="hidden sm:inline">Evidence</span>
            </button>
          </div>
        </header>

        {/* Message Thread Body: announced when an answer finishes (aria-busy while streaming) */}
        <div
          role="log"
          aria-live="polite"
          aria-busy={isStreaming}
          aria-label="Conversation"
          className="flex-1 overflow-y-auto p-4 space-y-6"
        >
          {isLoadingMessages ? (
            <div className="flex h-full items-center justify-center text-xs text-zinc-500">
              Loading messages…
            </div>
          ) : messages.length === 0 && !isStreaming ? (
            /* Empty State with Suggested Questions */
            <div className="flex h-full flex-col justify-center p-6 max-w-xl mx-auto">
              <h3 className="text-lg font-semibold tracking-tight text-zinc-950 text-balance">
                Ask a question about this codebase
              </h3>
              <p className="mt-1.5 text-sm text-zinc-600 leading-relaxed text-pretty">
                Answers cite the exact files and line ranges they came from, with a confidence score
                that drops when the evidence is thin.
              </p>

              <div className="mt-6 w-full">
                <p className="text-xs font-medium text-zinc-500">Try one of these</p>
                <ul className="mt-2 divide-y divide-zinc-200 border-y border-zinc-200">
                  {sampleQuestions.map((q, idx) => (
                    <li key={idx}>
                      <button
                        type="button"
                        onClick={() => handleSendMessage(q)}
                        className="group flex w-full items-center justify-between gap-3 py-2.5 text-left text-sm text-zinc-800 transition-colors hover:text-emerald-800 cursor-pointer"
                      >
                        <span>{q}</span>
                        <ChevronRight className="size-4 shrink-0 text-zinc-400 transition-transform group-hover:translate-x-0.5 group-hover:text-emerald-700" />
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ) : (
            /* Render Existing Messages */
            (messages as MessageUI[]).map((m: MessageUI) => {
              const isAssistant = m.role === "assistant";
              return (
                <div
                  key={m.id}
                  onClick={(e) => {
                    if (!isAssistant) return;
                    setActiveMessageId(m.id);
                    const cite = (e.target as HTMLElement).closest<HTMLElement>("[data-cite]");
                    if (!cite) return;
                    e.preventDefault();
                    setEvidenceTab("sources");
                    setIsEvidenceOpen(true);
                    // Wait for the panel to show this message's sources before scrolling to one.
                    setTimeout(() => {
                      const row = document.getElementById(`source-${cite.dataset.cite}`);
                      row?.scrollIntoView({ block: "nearest" });
                      // A colour fade, not movement, so it also serves reduced-motion users.
                      row?.animate([{ backgroundColor: "var(--color-emerald-100)" }, { backgroundColor: "transparent" }], {
                        duration: 1600,
                        easing: "ease-in",
                      });
                    }, 50);
                  }}
                  className={`flex flex-col gap-2 ${
                    isAssistant ? "items-start" : "items-end"
                  }`}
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
                    <div className={isAssistant ? "markdown" : "whitespace-pre-wrap"}>
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        rehypePlugins={[rehypeSanitize]}
                        components={chatMarkdownComponents}
                      >
                        {isAssistant ? linkCitations(m.content) : m.content}
                      </ReactMarkdown>
                    </div>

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
                            onClick={() => handleSendMessage(messages[messages.indexOf(m) - 1]?.content || "")}
                            title="Regenerate"
                            aria-label="Regenerate answer"
                            className="rounded p-1 hover:bg-zinc-100 hover:text-zinc-800 cursor-pointer"
                          >
                            <RotateCw className="size-3" />
                          </button>
                        </div>

                        {/* Feedback buttons */}
                        <div className="flex items-center gap-1">
                          <button
                            onClick={() => {
                              setFeedbackMsgId(m.id);
                              setFeedbackRating("up");
                              feedbackMutation.mutate({ msgId: m.id, rating: "up" });
                            }}
                            aria-label="Mark answer as helpful"
                            className={`rounded p-1 hover:bg-zinc-100 cursor-pointer ${
                              m.feedback?.rating === "up" ? "text-emerald-700" : "hover:text-zinc-800"
                            }`}
                          >
                            <ThumbsUp className="size-3" />
                          </button>
                          <button
                            onClick={() => {
                              setFeedbackMsgId(m.id);
                              setFeedbackRating("down");
                            }}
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
            })
          )}

          {pendingQuestion &&
            (isStreaming ||
              !(messages as MessageUI[]).some((m) => m.role === "user" && m.content === pendingQuestion)) && (
              <div className="flex flex-col items-end gap-2">
                <div className="text-[11px] text-zinc-500">You</div>
                <div className="max-w-2xl whitespace-pre-wrap border border-zinc-200 bg-zinc-100 px-4 py-3 text-xs leading-relaxed text-zinc-950">
                  {pendingQuestion}
                </div>
              </div>
            )}

          {/* Active Streaming Message Bubble */}
          {isStreaming && (
            <div className="flex flex-col items-start gap-2">
              <div className="flex items-center gap-2 text-[11px] text-zinc-500">
                <span>RepoGPT</span>
                <span>•</span>
                <span className="flex items-center gap-1 text-emerald-700 font-medium">
                  <Loader2 className="size-3 animate-spin" />
                  {streamingStatus || "Working…"}
                </span>
              </div>

              <div className="max-w-2xl rounded-xl border border-zinc-200 bg-white px-4 py-3 text-xs leading-relaxed text-zinc-800 shadow-xs">
                {streamingRoute && (
                  <div className="mb-2 flex items-center gap-2 border-b border-zinc-100 pb-2 text-[11px]">
                    <span className="flex items-center gap-1 rounded bg-zinc-100 border border-zinc-200 px-2 py-0.5 text-zinc-700">
                      <Compass className="size-3 text-emerald-700" />
                      {questionTypeLabel(streamingRoute.intent)}
                    </span>
                  </div>
                )}

                <div className="markdown">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    rehypePlugins={[rehypeSanitize]}
                    components={chatMarkdownComponents}
                  >
                    {streamingContent ? linkCitations(streamingContent) : "Writing the answer…"}
                  </ReactMarkdown>
                </div>

                {streamingCitations.length > 0 && (
                  <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-zinc-100 pt-2">
                    <span className="text-[11px] text-zinc-500">Sources:</span>
                    {streamingCitations.map((c: CitationUI) => (
                      <span
                        key={c.source_id}
                        className="rounded bg-emerald-700 border border-emerald-700 px-1.5 py-0.5 font-mono text-[11px] text-white"
                      >
                        [{c.source_id}] {c.path}:{c.start_line}-{c.end_line}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Composer Bar */}
        <div className="border-t border-zinc-200 bg-white p-3">
          <div className="relative flex flex-col rounded-xl border border-zinc-200 bg-zinc-50 focus-within:bg-white focus-within:border-emerald-500 transition-all shadow-xs">
            <textarea aria-label="Ask a question about this repository"
              ref={composerRef}
              value={inputMessage}
              onChange={(e) => setInputMessage(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSendMessage();
                }
              }}
              placeholder="Ask a question about this repository…"
              rows={2}
              className="w-full resize-none bg-transparent p-3 text-xs text-zinc-900 placeholder-zinc-500 focus:outline-none"
            />

            <div className="flex items-center justify-end gap-2 border-t border-zinc-200/60 px-3 py-2 text-[11px] text-zinc-500 sm:justify-between">
              <span className="hidden sm:inline">Enter sends · Shift+Enter adds a line</span>

              <div className="flex items-center gap-2">
                {isStreaming ? (
                  <button
                    onClick={handleStopStreaming}
                    className="flex items-center gap-1.5 rounded-md bg-red-700 px-3 py-1 text-xs font-medium text-white transition-colors hover:bg-red-800 cursor-pointer shadow-xs"
                  >
                    <Square className="size-3 fill-white" />
                    Stop
                  </button>
                ) : (
                  <button
                    onClick={() => handleSendMessage()}
                    disabled={!inputMessage.trim()}
                    className="flex items-center gap-1.5 rounded-md bg-emerald-700 px-3 py-1 text-xs font-medium text-white transition-colors hover:bg-emerald-800 disabled:opacity-40 disabled:hover:bg-emerald-800 cursor-pointer shadow-xs"
                  >
                    <Send className="size-3" />
                    Send
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ======================================================== */}
      {/* 3. RIGHT PANE: EVIDENCE PANEL (Sources, Trace, Confidence)*/}
      {/* ======================================================== */}
      {isEvidenceOpen && (
        <aside className="absolute inset-y-0 right-0 z-20 flex w-full flex-col border-l border-zinc-200 bg-white shadow-overlay max-xl:animate-in-right sm:w-96 xl:static xl:shrink-0 xl:shadow-none">
          {/* Header & Tabs */}
          <div className="flex items-center justify-between border-b border-zinc-200 p-3">
            <div className="flex items-center text-xs" role="tablist" aria-label="Evidence">
              <button
                onClick={() => setEvidenceTab("sources")}
                role="tab"
                aria-selected={evidenceTab === "sources"}
                className={`border-b-2 px-2.5 py-1.5 font-medium transition-colors cursor-pointer ${
                  evidenceTab === "sources"
                    ? "border-zinc-950 text-zinc-950"
                    : "border-transparent text-zinc-600 hover:text-zinc-950"
                }`}
              >
                Sources ({displayedSources.length})
              </button>
              <button
                onClick={() => setEvidenceTab("trace")}
                role="tab"
                aria-selected={evidenceTab === "trace"}
                className={`border-b-2 px-2.5 py-1.5 font-medium transition-colors cursor-pointer ${
                  evidenceTab === "trace"
                    ? "border-zinc-950 text-zinc-950"
                    : "border-transparent text-zinc-600 hover:text-zinc-950"
                }`}
              >
                Steps
              </button>
              <button
                onClick={() => setEvidenceTab("confidence")}
                role="tab"
                aria-selected={evidenceTab === "confidence"}
                className={`border-b-2 px-2.5 py-1.5 font-medium transition-colors cursor-pointer ${
                  evidenceTab === "confidence"
                    ? "border-zinc-950 text-zinc-950"
                    : "border-transparent text-zinc-600 hover:text-zinc-950"
                }`}
              >
                Confidence
              </button>
            </div>

            <button
              onClick={() => setIsEvidenceOpen(false)}
              aria-label="Close evidence"
              className="rounded p-1 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-700 cursor-pointer"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>

          {/* Tab Content */}
          <div className="flex-1 overflow-y-auto p-3">
            {/* --- Tab 1: Sources --- */}
            {evidenceTab === "sources" && (
              <div className="divide-y divide-zinc-200">
                {displayedSources.length === 0 ? (
                  <div className="p-6 text-center text-xs text-zinc-500">
                    Ask a question. The code snippets the answer is based on will show up here.
                  </div>
                ) : (
                  displayedSources.map((s: SourceUI, idx: number) => (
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
                          to={`/app/repos/${repoId}/explorer?file=${encodeURIComponent(
                            s.path
                          )}#L${s.start_line}-L${s.end_line}`}
                          className="flex items-center gap-1 text-[11px] text-emerald-700 hover:underline font-medium"
                        >
                          Open file <ExternalLink className="size-3" />
                        </Link>
                      </div>

                      <div className="text-[11px] text-zinc-900 font-mono break-all tabular-nums">
                        {s.path}:{s.start_line}-{s.end_line}
                      </div>

                      {/* Relevance as halftone density, compared with the best match in this answer. */}
                      <div
                        className="relative flex items-center gap-2"
                        title="How relevant this snippet was, compared with the best match in this answer"
                      >
                        <div className="halftone-track h-2.5 flex-1 text-zinc-950" aria-hidden="true">
                          <div className="halftone-fill" style={{ "--value": sourceRelevance[idx] } as React.CSSProperties} />
                        </div>
                        <span className="w-14 text-right text-xl leading-none font-semibold text-zinc-950 tabular-nums">
                          <span className="sr-only">Relevance </span>
                          {Math.round(sourceRelevance[idx] * 100)}%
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
            {evidenceTab === "trace" && (
              <div className="space-y-4 text-xs">
                {displayedRoute ? (
                  <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 space-y-2 shadow-xs">
                    <div className="text-xs font-medium text-zinc-500">
                      How RepoGPT handled your question
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-zinc-500">Question type</span>
                      <span className="text-zinc-900 font-medium text-right">{questionTypeLabel(displayedRoute.intent)}</span>
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-zinc-500">Search method</span>
                      <span className="text-zinc-900 font-medium text-right">{strategyLabel(displayedRoute.strategy)}</span>
                    </div>
                    <div className="flex flex-col gap-1 pt-1 border-t border-zinc-200">
                      <span className="text-zinc-500">Why</span>
                      <span className="text-zinc-700 text-[11px] leading-relaxed">
                        {displayedRoute.reason}
                      </span>
                    </div>
                  </div>
                ) : (
                  <div className="p-6 text-center text-xs text-zinc-500">
                    Ask a question to see how it was answered.
                  </div>
                )}

                {/* Timing Breakdown */}
                {Object.keys(displayedTimings).length > 0 && (
                  <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 space-y-2 shadow-xs">
                    <div className="text-xs font-medium text-zinc-500 flex items-center gap-1.5">
                      <Clock className="size-3.5" />
                      Time taken
                    </div>
                    {Object.entries(displayedTimings).map(([stage, ms]) => (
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
            {evidenceTab === "confidence" && (
              <div className="space-y-4 text-xs">
                {displayedConfidence ? (
                  <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 space-y-3 shadow-xs">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-zinc-500">
                        How sure RepoGPT is
                      </span>
                      <span className="font-mono text-sm font-bold text-zinc-900 tabular-nums">
                        {(displayedConfidence.score * 100).toFixed(0)}%
                      </span>
                    </div>

                    {/* Factors Breakdown Progress Bars */}
                    <div className="space-y-2 pt-2 border-t border-zinc-200">
                      <div>
                        <div className="flex justify-between text-[11px] text-zinc-600 mb-1">
                          <span title="Retrieval relevance (R), 35% of the score">Found code matches the question</span>
                          <span className="tabular-nums font-mono font-medium">{(displayedConfidence.factors.r * 100).toFixed(0)}%</span>
                        </div>
                        <div className="h-1.5 w-full bg-zinc-200 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-emerald-700"
                            style={{ width: `${displayedConfidence.factors.r * 100}%` }}
                          />
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-[11px] text-zinc-600 mb-1">
                          <span title="Citation validity (C), 20% of the score">Citations point to real code</span>
                          <span className="tabular-nums font-mono font-medium">{(displayedConfidence.factors.c * 100).toFixed(0)}%</span>
                        </div>
                        <div className="h-1.5 w-full bg-zinc-200 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-emerald-700"
                            style={{ width: `${displayedConfidence.factors.c * 100}%` }}
                          />
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-[11px] text-zinc-600 mb-1">
                          <span title="Citation coverage (K), 15% of the score">Sentences backed by a citation</span>
                          <span className="tabular-nums font-mono font-medium">{(displayedConfidence.factors.k * 100).toFixed(0)}%</span>
                        </div>
                        <div className="h-1.5 w-full bg-zinc-200 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-emerald-700"
                            style={{ width: `${displayedConfidence.factors.k * 100}%` }}
                          />
                        </div>
                      </div>

                      {displayedConfidence.factors.g !== null && (
                        <div>
                          <div className="flex justify-between text-[11px] text-zinc-600 mb-1">
                            <span title="Grounding check (G), 30% of the score">Answer agrees with the code</span>
                            <span className="tabular-nums font-mono font-medium">{(displayedConfidence.factors.g! * 100).toFixed(0)}%</span>
                          </div>
                          <div className="h-1.5 w-full bg-zinc-200 rounded-full overflow-hidden">
                            <div
                              className="h-full bg-emerald-700"
                              style={{ width: `${displayedConfidence.factors.g! * 100}%` }}
                            />
                          </div>
                        </div>
                      )}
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
      )}

      {/* Feedback Dialog Modal */}
      {feedbackMsgId && (
        <DialogOverlay label="Answer feedback" onClose={() => setFeedbackMsgId(null)} className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4">
          <div className="w-full max-w-sm rounded-xl border border-zinc-200 bg-white p-4 text-xs space-y-3 shadow-overlay">
            <h4 className="font-semibold text-zinc-900">Provide feedback</h4>
            <p className="text-zinc-600">
              Help improve RepoGPT by sharing why this answer was {feedbackRating === "up" ? "helpful" : "unhelpful"}.
            </p>

            <textarea aria-label="Feedback comment"
              value={feedbackComment}
              onChange={(e) => setFeedbackComment(e.target.value)}
              placeholder="What was wrong or helpful? (optional)"
              rows={3}
              className="w-full rounded-md border border-zinc-200 bg-zinc-50 p-2 text-xs text-zinc-900 placeholder-zinc-500 focus:border-emerald-500 focus:bg-white focus:outline-none"
            />

            <div className="flex justify-end gap-2">
              <button
                onClick={() => setFeedbackMsgId(null)}
                className="rounded px-3 py-1.5 text-xs text-zinc-600 hover:bg-zinc-100 cursor-pointer"
              >
                Cancel
              </button>
              <button
                onClick={() =>
                  feedbackMutation.mutate({
                    msgId: feedbackMsgId,
                    rating: feedbackRating,
                    comment: feedbackComment,
                  })
                }
                className="rounded bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-800 cursor-pointer shadow-xs"
              >
                Submit feedback
              </button>
            </div>
          </div>
        </DialogOverlay>
      )}
    </div>
  );
};
