import { defineConfig, devices } from "@playwright/test";

const API_PORT = 8100;
const WEB_PORT = 3100;
const API_URL = `http://localhost:${API_PORT}`;
const WEB_URL = `http://localhost:${WEB_PORT}`;
const IN_CI = Boolean(process.env.CI);

/**
 * Browser tests of the web app against a real API that runs on the sample claims with a fake model (e2e/server).
 * One worker, because both servers keep their state in memory and the tests build on separate claims.
 */
export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.spec.ts",
  workers: 1,
  fullyParallel: false,
  retries: IN_CI ? 1 : 0,
  reporter: IN_CI ? [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]] : "list",
  use: { baseURL: WEB_URL, trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      // The backend's environment holds the claims code; the app starts with an empty state every time.
      command: `uv run --project ../backend uvicorn e2e_app:create_e2e_app --factory --app-dir e2e/server --port ${API_PORT}`,
      url: `${API_URL}/health`,
      reuseExistingServer: !IN_CI,
      env: { CLAIMS_CORS_ORIGINS: WEB_URL },
    },
    {
      // Empty Supabase values select the account picker, whatever .env.local holds.
      command: `npm run build && npm run start -- --port ${WEB_PORT}`,
      url: WEB_URL,
      reuseExistingServer: !IN_CI,
      timeout: 240_000,
      env: { NEXT_PUBLIC_API_URL: API_URL, NEXT_PUBLIC_SUPABASE_URL: "", NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: "" },
    },
  ],
});
