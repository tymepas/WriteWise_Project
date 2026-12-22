// The response headers that vercel.json sets for every page of a deployment.
//
// The local server for browser tests (serve-build.js) sends the same headers, so every browser test runs under the
// Content-Security-Policy and Permissions-Policy that visitors get. The policy lists the build's inline scripts by
// their hash; problems() reports a script the policy does not allow, or a hash that no longer matches anything,
// so a changed inline script cannot go unnoticed.
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");

const CONFIG = path.resolve(__dirname, "..", "..", "vercel.json");

function pageHeaders() {
  const config = JSON.parse(fs.readFileSync(CONFIG, "utf8"));
  const rule = (config.headers || []).find((entry) => entry.source === "/(.*)");
  return Object.fromEntries(((rule && rule.headers) || []).map(({ key, value }) => [key, value]));
}

function inlineScriptHashes(html) {
  const hashes = [];
  for (const [, attributes, body] of html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)) {
    if (/\ssrc\s*=/.test(attributes) || !body.trim()) continue;
    hashes.push(`sha256-${crypto.createHash("sha256").update(body, "utf8").digest("base64")}`);
  }
  return hashes;
}

/** What is wrong between the built page and the policy; an empty list when nothing is. */
function problems(buildDir) {
  const found = [];
  const headers = pageHeaders();
  const policy = headers["Content-Security-Policy"];
  if (!policy) return ["vercel.json sets no Content-Security-Policy for pages"];
  const scripts = (policy.split(";").map((part) => part.trim()).find((part) => part.startsWith("script-src ")) || "");
  if (/'unsafe-inline'|'unsafe-eval'/.test(scripts)) found.push("script-src allows unsafe-inline or unsafe-eval");
  const allowed = [...scripts.matchAll(/'(sha256-[^']+)'/g)].map((match) => match[1]);
  const present = inlineScriptHashes(fs.readFileSync(path.join(buildDir, "index.html"), "utf8"));
  for (const hash of present) if (!allowed.includes(hash)) found.push(`inline script not allowed by the policy: '${hash}'`);
  for (const hash of allowed) if (!present.includes(hash)) found.push(`the policy allows a script the page does not contain: '${hash}'`);
  if (!/microphone=\(self\)/.test(headers["Permissions-Policy"] || "")) found.push("Permissions-Policy does not limit the microphone to this site");
  return found;
}

module.exports = { pageHeaders, inlineScriptHashes, problems };
