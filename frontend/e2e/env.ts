import { readFileSync } from "node:fs";
import path from "node:path";

export const E2E_USER = {
  email: process.env.E2E_EMAIL ?? "e2e-check@example.com",
  password: process.env.E2E_PASSWORD ?? "E2E-check#2026x",
};

/** Only for the test of the administration page, which is skipped without a password. */
export const E2E_ADMIN = {
  email: process.env.E2E_ADMIN_EMAIL ?? "admin@repogpt.local",
  password: process.env.E2E_ADMIN_PASSWORD ?? "",
};

/** Written by global-setup: the imported TaskFlow repository. */
export const STATE_FILE = path.resolve(import.meta.dirname, ".state/state.json");

export const repoId = (): string => JSON.parse(readFileSync(STATE_FILE, "utf-8")).repoId;
