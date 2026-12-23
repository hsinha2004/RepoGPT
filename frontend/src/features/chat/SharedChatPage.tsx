import React from "react";
import { Link, useParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";
import type { components } from "../../api/schema";
import { readApiError } from "../../api/client";
import { chatMarkdownComponents } from "./markdown";

type SharedChat = components["schemas"]["SharedConversationResponse"];

/** A shared conversation, readable without an account. */
export const SharedChatPage: React.FC = () => {
  const { token = "" } = useParams();
  const { data, error, isLoading } = useQuery({
    queryKey: ["shared-chat", token],
    queryFn: async (): Promise<SharedChat> => {
      const res = await fetch(`/api/v1/shared/${encodeURIComponent(token)}`);
      if (!res.ok) throw new Error(await readApiError(res, "This chat could not be loaded."));
      return res.json();
    },
    retry: false,
  });

  return (
    <div className="min-h-dvh bg-white text-zinc-900">
      <header className="border-b border-zinc-200 px-4 py-3">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 text-sm">
          <Link to="/" className="flex items-center gap-2 font-bold">
            <img src="/logo-mark-64.png" alt="" className="size-6 object-contain" />
            RepoGPT
          </Link>
          <span className="text-xs text-zinc-600">Shared chat, read only</span>
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-8">
        {isLoading && <p className="text-sm text-zinc-600">Loading…</p>}
        {error && (
          <p role="alert" className="text-sm text-zinc-700">
            {error.message}
          </p>
        )}
        {data && (
          <>
            <h1 className="text-2xl font-bold tracking-tight text-balance">{data.title}</h1>
            <p className="mt-1 text-sm text-zinc-600">About {data.repo_name}</p>
            <div className="mt-8 space-y-8">
              {data.messages.map((m, i) =>
                m.role === "user" ? (
                  <p key={i} className="whitespace-pre-wrap border border-zinc-200 bg-zinc-100 px-4 py-3 text-sm">
                    {m.content}
                  </p>
                ) : (
                  <article key={i} className="text-[15px] leading-7">
                    <div className="markdown">
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        rehypePlugins={[rehypeSanitize]}
                        components={chatMarkdownComponents}
                      >
                        {m.content}
                      </ReactMarkdown>
                    </div>
                    {!!m.citations?.length && (
                      <ul className="mt-3 border-t border-zinc-200 pt-2 font-mono text-[11px] leading-5 text-zinc-600">
                        {m.citations.map((c) => (
                          <li key={c.source_id} className="break-all">
                            [{c.source_id}] {c.path}:{c.start_line}-{c.end_line}
                          </li>
                        ))}
                      </ul>
                    )}
                  </article>
                ),
              )}
            </div>
          </>
        )}
      </main>
    </div>
  );
};
