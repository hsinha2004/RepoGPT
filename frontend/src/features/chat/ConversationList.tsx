import React, { useState } from "react";
import { useNavigate } from "react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Download, Edit2, FolderGit2, MessageSquare, Plus, Search, Trash2 } from "lucide-react";
import { apiClient } from "../../api/client";
import { useConfirm } from "../../components/ui/useConfirm";
import type { ConversationUI } from "./types";

interface ConversationListProps {
  repoId?: string;
  conversationId?: string;
  conversations: ConversationUI[];
  isLoading: boolean;
  /** Small screens only: the list opens over the chat. */
  isOpen: boolean;
  onClose: () => void;
  isCreating: boolean;
  onNewChat: () => void;
  onSeveralRepos: () => void;
  onExport: (id: string) => void;
}

/** The chats of this repository: open, rename, export and delete. */
export const ConversationList: React.FC<ConversationListProps> = ({
  repoId,
  conversationId,
  conversations,
  isLoading,
  isOpen,
  onClose,
  isCreating,
  onNewChat,
  onSeveralRepos,
  onExport,
}) => {
  const [confirm, confirmDialog] = useConfirm();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchFilter, setSearchFilter] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");

  const renameMutation = useMutation({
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
      setEditingId(null);
      toast.success("Conversation renamed");
    },
    onError: (err) => {
      toast.error(`Rename failed: ${err.message}`);
    },
  });

  const deleteMutation = useMutation({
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

  const open = (id: string) => {
    onClose();
    navigate(`/app/repos/${repoId}/chat/${id}`);
  };
  const filteredConversations = conversations.filter((c) =>
    c.title.toLowerCase().includes(searchFilter.toLowerCase())
  );

  return (
    <>
      {confirmDialog}
      <aside
        className={`${isOpen ? "flex absolute inset-0 z-30 max-md:animate-in-left" : "hidden"} flex-col border-r border-zinc-200 bg-zinc-50 md:static md:flex md:w-56 md:shrink-0 xl:w-72`}
      >
        {/* Header & New Chat button */}
        <div className="flex flex-col gap-3 p-3 border-b border-zinc-200">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-medium text-zinc-500">
              Conversations
            </h2>
            <button
              type="button"
              onClick={onClose}
              className="ml-auto mr-2 rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700 md:hidden"
            >
              Close
            </button>
            <button
              onClick={onNewChat}
              disabled={isCreating}
              className="flex items-center gap-1.5 rounded-md bg-emerald-700 px-2.5 py-1 text-xs font-medium text-white transition-colors hover:bg-emerald-800 cursor-pointer shadow-xs"
            >
              <Plus className="size-3.5" />
              New chat
            </button>
          </div>
          <button
            type="button"
            onClick={onSeveralRepos}
            className="flex items-center gap-1.5 self-start text-xs text-zinc-600 hover:text-emerald-800 cursor-pointer"
          >
            <FolderGit2 className="size-3.5" />
            Ask several repositories
          </button>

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
          {isLoading ? (
            <div className="p-4 text-center text-xs text-zinc-500">Loading chats…</div>
          ) : filteredConversations.length === 0 ? (
            <div className="p-6 text-center text-xs text-zinc-500">
              {searchFilter.trim()
                ? `No chats match "${searchFilter.trim()}".`
                : "No conversations yet. Start one with New chat."}
            </div>
          ) : (
            filteredConversations.map((c) => {
              const isActive = c.id === conversationId;
              return (
                <div
                  key={c.id}
                  role="button"
                  tabIndex={0}
                  aria-current={isActive ? "true" : undefined}
                  onClick={() => open(c.id)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && e.target === e.currentTarget) open(c.id);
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
                    {editingId === c.id ? (
                      <input aria-label="Conversation title"
                        type="text"
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            renameMutation.mutate({ id: c.id, title: editTitle });
                          } else if (e.key === "Escape") {
                            setEditingId(null);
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
                        setEditingId(c.id);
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
                        onExport(c.id);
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
                        }).then((ok) => ok && deleteMutation.mutate(c.id));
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
    </>
  );
};
