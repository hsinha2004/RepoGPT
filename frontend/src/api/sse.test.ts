import { describe, it, expect, vi } from "vitest";
import { streamSSE } from "./sse";
import { setAccessToken } from "./client";

describe("streamSSE parser", () => {
  it("parses single-line and multi-line SSE messages correctly", async () => {
    setAccessToken("test-access-token");
    const mockEvents: { event: string; data: unknown }[] = [];
    const ssePayload = "event: status\ndata: {\"stage\": \"routing\"}\n\nevent: token\ndata: {\"text\": \"Hello\"}\n\n";

    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(ssePayload));
        controller.close();
      },
    });

    vi.spyOn(global, "fetch").mockResolvedValueOnce(
      new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
    );

    await streamSSE({
      url: "/api/v1/mock-stream",
      onEvent: (e) => mockEvents.push(e),
    });

    expect(mockEvents).toHaveLength(2);
    expect(mockEvents[0]).toEqual({
      event: "status",
      data: { stage: "routing" },
    });
    expect(mockEvents[1]).toEqual({
      event: "token",
      data: { text: "Hello" },
    });
  });

  it("puts events together that arrive in several network packets", async () => {
    setAccessToken("test-access-token");
    const text = 'event: token\r\ndata: {"text": "Grüße"}\r\n\r\n: ping\n\nevent: done\ndata: {"ok": true}\n\n';
    const bytes = new TextEncoder().encode(text);
    const stream = new ReadableStream({
      start(controller) {
        for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
        controller.close();
      },
    });
    vi.spyOn(global, "fetch").mockResolvedValueOnce(new Response(stream));
    const events: unknown[] = [];
    await streamSSE({ url: "/x", onEvent: (e) => events.push(e) });
    expect(events).toEqual([
      { event: "token", data: { text: "Grüße" } },
      { event: "done", data: { ok: true } },
    ]);
  });

  it("reports the server's own message when the request is refused", async () => {
    setAccessToken("test-access-token");
    vi.spyOn(global, "fetch").mockResolvedValueOnce(
      new Response('{"error": {"code": "QUOTA", "message": "You reached the daily limit."}}', { status: 429 })
    );
    const onError = vi.fn();
    await streamSSE({ url: "/x", onEvent: () => undefined, onError });
    expect(onError.mock.calls[0][0].message).toBe("You reached the daily limit.");
  });
});
