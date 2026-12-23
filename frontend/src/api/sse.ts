import { getAccessToken, performRefreshToken, readApiError } from "./client";

export interface SSEEvent<T = unknown> {
  event: string;
  data: T;
}

export interface StreamSSEOptions {
  url: string;
  method?: "GET" | "POST";
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  onEvent: (event: SSEEvent) => void;
  onError?: (error: Error) => void;
  onDone?: () => void;
}

/**
 * Universal Server-Sent Events parser supporting POST requests, Authorization headers, and streaming.
 */
export async function streamSSE({
  url,
  method = "GET",
  body,
  headers = {},
  signal,
  onEvent,
  onError,
  onDone,
}: StreamSSEOptions): Promise<void> {
  const reqHeaders: Record<string, string> = {
    Accept: "text/event-stream",
    ...headers,
  };

  let reqBody: string | undefined = undefined;
  if (body !== undefined) {
    reqHeaders["Content-Type"] = "application/json";
    reqBody = typeof body === "string" ? body : JSON.stringify(body);
  }

  const send = (token: string | null) =>
    fetch(url, {
      method,
      headers: token ? { ...reqHeaders, Authorization: `Bearer ${token}` } : reqHeaders,
      body: reqBody,
      signal,
      credentials: "include",
    });

  try {
    let res = await send(getAccessToken() || (await performRefreshToken()));
    if (res.status === 401) {
      // Access tokens expire after 15 minutes: refresh once and retry the stream.
      const refreshed = await performRefreshToken();
      if (refreshed) res = await send(refreshed);
    }

    if (!res.ok) {
      throw new Error(await readApiError(res, `The server answered with an error (${res.status}).`));
    }

    if (!res.body) {
      throw new Error("No response body available for SSE stream");
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    // One event can arrive in several network packets, so these live outside the loop.
    let currentEvent = "message";
    let currentData = "";
    const emit = () => {
      if (!currentData) return;
      let data: unknown = currentData;
      try {
        data = JSON.parse(currentData);
      } catch {
        // plain text
      }
      onEvent({ event: currentEvent, data });
      currentEvent = "message";
      currentData = "";
    };

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        const trimmed = line.replace(/\r$/, "");
        if (trimmed.startsWith(":")) {
          // Keepalive ping or comment
          continue;
        }

        if (trimmed === "") {
          emit();
          continue;
        }

        if (trimmed.startsWith("event:")) {
          currentEvent = trimmed.slice(6).trim();
        } else if (trimmed.startsWith("data:")) {
          const content = trimmed.slice(5).trim();
          currentData = currentData ? currentData + "\n" + content : content;
        }
      }

    }
    emit();

    onDone?.();
  } catch (err: unknown) {
    if (signal?.aborted) {
      return;
    }
    const errorObj = err instanceof Error ? err : new Error(String(err));
    onError?.(errorObj);
  }
}
