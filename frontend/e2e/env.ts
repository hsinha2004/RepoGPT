import { readFileSync } from "node:fs";
import path from "node:path";

export const E2E_USER = {
  email: process.env.E2E_EMAIL ?? "e2e-check@example.com",
  password: process.env.E2E_PASSWORD ?? "E2E-check#2026x",
};

/** Written by global-setup: the imported TaskFlow repository. */
export const STATE_FILE = path.resolve(import.meta.dirname, ".state/state.json");

export const repoId = (): string => JSON.parse(readFileSync(STATE_FILE, "utf-8")).repoId;
