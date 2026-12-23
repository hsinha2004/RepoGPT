import { expect, type Browser, type Page } from "@playwright/test";
import { E2E_USER } from "./env";

/**
 * One signed-in page shared by the tests of a file. Signing in per test would hit the sign-in
 * rate limit, and reusing a saved session across browsers trips refresh-token reuse detection.
 */
export interface Session {
  page: Page;
  /** Console errors and failed API calls since the last `takeErrors()`. */
  takeErrors: (allow?: RegExp[]) => string[];
}

export async function signIn(
  browser: Browser,
  viewport = { width: 1440, height: 900 },
  user = E2E_USER,
): Promise<Session> {
  const page = await (await browser.newContext({ viewport })).newPage();
  let errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`page error: ${e.message}`));
  page.on("console", (m) => {
    // A failed request is reported below with its URL; the console copy adds nothing.
    if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) errors.push(`console: ${m.text()}`);
  });
  page.on("response", (r) => {
    if (r.url().includes("/api/") && r.status() >= 400) errors.push(`HTTP ${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`);
  });

  await page.goto("/login");
  await page.fill("#login-email-address", user.email);
  await page.fill("#login-password", user.password);
  await page.click("button[type=submit]");
  await expect(page).toHaveURL(/\/app$/);

  return {
    page,
    takeErrors: (allow = []) => {
      const found = errors.filter((e) => !allow.some((re) => re.test(e)));
      errors = [];
      return found;
    },
  };
}
