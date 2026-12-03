import { expect, test } from "@playwright/test";
import { repoId } from "./env";
import { signIn, type Session } from "./session";

test.describe.configure({ mode: "serial" });

let s: Session;

test.beforeAll(async ({ browser }) => {
  s = await signIn(browser, { width: 390, height: 844 });
});
test.afterEach(() => {
  expect(s.takeErrors(), "console errors or failed API calls").toEqual([]);
});

const noSideScroll = async () =>
  expect(await s.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);

test("menu opens the main pages", async () => {
  await s.page.goto("/app");
  await s.page.getByRole("button", { name: "Toggle mobile navigation" }).click();
  await expect(s.page.getByRole("link", { name: "Security check" })).toBeVisible();
  await noSideScroll();
});

test("chat shows one panel at a time", async () => {
  await s.page.goto(`/app/repos/${repoId()}/chat`);
  await s.page.getByRole("button", { name: "Chats", exact: true }).click();
  await expect(s.page.getByRole("button", { name: "Close", exact: true })).toBeVisible();
  await s.page.getByRole("button", { name: "Close", exact: true }).click();
  await s.page.getByRole("button", { name: "Evidence" }).click();
  await expect(s.page.getByRole("button", { name: "Close evidence" })).toBeVisible();
  await noSideScroll();
});

test("files switch between the list and the code", async () => {
  await s.page.goto(`/app/repos/${repoId()}/explorer`);
  await s.page.getByRole("button", { name: /All files/ }).click();
  await expect(s.page.getByRole("textbox", { name: /Search files/i })).toBeVisible();
  await noSideScroll();
});

for (const page of ["overview", "search", "reviews", "settings"]) {
  test(`${page} fits the screen`, async () => {
    await s.page.goto(`/app/repos/${repoId()}/${page}`);
    await s.page.waitForLoadState("networkidle");
    await noSideScroll();
  });
}
