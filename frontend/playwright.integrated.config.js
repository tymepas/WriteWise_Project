// Both features together: the production build in a real browser, the real backend, fake providers and a fake microphone.
// Run with `npm run test:integrated`. Needs the Python environment; set PYTHON if it is not ../.venv.
const fs = require("fs");
const path = require("path");
const { defineConfig } = require("@playwright/test");
const base = require("./playwright.config");

const root = path.resolve(__dirname, "..");
const venv = [path.join(root, ".venv", "Scripts", "python.exe"), path.join(root, ".venv", "bin", "python")].find((p) => fs.existsSync(p));
const python = process.env.PYTHON || venv || "python";
const PORT = Number(process.env.INTEGRATED_PORT || 8123);

module.exports = defineConfig({
  ...base,
  testDir: "./e2e-integrated",
  // One server holds one script at a time.
  fullyParallel: false,
  workers: 1,
  webServer: [
    { ...base.webServer, reuseExistingServer: false },
    {
      command: `"${python}" -I "${path.join(root, "backend", "tests", "integrated_server.py")}"`,
      url: `http://127.0.0.1:${PORT}/test/calls`,
      reuseExistingServer: false, // another process on this port might be the real application
      env: { INTEGRATED_PORT: String(PORT), PYTHON_DOTENV_DISABLED: "1" },
    },
  ],
});
