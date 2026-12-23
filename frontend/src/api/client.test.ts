import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

const NodeRequest = globalThis.Request;

// Browsers resolve "/api/..." against the page; Node needs the full address.
beforeAll(() => {
  vi.stubGlobal(
    "Request",
    class extends NodeRequest {
      constructor(input: RequestInfo | URL, init?: RequestInit) {
        super(typeof input === "string" ? new URL(input, "http://repogpt.test") : input, init);
      }
    }
  );
});
afterEach(() => vi.restoreAllMocks());

describe("apiClient", () => {
  it("sends the same body again after the session was renewed", async () => {
    const sent: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      if (typeof input === "string") {
        expect(input).toBe("/api/v1/auth/refresh");
        return Response.json({ access_token: "new" });
      }
      const request = new NodeRequest(input as Request, init);
      const token = request.headers.get("Authorization");
      sent.push(`${request.method} ${token} ${await request.text()}`);
      return token === "Bearer new" ? Response.json({ id: "1" }) : new Response("{}", { status: 401 });
    });

    // The client keeps the fetch it finds when it is loaded.
    const { apiClient, setAccessToken } = await import("./client");
    setAccessToken("old");
    const res = await apiClient.PATCH("/api/v1/repos/{repo_id}", {
      params: { path: { repo_id: "1" } },
      body: { auto_sync: true },
    });

    expect(res.response.status).toBe(200);
    expect(sent).toEqual(['PATCH Bearer old {"auto_sync":true}', 'PATCH Bearer new {"auto_sync":true}']);
  });
});
