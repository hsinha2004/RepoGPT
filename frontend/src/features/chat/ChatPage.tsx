import React, { useState, useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { useParams, useNavigate, useSearchParams } from "react-router";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../../api/client";
import { streamSSE } from "../../api/sse";
import { useRepos } from "../../api/repos";
import { toast } from "sonner";
import {
  MessageSquare,
  Send,
  Square,
  Download,
  ChevronRight,
  Layers,
  SlidersHorizontal,
  Link2,
  FolderGit2,
  FileSearch,
} from "lucide-react";
import { PathPicker } from "../../components/ui/PathPicker";
import { ShareDialog } from "./ShareDialog";
import { SeveralReposDialog } from "./SeveralReposDialog";
import { stripCitations } from "./citations";
import { prefillFromParams } from "./prefill";
import { ChatMessage, LiveAnswerView, LiveQuestionView } from "./ChatMessage";
import { ConversationList } from "./ConversationList";
import { EvidencePanel, type EvidenceTab } from "./EvidencePanel";
import { FeedbackDialog } from "./FeedbackDialog";
import type { ConversationUI, LiveAnswer, MessageUI } from "./types";
import { STRATEGIES, StrategyId } from "../../components/plainLanguage";

type StrategyOption = "auto" | "keyword" | "vector" | "hybrid" | "hybrid_rerank";

const GENERIC_QUESTIONS = ["What does this project do?", "Where does the app start?"];

export const ChatPage: React.FC = () => {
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
  // Side by side only where there is room; on smaller screens the panels open over the chat.
  const [isEvidenceOpen, setIsEvidenceOpen] = useState(() => window.matchMedia?.("(min-width: 1280px)").matches ?? true);
  const [isListOpen, setIsListOpen] = useState(false);
  const [evidenceTab, setEvidenceTab] = useState<EvidenceTab>("sources");

  // The answer being written. It stays while the reader looks at another conversation.
  const [running, setRunning] = useState<LiveAnswer | null>(null);
  const live = running && running.convId === conversationId ? running : null;
  const isStreaming = live !== null;
  const abortControllerRef = useRef<AbortController | null>(null);

  // Files and folders the next questions are limited to; [] searches everything.
  const [paths, setPaths] = useState<string[]>([]);
  const [isPickingPaths, setIsPickingPaths] = useState(false);
  useEffect(() => {
    setPaths([]);
    setIsPickingPaths(false);
  }, [repoId]);

  const [isShareOpen, setIsShareOpen] = useState(false);
  const [isSeveralOpen, setIsSeveralOpen] = useState(false);

  // Active message selected for inspection in Evidence panel
  const [activeMessageId, setActiveMessageId] = useState<string | null>(null);

  // The answer the "What was wrong?" window is about
  const [feedbackOn, setFeedbackOn] = useState<MessageUI | null>(null);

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
    // An answer that was stopped, or started in another tab, is saved a moment later.
    refetchInterval: (query) =>
      !isStreaming && query.state.data?.messages.some((m) => m.status === "streaming") ? 1500 : false,
  });

  const messages = activeConvDetail?.messages || [];

  const conversation = activeConvDetail?.conversation;
  const extraRepoIds = conversation?.extra_repo_ids ?? [];
  const { data: allRepos } = useRepos();
  const repoNames = new Map((allRepos ?? []).map((r) => [r.id, r.display_name]));

  // Auto-scroll to bottom when messages update or streaming
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, live?.content, live?.status]);

  // 3. Create conversation mutation
  const createConvMutation = useMutation({
    mutationFn: async (extraRepoIds: string[]) => {
      if (!repoId) throw new Error("Repository ID is required");
      const res = await apiClient.POST("/api/v1/repos/{repo_id}/conversations", {
        params: { path: { repo_id: repoId } },
        body: { title: "New Conversation", extra_repo_ids: extraRepoIds },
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
  // A question sent while the new chat is still being created waits for it and lands there.
  const newChatRef = useRef<Promise<ConversationUI> | null>(null);
  const startChat = (extraRepoIds: string[]) =>
    (newChatRef.current ??= createConvMutation.mutateAsync(extraRepoIds).finally(() => {
      newChatRef.current = null;
    }));

  // 6. Submit feedback mutation
  const feedbackMutation = useMutation({
    mutationFn: async ({
      msgId,
      rating,
      comment,
      files,
    }: {
      msgId: string;
      rating: "up" | "down";
      comment?: string;
      files?: string[];
    }) => {
      const res = await apiClient.POST("/api/v1/messages/{message_id}/feedback", {
        params: { path: { message_id: msgId } },
        body: {
          rating,
          comment: comment || null,
          expected_files: files ?? [],
        },
      });
      if (res.error) throw new Error("it could not be saved");
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["conversation", conversationId] });
      setFeedbackOn(null);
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

  // 8. Ask a question, or answer an old one again in its place
  const isWaitingRef = useRef(false);
  const handleSendMessage = async (textToSend?: string, regenerateOf?: string) => {
    const text = (textToSend ?? inputMessage).trim();
    if (!text || running || isWaitingRef.current) return;

    let targetConvId = conversationId;
    if (!targetConvId || newChatRef.current) {
      isWaitingRef.current = true;
      try {
        targetConvId = (await startChat([])).id;
      } catch {
        return;
      } finally {
        isWaitingRef.current = false;
      }
    }

    if (textToSend === undefined) setInputMessage("");
    setRunning({
      convId: targetConvId,
      question: text,
      paths: regenerateOf ? [] : paths,
      regenerateOf,
      messageId: regenerateOf,
      status: "Reading your question…",
      content: "",
      sources: [],
      route: null,
      citations: [],
      confidence: null,
      timings: {},
    });
    const update = (change: (now: LiveAnswer) => Partial<LiveAnswer>) =>
      setRunning((now) => now && { ...now, ...change(now) });

    const controller = new AbortController();
    abortControllerRef.current = controller;
    let stored = false;

    await streamSSE({
      url: `/api/v1/conversations/${targetConvId}/messages`,
      method: "POST",
      body: {
        content: text,
        strategy: selectedStrategy,
        regenerate_of: regenerateOf,
        paths: regenerateOf ? [] : paths,
      },
      signal: controller.signal,
      onEvent: ({ event, data }: { event: string; data: any }) => {
        if (event === "meta") {
          stored = true;
          update(() => ({ messageId: data.message_id, userMessageId: data.user_message_id }));
        } else if (event === "status") {
          update(() => ({ status: data.detail || data.stage }));
        } else if (event === "route") {
          update(() => ({ route: data }));
        } else if (event === "sources") {
          update(() => ({ sources: data || [] }));
        } else if (event === "token") {
          update((now) => ({ content: now.content + (data.text || "") }));
        } else if (event === "citations") {
          // Tokens arrive before verification; show the verified text, which may add or drop
          // citation tags.
          update((now) => ({
            citations: data.valid || [],
            content: data.text || stripCitations(now.content, data.removed || []),
          }));
        } else if (event === "confidence") {
          update(() => ({ confidence: data }));
        } else if (event === "done") {
          update(() => ({ timings: data.latency_ms || {} }));
        } else if (event === "error") {
          toast.error(data.message || "The answer could not be generated.");
        }
      },
      onError: (err) => toast.error(err.message),
    });

    // Nothing was saved (for example the daily limit is reached): give the question back.
    if (!stored && textToSend === undefined) setInputMessage((now) => now || text);
    // The live answer stays on screen until the saved one is there to replace it.
    await Promise.allSettled([
      queryClient.invalidateQueries({ queryKey: ["conversation", targetConvId] }),
      queryClient.invalidateQueries({ queryKey: ["conversations", repoId] }),
    ]);
    setRunning(null);
  };

  const handleStopStreaming = () => {
    abortControllerRef.current?.abort();
    toast.info(live?.regenerateOf ? "Stopped. The old answer stays." : "Stopped. The answer so far is saved.");
  };

  /** Opens the evidence at one source, after a click on its citation. */
  const showSource = (sourceId: string) => {
    setEvidenceTab("sources");
    setIsEvidenceOpen(true);
    // Wait for the panel to show this message's sources before scrolling to one.
    setTimeout(() => {
      const row = document.getElementById(`source-${sourceId}`);
      row?.scrollIntoView({ block: "nearest" });
      // A colour fade, not movement, so it also serves reduced-motion users.
      row?.animate([{ backgroundColor: "var(--color-emerald-100)" }, { backgroundColor: "transparent" }], {
        duration: 1600,
        easing: "ease-in",
      });
    }, 50);
  };

  // Inspect message in Evidence panel
  const activeMessage =
    messages.find((m) => m.id === activeMessageId) || messages[messages.length - 1];
  const shown = live ?? activeMessage;

  return (
    <div className="relative flex flex-1 min-h-0 w-full overflow-hidden bg-white text-zinc-900">
      {stripActions &&
        conversationId &&
        createPortal(
          <div className="flex gap-2">
            {[
              { label: "Share", icon: Link2, onClick: () => setIsShareOpen(true) },
              { label: "Export chat", icon: Download, onClick: () => void handleExport(conversationId) },
            ].map(({ label, icon: Icon, onClick }) => (
              <button
                key={label}
                type="button"
                onClick={onClick}
                className="inline-flex items-center gap-1.5 border border-zinc-950 bg-white px-3 py-1.5 text-xs font-medium text-zinc-950 hover:bg-zinc-950 hover:text-white transition-colors cursor-pointer"
              >
                <Icon className="size-3.5" />
                {label}
              </button>
            ))}
          </div>,
          stripActions,
        )}
      {isShareOpen && conversationId && (
        <ShareDialog
          conversationId={conversationId}
          shareToken={conversation?.share_token}
          onClose={() => setIsShareOpen(false)}
        />
      )}
      {isSeveralOpen && repoId && (
        <SeveralReposDialog
          repoId={repoId}
          onClose={() => setIsSeveralOpen(false)}
          onStart={(ids) => {
            setIsSeveralOpen(false);
            setIsListOpen(false);
            startChat(ids).catch(() => {});
          }}
        />
      )}
      <ConversationList
        repoId={repoId}
        conversationId={conversationId}
        conversations={conversations}
        isLoading={isLoadingConvs}
        isOpen={isListOpen}
        onClose={() => setIsListOpen(false)}
        isCreating={createConvMutation.isPending}
        onNewChat={() => {
          setIsListOpen(false);
          startChat([]).catch(() => {});
        }}
        onSeveralRepos={() => setIsSeveralOpen(true)}
        onExport={(id) => void handleExport(id)}
      />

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
              {conversation?.title || "New chat"}
            </span>
            {extraRepoIds.length > 0 && (
              <span
                title={extraRepoIds.map((id) => repoNames.get(id) ?? "a repository").join(", ")}
                className="flex shrink-0 items-center gap-1 rounded border border-zinc-200 bg-zinc-100 px-1.5 py-0.5 text-[11px] text-zinc-700"
              >
                <FolderGit2 className="size-3 text-emerald-700" />
                +{extraRepoIds.length} {extraRepoIds.length === 1 ? "repository" : "repositories"}
              </span>
            )}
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
            messages.map((m, i) =>
              live && m.id === live.messageId ? (
                <LiveAnswerView key={m.id} answer={live} />
              ) : (
                <ChatMessage
                  key={m.id}
                  message={m}
                  isBusy={!!running}
                  onInspect={(sourceId) => {
                    setActiveMessageId(m.id);
                    if (sourceId) showSource(sourceId);
                  }}
                  onRegenerate={() => handleSendMessage(messages[i - 1]?.content || "", m.id)}
                  onHelpful={() => feedbackMutation.mutate({ msgId: m.id, rating: "up" })}
                  onUnhelpful={() => setFeedbackOn(m)}
                />
              ),
            )
          )}

          {live && !live.regenerateOf && !messages.some((m) => m.id === live.userMessageId) && (
            <LiveQuestionView answer={live} />
          )}
          {live && !messages.some((m) => m.id === live.messageId) && <LiveAnswerView answer={live} />}

          <div ref={messagesEndRef} />
        </div>

        {/* Composer Bar */}
        <div className="border-t border-zinc-200 bg-white p-3">
          {isPickingPaths && repoId && (
            <div className="mb-2 rounded-xl border border-zinc-200 bg-zinc-50 p-3">
              <PathPicker
                repoId={repoId}
                value={paths}
                onChange={setPaths}
                max={20}
                folders
                label="Search only in these files and folders"
              />
            </div>
          )}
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
              <button
                type="button"
                aria-expanded={isPickingPaths}
                onClick={() => {
                  if (isPickingPaths) setPaths([]);
                  setIsPickingPaths(!isPickingPaths);
                }}
                title="Choose files or folders the answer must come from"
                className={`flex items-center gap-1 rounded px-1.5 py-0.5 cursor-pointer hover:text-zinc-900 ${
                  paths.length > 0 ? "font-medium text-emerald-800" : ""
                }`}
              >
                <FileSearch className="size-3.5" />
                {paths.length > 0
                  ? `Only in ${paths.length} ${paths.length === 1 ? "place" : "places"} · search everything again`
                  : isPickingPaths
                    ? "Search everything"
                    : "Choose files"}
              </button>
              <span className="mr-auto hidden md:inline">Enter sends · Shift+Enter adds a line</span>

              <div className="flex items-center gap-2">
                {running && !live && <span>Another chat is still being answered</span>}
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
                    disabled={!inputMessage.trim() || !!running}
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

      {isEvidenceOpen && (
        <EvidencePanel
          repoId={repoId}
          repoNames={extraRepoIds.length > 0 ? repoNames : undefined}
          answer={shown}
          timings={live ? live.timings : activeMessage?.latency_ms || {}}
          tab={evidenceTab}
          onTab={setEvidenceTab}
          onClose={() => setIsEvidenceOpen(false)}
        />
      )}

      {feedbackOn && (
        <FeedbackDialog
          repoId={repoId}
          feedback={feedbackOn.feedback}
          onClose={() => setFeedbackOn(null)}
          onSubmit={(comment, files) =>
            feedbackMutation.mutate({ msgId: feedbackOn.id, rating: "down", comment, files })
          }
        />
      )}
    </div>
  );
};
