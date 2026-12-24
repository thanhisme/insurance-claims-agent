import { defineConfig } from "vitest/config";

/** Unit tests of the code in lib/; the browser tests in e2e/ belong to Playwright. */
export default defineConfig({
  test: { include: ["lib/**/*.test.ts"], environment: "node" },
});
