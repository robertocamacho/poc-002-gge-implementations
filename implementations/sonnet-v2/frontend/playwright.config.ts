import { defineConfig } from "@playwright/test";

const port = 8123;

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  fullyParallel: false,
  use: { baseURL: `http://127.0.0.1:${port}` },
  webServer: {
    command: "bash e2e/serve.sh",
    url: `http://127.0.0.1:${port}/api/rooms`,
    reuseExistingServer: false,
    timeout: 30_000,
    env: { PORT: String(port), HOST: "127.0.0.1" },
  },
});
