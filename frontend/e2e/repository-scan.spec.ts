import { expect, test } from "@playwright/test";
import { resolve } from "node:path";

const fixture = resolve("..", "fixtures", "01-python-basic");

test("open a local repository, index it, browse files, view source", async ({ page }) => {
  await page.goto("/");

  await page.getByLabel("Repository path").fill(fixture);
  await page.getByRole("button", { name: "Open & index" }).click();

  await page.waitForURL(/\/repo\/[^/]+\/overview/);
  await expect(page.getByRole("heading", { name: "01-python-basic" })).toBeVisible();

  // wait for scan to finish
  await expect(page.getByText("indexed", { exact: false }).first()).toBeVisible({ timeout: 15_000 });

  // navigate to explorer
  await page.getByRole("link", { name: "Repository Explorer" }).click();
  await page.waitForURL(/\/repo\/[^/]+\/explorer/);

  await expect(page.getByRole("button", { name: "main.py" })).toBeVisible();
  await page.getByRole("button", { name: "main.py" }).click();

  await expect(page.getByText("def main").first()).toBeVisible();
  await expect(page.getByText("main.py").first()).toBeVisible();

  // architecture graph
  await page.getByRole("link", { name: "Architecture" }).click();
  await page.waitForURL(/\/repo\/[^/]+\/architecture/);
  await expect(page.getByText("A → B means A depends on B")).toBeVisible();
  await page.getByLabel("Level").selectOption("file");
  await expect(page.getByText("main.py").first()).toBeVisible({ timeout: 10_000 });

  // layout switch must not throw
  await page.getByLabel("Layout").selectOption("force");
  await expect(page.getByText("A → B means A depends on B")).toBeVisible();

  // dependencies + impact
  await page.getByRole("link", { name: "Dependencies" }).click();
  await page.waitForURL(/\/repo\/[^/]+\/dependencies/);
  await expect(page.getByText("Select a file to inspect its dependencies.")).toBeVisible();

  await page.getByRole("link", { name: "Impact Analysis" }).click();
  await page.waitForURL(/\/repo\/[^/]+\/impact/);
  await page.locator("label", { hasText: "lib/util.py" }).getByRole("checkbox").check();
  await page.getByRole("button", { name: "Analyze Change Impact" }).click();
  await expect(page.getByText(/^Direct dependents/)).toBeVisible();
  await expect(page.getByText("main.py").first()).toBeVisible();
  await expect(page.getByText("Static analysis limitations")).toBeVisible();

  // code health
  await page.getByRole("link", { name: "Code Health" }).click();
  await page.waitForURL(/\/repo\/[^/]+\/health/);
  await expect(page.getByText("Language distribution")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Methodology" })).toBeVisible();
  await expect(page.getByText("Lines of code")).toBeVisible();

  // documentation + graph export
  await page.getByRole("link", { name: "Documentation" }).click();
  await page.waitForURL(/\/repo\/[^/]+\/documentation/);
  await expect(page.getByRole("heading", { name: "Documentation" })).toBeVisible();
  await expect(page.getByRole("button", { name: "SVG graph" })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "SVG graph" }).click();
  expect(await download).toBeTruthy();
});
