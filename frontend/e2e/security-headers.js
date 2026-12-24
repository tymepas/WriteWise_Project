// Narrow release check for WriteWise's generated page, not a general HTML sanitizer.
// Review changes to these pins independently of the build and deployment config.
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

const CONFIG = path.resolve(__dirname, "../../vercel.json");
const APPROVED_SCRIPTS = [
  "sha256-QFPQVbeyXKIeV46k93WqgNMtAwxoOZLcuCifQkdouYY=",
  "sha256-cFviuiBLqgY3hzplOgHnCFg577BJA7YLz3MkAp7Kb9I=",
];
const APPROVED_HEADERS = {
  "Content-Security-Policy": [
    "default-src 'self'",
    "script-src 'self' " + APPROVED_SCRIPTS.map((hash) => "'" + hash + "'").join(" "),
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data:",
    "connect-src 'self'",
    "media-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; "),
  "Permissions-Policy": "microphone=(self), camera=(), geolocation=(), payment=(), usb=(), display-capture=()",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Cross-Origin-Opener-Policy": "same-origin",
};

function readConfig() {
  return JSON.parse(fs.readFileSync(CONFIG, "utf8"));
}

function pageHeaders(config = readConfig()) {
  const rule = config.headers?.find((entry) => entry.source === "/(.*)");
  return Object.fromEntries((rule?.headers ?? []).map(({ key, value }) => [key, value]));
}

function inlineScriptHashes(html) {
  return Array.from(html.matchAll(/<script>([\s\S]*?)<\/script>/g), ([, body]) =>
    "sha256-" + crypto.createHash("sha256").update(body).digest("base64"));
}

// Only line endings and Vite's two eight-character asset fingerprints may vary.
// Pinning the entire reviewed shell rejects *any* extra markup, including handlers,
// encoded URLs, base tags and ambiguous script syntax, without parsing arbitrary HTML.
const APPROVED_SHELL = "d3da0022bedb2695fa3f759f9a15ef4c23f6fa03df080e98c311be4b52070a6f";

function validate(config, html, hasAsset) {
  const errors = [];
  const rules = config.headers;
  const entries = rules?.[0]?.headers;
  if (!Array.isArray(rules) || rules.length !== 1 || rules[0]?.source !== "/(.*)" ||
      Object.keys(rules[0]).length !== 2 || !Array.isArray(entries) ||
      entries.length !== Object.keys(APPROVED_HEADERS).length ||
      entries.some((entry) => !entry || Object.keys(entry).length !== 2)) {
    errors.push("Expected one unconditional global rule with six unique security headers");
  } else {
    // Exact comparison also rejects duplicate directives, fallbacks and extra sources.
    const headers = pageHeaders(config);
    for (const [key, value] of Object.entries(APPROVED_HEADERS)) {
      if (headers[key] !== value) errors.push("Missing or unapproved " + key);
    }
  }

  const hashes = inlineScriptHashes(html);
  if (hashes.length !== APPROVED_SCRIPTS.length || hashes.some((h, i) => h !== APPROVED_SCRIPTS[i])) {
    errors.push("Expected only the approved error handler and theme bootstrap, in order");
  }
  // Removing the source module tag can leave CR CR LF on Windows. Keep bare CRs significant.
  const shell = html.replace(/\r+\n/g, "\n").replace(/\/assets\/index-[\w-]{8}\.(js|css)/g, "/assets/index-HASH.$1");
  if (crypto.createHash("sha256").update(shell).digest("hex") !== APPROVED_SHELL) {
    errors.push("Unexpected generated HTML structure or content");
  }
  const modulePath = html.match(/<script type="module" crossorigin src="\/(assets\/index-[\w-]{8}\.js)"><\/script>/)?.[1];
  const stylesheet = html.match(/<link rel="stylesheet" crossorigin href="\/(assets\/index-[\w-]{8}\.css)">/)?.[1];
  if (!modulePath || !hasAsset(modulePath)) errors.push("Missing application module");
  if (!stylesheet || !hasAsset(stylesheet)) errors.push("Missing stylesheet");
  return errors;
}

function problems(buildDir, config = readConfig()) {
  const html = fs.readFileSync(path.join(buildDir, "index.html"), "utf8");
  return validate(config, html, (name) => {
    const file = fs.lstatSync(path.join(buildDir, name), { throwIfNoEntry: false });
    return file?.isFile() && file.size > 0;
  });
}

module.exports = { pageHeaders, inlineScriptHashes, problems, validate };

if (require.main === module) {
  const failures = problems(path.resolve(__dirname, "../build"));
  if (failures.length) {
    console.error(failures.join("\n"));
    process.exitCode = 1;
  }
}
