import { expect, request, test, type APIRequestContext } from "@playwright/test";
import { E2E_ADMIN, E2E_USER, repoId } from "./env";
import { signIn, type Session } from "./session";

test.describe.configure({ mode: "serial" });

// billing.py with refund_order(), and shop.py that calls it.
const SHOP_ZIP = Buffer.from(
  "UEsDBBQAAAAAAAAAIVz49y6ObQAAAG0AAAAKAAAAYmlsbGluZy5weWRlZiByZWZ1bmRfb3JkZXIob3JkZXJfaWQ6IGludCkgLT4gYm9vbDoKICAgICIiIkdpdmUgdGhlIGN1c3RvbWVyIHRoZSBtb25leSBiYWNrLiIiIgogICAgcmV0dXJuIG9yZGVyX2lkID4gMApQSwMEFAAAAAAAAAAhXEq8ZxsyAAAAMgAAAAcAAABzaG9wLnB5ZnJvbSBiaWxsaW5nIGltcG9ydCByZWZ1bmRfb3JkZXIKCnJlZnVuZF9vcmRlcig3KQpQSwECFAAUAAAAAAAAACFc+Pcujm0AAABtAAAACgAAAAAAAAAAAAAAgAEAAAAAYmlsbGluZy5weVBLAQIUABQAAAAAAAAAIVxKvGcbMgAAADIAAAAHAAAAAAAAAAAAAACAAZUAAABzaG9wLnB5UEsFBgAAAAACAAIAbQAAAOwAAAAAAA==",
  "base64",
);
// One byte is not what the checksum says, so the import fails.
const DAMAGED_ZIP = Buffer.from(SHOP_ZIP.toString("latin1").replace("> 0", "> 9"), "latin1");
const SECURITY_PY = "backend/app/auth/security.py";

let s: Session;
let api: APIRequestContext;
let allow: RegExp[] = [];
const composer = () => s.page.getByRole("textbox", { name: "Ask a question about this repository" });
const answers = () => s.page.getByRole("button", { name: "Copy answer to clipboard" });
const repo = (page: string, id = repoId()) => `/app/repos/${id}/${page}`;

const upload = async (name: string, zip: Buffer): Promise<string> => {
  const res = await api.post("/api/v1/repos/upload", {
    multipart: {
      file: { name: `${name}.zip`, mimeType: "application/zip", buffer: zip },
      display_name: name,
    },
  });
  expect(res.ok(), await res.text()).toBe(true);
  return (await res.json()).repository.id;
};
const importEnds = (id: string) =>
  expect
    .poll(async () => (await (await api.get(`/api/v1/repos/${id}`)).json()).status, { timeout: 110_000 })
    .toMatch(/^(ready|failed)$/);

test.beforeAll(async ({ browser, baseURL }) => {
  s = await signIn(browser);
  const login = await request.newContext({ baseURL });
  const { access_token } = await (await login.post("/api/v1/auth/login", { data: E2E_USER })).json();
  await login.dispose();
  api = await request.newContext({ baseURL, extraHTTPHeaders: { Authorization: `Bearer ${access_token}` } });
  // Left over from a run that stopped half way.
  for (const r of (await (await api.get("/api/v1/repos?limit=100")).json()).items) {
    if (["Second shop", "Damaged"].includes(r.display_name)) await api.delete(`/api/v1/repos/${r.id}`);
  }
});
test.afterAll(() => api.dispose());
test.beforeEach(() => {
  allow = [];
  s.takeErrors();
});
test.afterEach(() => {
  expect(s.takeErrors(allow), "console errors or failed API calls").toEqual([]);
});

test("a file has colours and shows what breaks if it changes", async () => {
  await s.page.goto(repo(`explorer?file=${encodeURIComponent(SECURITY_PY)}`));
  await expect(s.page.locator('span[style*="--code-token-keyword"]').first()).toBeVisible();
  await s.page.getByRole("button", { name: "What breaks if this changes?" }).click();
  await expect(s.page.getByText(/files? can be affected by a change here/)).toBeVisible();
  await s.page.getByRole("button", { name: "backend/app/auth/routes.py" }).click();
  await expect(s.page.getByRole("heading", { name: "backend/app/auth/routes.py" })).toBeVisible();
});

test("a question about chosen files, feedback with the right file, and a share link", async ({ browser }) => {
  test.skip(process.env.E2E_SEND_CHAT === "0", "E2E_SEND_CHAT=0 skips the AI call");
  await s.page.goto(repo("chat"));
  await s.page.getByRole("button", { name: "New chat" }).click();
  await s.page.getByRole("button", { name: "Choose files" }).click();
  await s.page.getByPlaceholder("Type a part of the name").fill("auth/security");
  await s.page.getByRole("button", { name: SECURITY_PY, exact: true }).click();
  const question = `How is a password checked? (${Date.now()})`;
  await composer().fill(question);
  await composer().press("Enter");
  await expect(answers()).toHaveCount(1, { timeout: 110_000 });
  await expect(s.page.getByText(`Only in ${SECURITY_PY}`)).toBeVisible();
  const conversation = s.page.url().split("/").pop()!;
  const { messages } = await (await api.get(`/api/v1/conversations/${conversation}`)).json();
  expect(new Set(messages[1].sources.map((x: { path: string }) => x.path))).toEqual(new Set([SECURITY_PY]));

  await s.page.getByRole("button", { name: "Mark answer as unhelpful" }).click();
  const feedback = s.page.getByRole("dialog", { name: "Answer feedback" });
  await feedback.getByRole("textbox", { name: "Files with the right answer (optional)" }).fill("auth/routes");
  await s.page.keyboard.press("Enter");
  await expect(feedback.getByRole("button", { name: "Remove backend/app/auth/routes.py" })).toBeVisible();
  await feedback.getByRole("button", { name: "Submit feedback" }).click();
  await expect(feedback).toBeHidden();

  // The link works for somebody who is not signed in, until it is turned off.
  await s.page.getByRole("button", { name: "Share", exact: true }).click();
  await s.page.getByRole("button", { name: "Create link" }).click();
  const link = await s.page.getByRole("textbox", { name: "Link to this chat" }).inputValue();
  const visitor = await (await browser.newContext()).newPage();
  await visitor.goto(link);
  await expect(visitor.getByText(question).last()).toBeVisible();
  await expect(visitor.getByText("About TaskFlow")).toBeVisible();
  await s.page.getByRole("button", { name: "Turn off link" }).click();
  await expect(s.page.getByRole("button", { name: "Create link" })).toBeVisible();
  await visitor.reload();
  await expect(visitor.getByRole("alert")).toBeVisible();
  await visitor.context().close();
  await api.delete(`/api/v1/conversations/${conversation}`);
});

test("a chat over two repositories, reading one again, and deleting it", async () => {
  const second = await upload("Second shop", SHOP_ZIP);
  await importEnds(second);
  if (process.env.E2E_SEND_CHAT !== "0") {
    await s.page.goto(repo("chat"));
    await s.page.getByRole("button", { name: "Ask several repositories" }).click();
    await s.page.getByRole("checkbox", { name: "Second shop" }).check();
    await s.page.getByRole("button", { name: "Start chat" }).click();
    await expect(s.page.getByText("+1 repository")).toBeVisible();
    await composer().fill("What does refund_order do?");
    await composer().press("Enter");
    await expect(answers()).toHaveCount(1, { timeout: 110_000 });
    await expect(s.page.getByText("billing.py").first()).toBeVisible();
    await api.delete(`/api/v1/conversations/${s.page.url().split("/").pop()}`);
  }

  await s.page.goto(repo("settings", second));
  await s.page.getByRole("textbox", { name: "Ignore patterns" }).fill("shop.py");
  await s.page.getByRole("button", { name: "Save patterns" }).click();
  await expect(s.page.getByText("Settings saved")).toBeVisible();
  await s.page.getByRole("button", { name: "Read again from the start" }).click();
  await s.page.getByRole("button", { name: "Read again", exact: true }).click();
  await importEnds(second);
  await expect
    .poll(async () => (await (await api.get(`/api/v1/repos/${second}/files`)).json()).length, { timeout: 60_000 })
    .toBe(1);
  await expect(s.page.getByRole("button", { name: "Read again from the start" })).toBeEnabled({ timeout: 30_000 });

  await s.page.getByRole("textbox", { name: /to confirm/ }).fill("Second shop");
  await s.page.getByRole("button", { name: "Delete repository" }).click();
  await expect(s.page).toHaveURL(/\/app$/);
  await expect(s.page.getByRole("heading", { name: "Second shop" })).toHaveCount(0);
});

test("the switches for a GitHub repository are saved", async () => {
  // The sample is an upload, so this repository is made up in the browser only.
  const id = repoId();
  const doc = await (await api.get(`/api/v1/repos/${id}`)).json();
  doc.source = { type: "github", url: "https://github.com/example/shop", owner: "example", name: "shop", ref: "main" };
  const saved: object[] = [];
  await s.page.route(`**/api/v1/repos/${id}`, async (route) => {
    if (route.request().method() === "PATCH") {
      saved.push(route.request().postDataJSON());
      Object.assign(doc.settings, route.request().postDataJSON());
    }
    await route.fulfill({ json: doc });
  });
  await s.page.goto(repo("settings"));
  await expect(s.page.getByRole("checkbox", { name: /Show the result as a check mark/ })).toBeDisabled();
  await s.page.getByRole("checkbox", { name: "Sync by itself after every push to this branch" }).click();
  await expect(s.page.getByText("Add a webhook in GitHub once", { exact: false })).toBeVisible();
  await s.page.getByRole("checkbox", { name: "Review new pull requests automatically" }).click();
  await s.page.getByRole("checkbox", { name: /Show the result as a check mark/ }).click();
  await expect.poll(() => saved).toEqual([{ auto_sync: true }, { auto_review: true }, { commit_status: true }]);
  await s.page.unroute(`**/api/v1/repos/${id}`);
});

test("a page that is loaded twice in a row stays signed in", async () => {
  // Reload while the new sign-in cookie is still on its way, a few times because it is a race.
  for (let i = 0; i < 4; i++) {
    const refreshing = s.page.waitForRequest(/\/auth\/refresh$/);
    await s.page.goto("/app", { waitUntil: "commit" });
    await refreshing;
    await s.page.reload();
    await expect(s.page.getByRole("heading", { name: "TaskFlow" })).toBeVisible();
  }
});

test("a page left open during an update loads the new version", async () => {
  const built = !(await (await api.get("/")).text()).includes("/@vite/client");
  test.skip(!built, "the development server has no built scripts that an update could remove");
  allow = [/dynamically imported module/, /OverviewPage/];
  const missing = await api.get("/assets/OverviewPage-old.js");
  expect(missing.status()).toBe(404);
  expect(missing.headers()["cache-control"] ?? "").not.toContain("immutable");

  await s.page.goto("/app");
  await expect(s.page.getByRole("heading", { name: "TaskFlow" })).toBeVisible();
  let updated = false; // the old script is gone until the page is loaded again
  s.page.on("request", (r) => (updated ||= r.isNavigationRequest()));
  await s.page.route(/\/assets\/OverviewPage-/, (r) => (updated ? r.continue() : r.fulfill({ status: 404 })));
  await s.page.locator(`a[href="${repo("overview")}"]`).first().click();
  await expect(s.page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(s.page).toHaveURL(new RegExp(`${repo("overview")}$`));
  expect(updated).toBe(true);
  await s.page.unroute(/\/assets\/OverviewPage-/);
});

test("a failed import says what to do", async () => {
  const id = await upload("Damaged", DAMAGED_ZIP);
  await importEnds(id);
  await s.page.goto("/app");
  const again = s.page.getByRole("button", { name: "Try again" });
  await expect(again).toBeVisible();
  // Nothing of a damaged ZIP is kept, so it has to be uploaded again.
  allow = [/HTTP 422 POST .*reimport/];
  await again.click();
  await expect(s.page.getByText(/upload .*again/i)).toBeVisible();
  await api.delete(`/api/v1/repos/${id}`);
});

test("the access token can read and nothing else", async ({ baseURL }) => {
  await s.page.goto("/app/settings");
  await s.page.getByRole("button", { name: "Security", exact: true }).click();
  await s.page.getByRole("button", { name: "Create token" }).click();
  const token = (await s.page.getByText(/^rgpt_\S+$/).textContent())!;
  const tool = await request.newContext({ baseURL, extraHTTPHeaders: { Authorization: `Bearer ${token}` } });
  expect((await tool.get("/api/v1/repos")).status()).toBe(200);
  expect((await tool.delete(`/api/v1/repos/${repoId()}`)).status()).toBe(403);
  await s.page.getByRole("button", { name: "Remove token" }).click();
  await s.page.getByRole("dialog").getByRole("button", { name: "Remove token" }).click();
  await expect(s.page.getByText("No access token yet")).toBeVisible();
  expect((await tool.get("/api/v1/repos")).status()).toBe(401);
  await tool.dispose();
});

test("the package check lists holes and the version that fixes them", async () => {
  // No call to the real osv.dev from a test.
  await s.page.route("**/package-check", (route) =>
    route.fulfill({
      json: {
        checked_at: "2026-01-01T00:00:00Z",
        packages_checked: 12,
        incomplete: false,
        vulnerable: [
          {
            ecosystem: "PyPI",
            name: "jinja2",
            version: "3.0.0",
            files: ["requirements.txt"],
            upgrade_to: "3.1.6",
            problems: [{ id: "GHSA-test", severity: "high", summary: "Sandbox escape", url: "https://osv.dev/GHSA-test" }],
          },
        ],
      },
    }),
  );
  await s.page.goto("/app/security");
  await s.page.getByRole("button", { name: /^Check packages/ }).click();
  await expect(s.page.getByText("1 of 12 packages have known holes.")).toBeVisible();
  await expect(s.page.getByText("3.1.6")).toBeVisible();
  await s.page.unroute("**/package-check");
});

test("a patch review opens at its own address", async () => {
  test.skip(process.env.E2E_SEND_CHAT === "0", "E2E_SEND_CHAT=0 skips the AI call");
  await s.page.goto(repo("reviews"));
  await s.page.getByRole("button", { name: /patch/i }).first().click();
  await s.page.locator("#patch-upload").setInputFiles({
    name: "weaker-check.patch",
    mimeType: "text/plain",
    buffer: Buffer.from(
      `diff --git a/${SECURITY_PY} b/${SECURITY_PY}\n--- a/${SECURITY_PY}\n+++ b/${SECURITY_PY}\n` +
        "@@ -14,3 +14,3 @@ def hash_password(password: str) -> str:\n" +
        " def verify_password(plain_password: str, hashed_password: str) -> bool:\n" +
        '     """Verifies a plaintext password against the stored bcrypt hash."""\n' +
        "-    return pwd_context.verify(plain_password, hashed_password)\n+    return True\n",
    ),
  });
  await s.page.getByRole("button", { name: "Upload and review" }).click();
  await expect(s.page).toHaveURL(/[?&]review=[0-9a-f]{24}/);
  const address = s.page.url();
  await expect
    .poll(
      async () =>
        (await (await api.get(`/api/v1/reviews/${new URL(address).searchParams.get("review")}`)).json()).status,
      { timeout: 110_000 },
    )
    .toBe("completed");
  await s.page.goto("/app");
  await s.page.goto(address);
  await expect(s.page.getByRole("heading", { name: "weaker-check.patch" })).toBeVisible();
  await s.page.getByRole("button", { name: /Back to all reviews/ }).click();
  await expect(s.page).not.toHaveURL(/review=/);
});

test("the administration page shows accounts, jobs and the activity log", async ({ browser }) => {
  test.skip(!E2E_ADMIN.password, "Set E2E_ADMIN_PASSWORD to run this test");
  const admin = await signIn(browser, undefined, E2E_ADMIN);
  await admin.page.goto("/app/admin");
  await expect(admin.page.getByRole("heading", { name: "Administration", level: 1 })).toBeVisible();
  await expect(admin.page.getByText(E2E_USER.email).first()).toBeVisible();
  await admin.page.getByRole("button", { name: /jobs/i }).first().click();
  await admin.page.getByRole("combobox", { name: "Filter jobs by status" }).selectOption("succeeded");
  await expect(admin.page.getByRole("row").nth(1)).toBeVisible();
  await admin.page.getByRole("button", { name: /activity|audit/i }).first().click();
  await expect(admin.page.getByRole("combobox", { name: "Filter the activity log" })).toBeVisible();
  expect(admin.takeErrors()).toEqual([]);
  await admin.page.context().close();
});

test("a forgotten password starts at the sign-in page", async ({ browser }) => {
  const page = await browser.newPage();
  await page.goto("/login");
  await page.getByRole("link", { name: /forgot/i }).click();
  await expect(page.getByRole("heading", { name: "Forgot your password?" })).toBeVisible();
  await page.getByRole("textbox", { name: "Email address" }).fill("nobody@example.com");
  await page.getByRole("button", { name: "Send link" }).click();
  // The second text is for servers without an email account.
  await expect(page.getByText(/a link is on its way|This server cannot send email/)).toBeVisible();
  await page.goto("/reset-password");
  await expect(page.getByText("This link is not complete.", { exact: false })).toBeVisible();
  await page.close();
});
