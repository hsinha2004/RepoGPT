import { expect, test } from "@playwright/test";
import { repoId } from "./env";
import { signIn, type Session } from "./session";

test.describe.configure({ mode: "serial" });

let s: Session;
let allow: RegExp[] = [];
const composer = () => s.page.getByRole("textbox", { name: "Ask a question about this repository" });
const repo = (page: string) => `/app/repos/${repoId()}/${page}`;

test.beforeAll(async ({ browser }) => {
  s = await signIn(browser);
});
test.beforeEach(() => {
  allow = [];
  s.takeErrors();
});
test.afterEach(() => {
  expect(s.takeErrors(allow), "console errors or failed API calls").toEqual([]);
});

test("a wrong password says so", async ({ browser }) => {
  const page = await browser.newPage();
  await page.goto("/login");
  await page.fill("#login-email-address", "nobody@example.com");
  await page.fill("#login-password", "not-the-password-1");
  await page.click("button[type=submit]");
  await expect(page.getByText("Invalid email or password")).toBeVisible();
  await page.close();
});

test("repositories list shows the imported sample", async () => {
  await s.page.goto("/app");
  await expect(s.page.getByRole("heading", { name: "Repositories", level: 1 })).toBeVisible();
  await expect(s.page.getByRole("heading", { name: "TaskFlow" })).toBeVisible();
});

test("overview states facts and opens a cited source", async () => {
  await s.page.goto(repo("overview"));
  await expect(s.page.getByRole("heading", { name: "TaskFlow", level: 1 })).toBeVisible();
  await expect(s.page.getByText("backend/app/main.py").first()).toBeVisible();
  const cite = s.page.getByRole("button", { name: /citation source/ }).first();
  if (await cite.count()) {
    await cite.click();
    await expect(s.page.getByRole("dialog", { name: "Source code" })).toBeVisible();
    await s.page.keyboard.press("Escape");
  }
});

test("a suggested question lands in the chat box", async () => {
  await s.page.goto(repo("overview"));
  const question = s.page.getByRole("button", { name: /\?$/ }).first();
  const text = (await question.textContent())!.trim();
  await question.click();
  await expect(composer()).toHaveValue(text);
});

test("chat answers a question with evidence", async () => {
  test.skip(process.env.E2E_SEND_CHAT === "0", "E2E_SEND_CHAT=0 skips the AI call");
  await s.page.goto(repo("chat"));
  await s.page.getByRole("button", { name: "New chat" }).click();
  await expect(s.page.getByRole("heading", { name: "Ask a question about this codebase" })).toBeVisible();
  const question = `Where is the user's password checked? (${Date.now()})`;
  await composer().fill(question);
  await composer().press("Enter");
  // The question shows at once, not only after the answer finishes.
  await expect(s.page.getByText(question)).toBeVisible({ timeout: 3000 });
  await expect(s.page.getByRole("button", { name: "Copy answer to clipboard" }).last()).toBeVisible({ timeout: 110_000 });
  const chip = s.page.locator("[data-cite]").first();
  if (await chip.count()) {
    const id = await chip.getAttribute("data-cite");
    await chip.click();
    await expect(s.page.locator(`#source-${id}`)).toBeVisible();
  }
  if (!(await s.page.getByRole("tab", { name: "Steps" }).isVisible())) {
    await s.page.getByRole("button", { name: "Evidence", exact: true }).click();
  }
  await s.page.getByRole("tab", { name: "Steps" }).click();
  await expect(s.page.getByText("How RepoGPT handled your question")).toBeVisible();
  await s.page.getByRole("tab", { name: "Confidence" }).click();

  // Leave the account as we found it; this also covers deleting a chat through the confirm dialog.
  const chatRows = () => s.page.getByRole("button").filter({ hasText: question, visible: true });
  const row = chatRows().first();
  await row.hover();
  await row.locator('button[aria-label="Delete conversation"]').click();
  await s.page.getByRole("button", { name: "Delete chat" }).click();
  await expect(chatRows()).toHaveCount(0);
});

test("files show code, outline and ask-about-file", async () => {
  await s.page.goto(repo("explorer?file=backend%2Fapp%2Fauth%2Fsecurity.py"));
  await expect(s.page.getByRole("heading", { name: "backend/app/auth/security.py" })).toBeVisible();
  await s.page.getByText("verify_password", { exact: true }).first().click();
  await s.page.getByRole("button", { name: "Ask about this file" }).click();
  await expect(composer()).toHaveValue(/backend\/app\/auth\/security\.py/);
});

test("file map shows a file's details and folders", async () => {
  await s.page.goto(repo("graph"));
  await s.page.locator(".react-flow__node").first().waitFor({ timeout: 60_000 });
  await s.page.getByText("config.py", { exact: true }).first().click();
  await expect(s.page.getByRole("button", { name: "Close file details" })).toBeVisible();
  await s.page.getByRole("button", { name: "Ask RepoGPT about this file" }).click();
  await expect(composer()).toHaveValue(/config\.py/);
  await s.page.goto(repo("graph"));
  await s.page.getByRole("button", { name: "Folders" }).click();
  await expect(s.page.getByText("Top-level files")).toBeVisible({ timeout: 60_000 });
});

test("search finds a function by name", async () => {
  await s.page.goto(repo("search"));
  await s.page.getByRole("textbox", { name: "Question or function name" }).fill("verify_password");
  await s.page.getByRole("combobox", { name: "Search method" }).selectOption("keyword");
  await s.page.keyboard.press("Enter");
  await expect(s.page.getByText("Best match")).toBeVisible({ timeout: 60_000 });
  await expect(s.page.getByText("backend/app/auth/security.py").first()).toBeVisible();
});

test("reviews page loads", async () => {
  await s.page.goto(repo("reviews"));
  await expect(s.page.getByRole("heading", { name: "Reviews", level: 1 })).toBeVisible();
  const first = s.page.locator("ul > li > button").first();
  if (await first.count()) {
    await first.click();
    await expect(s.page.getByRole("button", { name: /Back to all reviews/ })).toBeVisible();
  }
});

test("evaluation tabs and the test-set check", async () => {
  await s.page.goto("/app/evaluation");
  for (const tab of ["Test questions", "Real chats", "Review accuracy", "Test runs"]) {
    await s.page.getByRole("button", { name: new RegExp(tab) }).first().click();
  }
  await s.page.getByRole("button", { name: /New test run/ }).click();
  const set = s.page.locator("#runs-benchmark-suite");
  const label = (await set.locator("option").allTextContents()).find((o) => o.startsWith("taskflow"));
  if (label) {
    await set.selectOption({ label });
    await expect(s.page.locator("#runs-repository option:checked")).toHaveText("TaskFlow");
  }
  await s.page.keyboard.press("Escape");
});

test("settings tabs", async () => {
  await s.page.goto("/app/settings");
  for (const tab of ["GitHub", "Security", "Usage", "Profile"]) {
    await s.page.getByRole("button", { name: tab, exact: true }).click();
  }
  await expect(s.page.getByRole("heading", { name: "Profile" })).toBeVisible();
});

test("command palette finds a page", async () => {
  await s.page.goto("/app");
  await expect(s.page.getByRole("heading", { name: "Repositories", level: 1 })).toBeVisible();
  await s.page.keyboard.press("Control+k");
  await s.page.keyboard.type("settings");
  await expect(s.page.getByText("Profile, GitHub token, password and usage")).toBeVisible();
  await s.page.keyboard.press("Escape");
});

test("unknown pages and repositories say so", async () => {
  await s.page.goto("/app/nope");
  await expect(s.page.getByRole("heading", { name: "This page does not exist" })).toBeVisible();
  allow = [/HTTP 404/];
  await s.page.goto("/app/repos/000000000000000000000000/chat");
  await expect(s.page.getByRole("heading", { name: "Repository not found" })).toBeVisible();
});
