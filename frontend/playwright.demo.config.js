import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e-demo",
  timeout: 60000,
  workers: 1,
  fullyParallel: false,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:5174",
    channel: "msedge",
    viewport: { width: 1440, height: 1000 },
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: "..\\.venv\\Scripts\\python.exe ..\\scripts\\run_cloud_demo.py",
      url: "http://127.0.0.1:8001/api/health",
      reuseExistingServer: !process.env.CI,
    },
    {
      command: "npm.cmd run dev:demo",
      url: "http://127.0.0.1:5174",
      reuseExistingServer: !process.env.CI,
    },
  ],
});
