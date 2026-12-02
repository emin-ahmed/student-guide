import { defineConfig, devices } from "@playwright/test";

// All backend calls are mocked with page.route in the specs; no API server is needed.
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  reporter: "list",
  use: { baseURL: "http://localhost:3001" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npm run dev",
    url: "http://localhost:3001/ar",
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
