// Mutate copies in memory. Never edit the real deployment config or emitted page.
const fs = require("node:fs");
const path = require("node:path");
const { test, expect } = require("@playwright/test");
const { validate, inlineScriptHashes } = require("./security-headers");

const html = fs.readFileSync(path.resolve(__dirname, "../build/index.html"), "utf8");
const approved = require("../../vercel.json");
const present = () => true;

test("approved generated page and headers pass", () => {
  expect(validate(approved, html, present)).toEqual([]);
  expect(inlineScriptHashes(html)).toHaveLength(2);
});

for (const [name, from, to] of [
  ["external script", "</head>", '<script src="https://example.invalid/app.js"></script></head>'],
  ["extra local module", "</head>", '<script type="module" src="/other.js"></script></head>'],
  ["missing module", /<script type="module".*?<\/script>/, ""],
  ["missing inline script", /<script>.*?<\/script>/, ""],
  ["changed inline script", "<script>", "<script>void 0;"],
  ["inline event handler", "<body>", '<body onload="void 0">'],
  ["unsafe URL", "/favicon.svg", "javascript:void(0)"],
  ["entity encoded scheme", "/favicon.svg", "java&#x73;cript:void(0)"],
  ["unexpected base", "<head>", '<head><base href="//example.invalid/">'],
  ["duplicate src", 'src="/assets/', 'src="//example.invalid/x" src="/assets/'],
  ["protocol relative module", 'src="/assets/', 'src="//assets/'],
]) {
  test("reject " + name, () => {
    const changed = html.replace(from, to);
    expect(changed).not.toBe(html);
    expect(validate(approved, changed, present)).not.toEqual([]);
  });
}

test("reject a valid module URL without an actual JS file", () => {
  expect(validate(approved, html, (file) => !file.endsWith(".js"))).toContain("Missing application module");
});

for (const [name, from, to] of [
  ["additional script host", "script-src", "script-src https://example.invalid"],
  ["wildcard scripts", "script-src", "script-src *"],
  ["unsafe inline scripts", "script-src", "script-src 'unsafe-inline'"],
  ["unsafe eval", "script-src", "script-src 'unsafe-eval'"],
  ["duplicate directive", "script-src", "script-src *; script-src"],
  ["separate element policy", "script-src", "script-src-elem *; script-src"],
  ["external connections", "connect-src 'self'", "connect-src *"],
  ["object embeds", "object-src 'none'", "object-src 'self'"],
]) {
  test("reject " + name, () => {
    const config = structuredClone(approved);
    const csp = config.headers[0].headers.find((item) => item.key === "Content-Security-Policy");
    csp.value = csp.value.replace(from, to);
    expect(validate(config, html, present)).toContain("Missing or unapproved Content-Security-Policy");
  });
}

test("reject a modified script even if its hash was replaced in the deployment policy", () => {
  const changed = html.replace("<script>", "<script>void 0;");
  const config = structuredClone(approved);
  const csp = config.headers[0].headers.find((item) => item.key === "Content-Security-Policy");
  csp.value = csp.value.replace(inlineScriptHashes(html)[0], inlineScriptHashes(changed)[0]);
  const errors = validate(config, changed, present);
  expect(errors).toContain("Missing or unapproved Content-Security-Policy");
  expect(errors).toContain("Expected only the approved error handler and theme bootstrap, in order");
});

test("reject duplicate CSP headers and overriding rules", () => {
  const config = structuredClone(approved);
  const rule = config.headers[0];
  rule.headers.push(rule.headers.find((item) => item.key === "Content-Security-Policy"));
  expect(validate(config, html, present)).not.toEqual([]);
  rule.headers.pop();
  config.headers.push({ source: "/", headers: [{ key: "Content-Security-Policy", value: "script-src *" }] });
  expect(validate(config, html, present)).not.toEqual([]);
});

for (const { key } of approved.headers[0].headers) {
  test("reject missing or weakened " + key, () => {
    const config = structuredClone(approved);
    const rule = config.headers[0];
    const header = rule.headers.find((item) => item.key === key);
    header.value = key === "Permissions-Policy" ? header.value.replace("camera=()", "camera=(*)") : "*";
    expect(validate(config, html, present)).not.toEqual([]);
    rule.headers = rule.headers.filter((item) => item.key !== key);
    expect(validate(config, html, present)).not.toEqual([]);
  });
}

// Construct all three fixtures independently of the checkout's line endings.
const lf = html.replaceAll("\r\r\n", "\n").replaceAll("\r\n", "\n");
const crlf = lf.replaceAll("\n", "\r\n");

test("N1 accepts approved LF HTML", () => {
  expect(lf).not.toContain("\r");
  expect(validate(approved, lf, present)).toEqual([]);
});

test("N1 accepts approved CRLF HTML", () => {
  expect(crlf).toContain("\r\n");
  expect(validate(approved, crlf, present)).toEqual([]);
});

test("N1 accepts Vite's extra carriage return after the root element", () => {
  const output = crlf.replace("</div>\r\n", "</div>\r\r\n");
  expect(output).toContain('<div id="root"></div>\r\r\n');
  expect(validate(approved, output, present)).toEqual([]);
});

test("N1 rejects a carriage return inside a line", () => {
  const changed = lf.replace("<body>", "<bo\rdy>");
  expect(changed).toContain("<bo\rdy>");
  expect(validate(approved, changed, present)).toContain("Unexpected generated HTML structure or content");
});
