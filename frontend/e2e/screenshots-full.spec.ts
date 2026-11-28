import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, type Page } from "@playwright/test";

const SIZES = [
  { name: "1280x800", width: 1280, height: 800 },
  { name: "1440x900", width: 1440, height: 900 },
  { name: "1920x1080", width: 1920, height: 1080 },
];

async function shot(page: Page, name: string): Promise<void> {
  await page.screenshot({ path: `../screenshots/${name}.png`, fullPage: false, animations: "disabled" });
}

function git(cwd: string, ...args: string[]): string {
  return execFileSync("git", args, { cwd, encoding: "utf8" }).trim();
}

test("capture authentic application screenshots at required resolutions", async ({ page }) => {
  mkdirSync(resolve("..", "screenshots"), { recursive: true });
  const root = resolve("test-results", "visual-repo");
  rmSync(root, { recursive: true, force: true });
  mkdirSync(root, { recursive: true });
  git(root, "init", "-b", "main");
  git(root, "config", "user.email", "visual@example.com");
  git(root, "config", "user.name", "Visual");
  mkdirSync(resolve(root, "lib"), { recursive: true });
  writeFileSync(resolve(root, "lib", "util.py"), "def helper() -> int:\n    if True:\n        return 1\n    return 0\n");
  writeFileSync(resolve(root, "main.py"), "from lib.util import helper\n\ndef main() -> int:\n    return helper()\n");
  git(root, "add", ".");
  git(root, "commit", "-m", "initial");
  writeFileSync(resolve(root, "web.ts"), "import { helper } from './main';\nexport const value = helper;\n");
  git(root, "add", ".");
  git(root, "commit", "-m", "add web");

  await page.goto("/");
  await shot(page, "01-onboarding-1440x900");

  await page.getByLabel("Repository path").fill(root);
  await page.getByRole("button", { name: "Open & index" }).click();
  await page.waitForURL(/\/repo\/[^/]+\/overview/);
  await expect(page.getByText("indexed", { exact: false }).first()).toBeVisible({ timeout: 15_000 });

  for (const size of SIZES) {
    await page.setViewportSize({ width: size.width, height: size.height });
    await page.getByRole("link", { name: "Overview" }).click();
    await shot(page, `overview-${size.name}`);

    await page.getByRole("link", { name: "Repository Explorer" }).click();
    await page.getByRole("button", { name: "main.py" }).click();
    await shot(page, `explorer-${size.name}`);

    await page.getByRole("link", { name: "Architecture" }).click();
    await page.getByLabel("Level").selectOption("file");
    await shot(page, `architecture-${size.name}`);

    await page.getByRole("link", { name: "Dependencies" }).click();
    await page.getByRole("button", { name: "main.py" }).first().click();
    await shot(page, `dependencies-${size.name}`);

    await page.getByRole("link", { name: "Impact Analysis" }).click();
    await page.locator("label", { hasText: "lib/util.py" }).getByRole("checkbox").check();
    await page.getByRole("button", { name: "Analyze Change Impact" }).click();
    await expect(page.getByText(/^Direct dependents/)).toBeVisible();
    await shot(page, `impact-${size.name}`);

    await page.getByRole("link", { name: "Git Intelligence" }).click();
    await shot(page, `git-${size.name}`);

    await page.getByRole("link", { name: "Code Health" }).click();
    await shot(page, `health-${size.name}`);

    await page.getByRole("link", { name: "Documentation" }).click();
    await shot(page, `documentation-${size.name}`);

    await page.getByRole("link", { name: "Search" }).click();
    await page.getByRole("textbox", { name: "Search repository" }).fill("helper");
    await expect(page.getByText("results").first()).toBeVisible();
    await shot(page, `search-${size.name}`);
  }

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole("button", { name: /Switch to (light|dark) theme/ }).click();
  await page.getByRole("link", { name: "Overview" }).click();
  await shot(page, "light-theme-overview-1440x900");
});
