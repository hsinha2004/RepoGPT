import { request, type FullConfig } from "@playwright/test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { E2E_USER, STATE_FILE } from "./env";

// The same ZIP the dashboard's "Try the TaskFlow sample" button uploads.
const SAMPLE_ZIP = path.resolve(import.meta.dirname, "../public/samples/taskflow.zip");

/** Make sure the test account exists and owns an imported TaskFlow repository. */
export default async function globalSetup(config: FullConfig) {
  const baseURL = config.projects[0].use.baseURL!;
  const api = await request.newContext({ baseURL });

  let res = await api.post("/api/v1/auth/login", { data: { email: E2E_USER.email, password: E2E_USER.password } });
  if (res.status() === 401) {
    res = await api.post("/api/v1/auth/register", {
      data: { email: E2E_USER.email, password: E2E_USER.password, name: "E2E Check" },
    });
  }
  if (!res.ok()) throw new Error(`Could not sign in the e2e user: ${res.status()} ${await res.text()}`);
  const headers = { Authorization: `Bearer ${(await res.json()).access_token}` };

  const repos = (await (await api.get("/api/v1/repos?limit=100", { headers })).json()).items as {
    id: string;
    display_name: string;
    status: string;
  }[];
  let repo = repos.find((r) => r.display_name === "TaskFlow" && r.status === "ready");

  if (!repo) {
    const up = await api.post("/api/v1/repos/upload", {
      headers,
      multipart: {
        file: { name: "TaskFlow.zip", mimeType: "application/zip", buffer: readFileSync(SAMPLE_ZIP) },
        display_name: "TaskFlow",
      },
    });
    if (!up.ok()) throw new Error(`Upload failed: ${up.status()} ${await up.text()}`);
    const id = (await up.json()).repository.id as string;
    const deadline = Date.now() + 15 * 60_000;
    for (;;) {
      const r = await (await api.get(`/api/v1/repos/${id}`, { headers })).json();
      if (r.status === "ready") break;
      if (r.status === "failed") throw new Error(`TaskFlow import failed: ${r.status_message}`);
      if (Date.now() > deadline) throw new Error("TaskFlow import took longer than 15 minutes.");
      await new Promise((ok) => setTimeout(ok, 5000));
    }
    repo = { id, display_name: "TaskFlow", status: "ready" };
  }

  mkdirSync(path.dirname(STATE_FILE), { recursive: true });
  writeFileSync(STATE_FILE, JSON.stringify({ repoId: repo.id }));
  await api.dispose();
}
