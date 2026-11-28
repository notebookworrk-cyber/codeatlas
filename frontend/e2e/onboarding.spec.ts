import { expect, test } from "@playwright/test";

test("first launch renders a real onboarding screen and app shell", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => consoleErrors.push(err.message));

  await page.goto("/");

  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "See how your code works together." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Open Repository" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Choose folder…" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Open & index" })).toBeDisabled();
  await expect(page.getByText("No repository open").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Open Recent Project" })).toBeVisible();

  // Theme toggle is real and persists.
  const before = await page.evaluate(() => document.documentElement.dataset.theme);
  await page.getByRole("button", { name: /Switch to (light|dark) theme/ }).click();
  const after = await page.evaluate(() => document.documentElement.dataset.theme);
  expect(after).not.toBe(before);

  expect(consoleErrors).toEqual([]);
});

test("backend health is reachable through the dev proxy", async ({ page }) => {
  const response = await page.request.get("http://127.0.0.1:8000/api/health");
  expect(response.status()).toBe(200);
  expect(await response.json()).toMatchObject({ status: "ok", database: "ok" });
});
