import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

function git(cwd: string, ...args: string[]): string {
  return execFileSync("git", args, { cwd, encoding: "utf8" }).trim();
}

test("git intelligence works read-only on a real Git repository", async ({ page }) => {
  const root = resolve("test-results", "git-e2e");
  rmSync(root, { recursive: true, force: true });
  mkdirSync(root, { recursive: true });
  git(root, "init", "-b", "main");
  git(root, "config", "user.email", "e2e@example.com");
  git(root, "config", "user.name", "E2E");
  writeFileSync(resolve(root, "core.py"), "X = 1\n");
  writeFileSync(resolve(root, "a.py"), "from core import X\n");
  git(root, "add", ".");
  git(root, "commit", "-m", "initial");
  const first = git(root, "rev-parse", "HEAD");
  writeFileSync(resolve(root, "b.py"), "from a import Y\n");
  git(root, "add", ".");
  git(root, "commit", "-m", "add b");
  const second = git(root, "rev-parse", "HEAD");
  const before = git(root, "status", "--porcelain");

  await page.goto("/");
  await page.getByLabel("Repository path").fill(root);
  await page.getByRole("button", { name: "Open & index" }).click();
  await page.waitForURL(/\/repo\/[^/]+\/overview/);

  await page.getByRole("link", { name: "Git Intelligence" }).click();
  await page.waitForURL(/\/repo\/[^/]+\/git/);

  await expect(page.getByText("main", { exact: false }).first()).toBeVisible();
  await expect(page.getByText("add b").first()).toBeVisible();
  await expect(page.getByText("Commit history")).toBeVisible();

  await page.getByLabel("Base commit").selectOption(first);
  await page.getByLabel("Head commit").selectOption(second);
  await page.getByRole("button", { name: "Compare architecture" }).click();
  await expect(page.getByText("Added modules")).toBeVisible();
  await expect(page.getByText("b.py").first()).toBeVisible();

  // read-only
  expect(git(root, "status", "--porcelain")).toBe(before);
});
