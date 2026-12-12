import { defineConfig } from "@playwright/test";

const port = 8765;

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  fullyParallel: false,
  reporter: "list",
  use: { baseURL: `http://127.0.0.1:${port}` },
  webServer: {
    // A fresh data directory per run, so the seed is the starting point of every run.
    command: `bash -c 'DATA_DIR="$(mktemp -d)" PORT=${port} exec ../start.sh'`,
    url: `http://127.0.0.1:${port}/api/rooms`,
    reuseExistingServer: false,
    timeout: 30_000,
  },
});
