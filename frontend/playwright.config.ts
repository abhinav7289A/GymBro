import { defineConfig } from "@playwright/test";

// Tests the built app, served by the real backend with a fake Sarvam. Run `npm run build` first.
const port = process.env.E2E_PORT ?? "8010"; // set it to run two test files side by side
const origin = `http://127.0.0.1:${port}`;
const python = process.platform === "win32" ? ".venv\\Scripts\\python.exe" : ".venv/bin/python";

export default defineConfig({
  testDir: "e2e",
  timeout: 25_000,
  workers: 3,
  fullyParallel: true,
  reporter: "list",
  use: {
    baseURL: origin,
    actionTimeout: 5_000,
    channel: "chrome", // the installed Chrome, so no browser download
    viewport: { width: 390, height: 844 },
    screenshot: "only-on-failure",
    launchOptions: { args: ["--use-fake-device-for-media-stream"] },
  },
  webServer: {
    command: `${python} tests/e2e_server.py ${port}`,
    cwd: "../backend",
    url: `${origin}/healthz`,
    reuseExistingServer: false,
  },
});
