import { defineConfig } from "@playwright/test";

const backendCmd =
  "..\\backend\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000";

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:5173",
    viewport: { width: 1440, height: 900 },
    trace: "on-first-retry",
    channel: "chrome",
    launchOptions: { args: ["--disable-dev-shm-usage"] },
  },
  webServer: [
    {
      command: "npm run dev",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      command: backendCmd,
      url: "http://127.0.0.1:8000/api/health",
      cwd: "..\\backend",
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
  projects: [{ name: "chromium", use: { channel: "chrome" } }],
});
