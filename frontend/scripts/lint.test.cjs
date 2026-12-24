const { test } = require("node:test");
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const path = require("node:path");
const { scripts } = require("../package.json");

const root = path.resolve(__dirname, "..");
const cli = path.join(path.dirname(require.resolve("eslint/package.json")), "bin/eslint.js");
const [command, source, ...options] = scripts.lint.split(/\s+/);

test("production build gates on strict source lint", () => {
  assert.deepEqual([command, source, ...options], ["eslint", "src", "--max-warnings", "0"]);
  assert.match(scripts.build, /^npm run lint && vite build\b/);
});

for (const [name, body, expected] of [
  ["clean component", "useEffect(() => { document.title = title; }, [title]);", null],
  ["missing dependency warning", "useEffect(() => { document.title = title; }, []);", "react-hooks/exhaustive-deps"],
  ["conditional hook", "if (title) useEffect(() => { document.title = title; }, [title]);", "react-hooks/rules-of-hooks"],
]) {
  test(name, () => {
    // Substitute stdin for the directory, retaining the command's options and actual flat config.
    const result = spawnSync(process.execPath, [cli, ...options, "--stdin", "--stdin-filename", "src/Probe.jsx"], {
      cwd: root,
      encoding: "utf8",
      input: 'import { useEffect } from "react"; export function Probe({ title }) { ' + body + ' return null; }',
    });
    assert.equal(result.status, expected ? 1 : 0, result.stdout + result.stderr);
    if (expected) assert.ok(result.stdout.includes(expected), result.stdout);
    if (expected === "react-hooks/exhaustive-deps") assert.match(result.stdout, /0 errors, 1 warning/);
  });
}
