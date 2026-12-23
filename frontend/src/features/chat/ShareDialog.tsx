import React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { apiClient } from "../../api/client";
import { DialogOverlay } from "../../components/ui/DialogOverlay";

interface ShareDialogProps {
  conversationId: string;
  shareToken: string | null | undefined;
  onClose: () => void;
}

/** Turns the read-only link of a conversation on and off. */
export const ShareDialog: React.FC<ShareDialogProps> = ({ conversationId, shareToken, onClose }) => {
  const queryClient = useQueryClient();
  const link = shareToken ? `${window.location.origin}/shared/${shareToken}` : null;

  const change = useMutation({
    mutationFn: async (on: boolean) => {
      const params = { path: { conversation_id: conversationId } };
      const res = on
        ? await apiClient.POST("/api/v1/conversations/{conversation_id}/share", { params })
        : await apiClient.DELETE("/api/v1/conversations/{conversation_id}/share", { params });
      if (res.response.status === 404)
        throw new Error("Only editors and the owner of the repository can share its code.");
      if (!res.response.ok) throw new Error("That did not work. Please try again.");
    },
    onSuccess: async (_, on) => {
      await queryClient.invalidateQueries({ queryKey: ["conversation", conversationId] });
      toast.success(on ? "Link created" : "The link no longer works");
    },
    onError: (err) => toast.error(err.message),
  });

  return (
    <DialogOverlay
      label="Share this chat"
      onClose={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4"
    >
      <div className="w-full max-w-md space-y-3 rounded-xl border border-zinc-200 bg-white p-5 text-sm shadow-overlay">
        <h2 className="text-base font-semibold text-zinc-950">Share this chat</h2>
        <p className="text-zinc-600 text-pretty">
          Anyone with the link can read the questions and answers, also new ones, without signing in.
          Answers can quote code from the repository.
        </p>
        {link && (
          <div className="flex gap-2">
            <input
              readOnly
              aria-label="Link to this chat"
              value={link}
              onFocus={(e) => e.target.select()}
              className="min-w-0 flex-1 rounded-md border border-zinc-200 bg-zinc-50 px-2 py-1.5 font-mono text-xs text-zinc-900"
            />
            <button
              type="button"
              onClick={() => {
                void navigator.clipboard.writeText(link);
                toast.success("Link copied");
              }}
              className="cursor-pointer rounded-lg bg-emerald-700 px-3.5 py-1.5 font-medium text-white hover:bg-emerald-800"
            >
              Copy
            </button>
          </div>
        )}
        <div className="flex justify-end gap-2 pt-1">
          {link && (
            <button
              type="button"
              disabled={change.isPending}
              onClick={() => change.mutate(false)}
              className="mr-auto cursor-pointer rounded-lg px-3.5 py-1.5 font-medium text-red-700 hover:bg-red-50"
            >
              Turn off link
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            className="cursor-pointer rounded-lg border border-zinc-200 bg-white px-3.5 py-1.5 font-medium text-zinc-700 hover:bg-zinc-50"
          >
            Close
          </button>
          {!link && (
            <button
              type="button"
              disabled={change.isPending}
              onClick={() => change.mutate(true)}
              className="cursor-pointer rounded-lg bg-emerald-700 px-3.5 py-1.5 font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
            >
              Create link
            </button>
          )}
        </div>
      </div>
    </DialogOverlay>
  );
};
