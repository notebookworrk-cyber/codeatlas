import { test } from "@playwright/test";

const sizes = [
  { name: "1280x800", width: 1280, height: 800 },
  { name: "1440x900", width: 1440, height: 900 },
  { name: "1920x1080", width: 1920, height: 1080 },
];

test("capture first-launch screenshots at required resolutions", async ({ page }) => {
  for (const size of sizes) {
    await page.setViewportSize({ width: size.width, height: size.height });
    await page.goto("/");
    await page.waitForSelector('h1');
    await page.screenshot({
      path: `../screenshots/m0-onboarding-${size.name}.png`,
      fullPage: false,
    });
  }
});
