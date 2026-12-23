import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, devices } from "@playwright/test";

// package.json sets "type": "module", so __dirname is not defined here.
const here = path.dirname(fileURLToPath(import.meta.url));

// The end-to-end test drives the real app: the engine API serves the static
// frontend from ../public, so one process is the whole stack.
//
// The interpreter is taken from ECOLENS_PYTHON when CI sets it, otherwise a
// local .venv is used if there is one, otherwise `python3`.
const repoRoot = path.resolve(here, "..");
const venvPython = path.join(repoRoot, ".venv", "bin", "python");
const python =
  process.env.ECOLENS_PYTHON || (existsSync(venvPython) ? venvPython : "python3");

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["line"]] : [["list"]],
  use: {
    baseURL: "http://127.0.0.1:8010",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `"${python}" -m uvicorn api.index:app --host 127.0.0.1 --port 8010`,
    cwd: repoRoot,
    url: "http://127.0.0.1:8010/api/ready",
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    env: {
      ECOLENS_ENV: "development",
      ECOLENS_LOG_LEVEL: "WARNING",
    },
  },
});
