import createFetchClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./schema";

/**
 * The access token lives in memory only (never localStorage), so an XSS bug cannot read a
 * persisted credential. After a page load the session is restored from the HttpOnly
 * refresh cookie via performRefreshToken().
 */
let inMemoryAccessToken: string | null = null;
let refreshPromise: Promise<string | null> | null = null;

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token && token !== "null" && token !== "undefined" ? token : null;
}

export function getCsrfTokenFromCookie(): string | null {
  const match = document.cookie.match(/(^|;\s*)rg_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[2]) : null;
}

async function requestNewAccessToken(): Promise<string | null> {
  try {
    const res = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": getCsrfTokenFromCookie() || "",
      },
    });
    if (!res.ok) {
      setAccessToken(null);
      return null;
    }
    const data = await res.json();
    setAccessToken(data.access_token as string);
    return inMemoryAccessToken;
  } catch {
    setAccessToken(null);
    return null;
  }
}

/**
 * Single-flight refresh. Within a tab concurrent callers share one request; across tabs the
 * Web Locks API serialises refreshes, so two tabs never present the same rotated refresh
 * token (which the server would treat as token theft and revoke every session).
 */
export async function performRefreshToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    try {
      if (typeof navigator !== "undefined" && "locks" in navigator && navigator.locks) {
        return await navigator.locks.request("repogpt-auth-refresh", requestNewAccessToken);
      }
      return await requestNewAccessToken();
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

/**
 * Fetch wrapper that attaches the Bearer token, restores the session if there is no token
 * yet, and retries once after refreshing on 401.
 */
export async function authFetch(
  input: RequestInfo | URL,
  init: RequestInit = {}
): Promise<Response> {
  let token = getAccessToken();
  if (!token) {
    token = await performRefreshToken();
  }

  const headers = new Headers(init.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const res = await fetch(input, { ...init, headers, credentials: "include" });

  const urlStr = typeof input === "string" ? input : input.toString();
  if (res.status === 401 && !urlStr.includes("/auth/refresh") && !urlStr.includes("/auth/login")) {
    const newToken = await performRefreshToken();
    if (newToken) {
      headers.set("Authorization", `Bearer ${newToken}`);
      return fetch(input, { ...init, headers, credentials: "include" });
    }
  }

  return res;
}

/**
 * Human-readable message from an API error response. The backend envelope is
 * { error: { code, message } }; FastAPI-native errors use { detail }.
 */
export async function readApiError(res: Response, fallback: string): Promise<string> {
  try {
    const body = await res.json();
    if (body?.error?.message) return String(body.error.message);
    if (typeof body?.detail === "string") return body.detail;
  } catch {
    // Non-JSON body: fall through to the fallback text.
  }
  return fallback;
}

/**
 * Download an authenticated API response as a file. Plain <a href> links cannot carry the
 * in-memory Bearer token, so exports go through authFetch and a temporary object URL.
 */
export async function downloadFile(url: string, filename: string): Promise<void> {
  const res = await authFetch(url);
  if (!res.ok) throw new Error(await readApiError(res, "Download failed"));
  const blob = await res.blob();
  const objectUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objectUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objectUrl);
}

/** Unsent copies of the running requests: a body can be read only once, and a retry needs it. */
const retryCopies = new Map<string, Request>();

const authMiddleware: Middleware = {
  async onRequest({ request, id }) {
    let token = getAccessToken();
    if (!token && !request.url.includes("/auth/")) {
      token = await performRefreshToken();
    }
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    if (!request.url.includes("/auth/")) retryCopies.set(id, request.clone());
    return request;
  },
  async onResponse({ response, id }) {
    const retry = retryCopies.get(id);
    retryCopies.delete(id);
    if (response.status === 401 && retry) {
      const newToken = await performRefreshToken();
      if (newToken) {
        retry.headers.set("Authorization", `Bearer ${newToken}`);
        return fetch(retry);
      }
    }
    return response;
  },
  onError({ id }) {
    retryCopies.delete(id);
  },
};

export const apiClient = createFetchClient<paths>({
  baseUrl: "",
  credentials: "include",
});

apiClient.use(authMiddleware);
