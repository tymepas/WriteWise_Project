// Preserve interactive watch mode without forcing it on CI or explicit single runs.
const args = process.argv.slice(2);
if (process.stdout.isTTY && !process.env.CI && !args.some((arg) => /^--(?:no-)?watch/.test(arg))) {
  args.push("--watch");
}
require("jest").run(args);
