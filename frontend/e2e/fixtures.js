// Routes here cover page requests. Tests can register higher-priority mocks, and the
// integrated suite forwards API calls to its scripted FastAPI server on loopback.
// The default allows Google Fonts. Use local-only mode for offline regression runs.
const base = require("@playwright/test");

const LOCAL = /^http:\/\/127\.0\.0\.1:\d+\//;
const FONTS = /^https:\/\/fonts\.(googleapis|gstatic)\.com\//;

const test = base.test.extend({
  unmockedApiCalls: async ({}, use) => {
    await use([]);
  },
  page: async ({ page, unmockedApiCalls }, use) => {
    // Registered first, so routes added by a test take precedence over it.
    await page.route("**/*", (route) => {
      const url = route.request().url();
      if (new URL(url).pathname.startsWith("/api/")) {
        unmockedApiCalls.push(url);
        return route.fulfill({ status: 503, json: { detail: "Unmocked API request in a browser test." } });
      }
      if (LOCAL.test(url) || (process.env.WRITEWISE_LOCAL_ONLY !== "1" && FONTS.test(url))) return route.continue();
      return route.abort();
    });
    // The app asks once whether Smart Dictation is available. By default it is not, as on a server
    // without DICTATION_ENABLED; dictation tests override this route.
    await page.route("**/api/dictation/status", (route) =>
      route.fulfill({ json: { available: false, cleanup_available: false, mock: false } }));
    // It also asks whether Conversation Studio is available. By default it is, as on a configured server;
    // security.spec.js overrides this route.
    await page.route("**/api/conversation/status", (route) => route.fulfill({ json: { available: true, mock: false } }));
    await use(page);
    // Every API call a test makes must have been mocked on purpose.
    base.expect(unmockedApiCalls, "unmocked /api requests").toEqual([]);
  },
});

/** Fulfils a JSON route, optionally after a delay so loading states can be observed. */
function respond(route, { status = 200, json, delay = 0 }) {
  const send = () => route.fulfill({ status, json }).catch(() => {});
  return delay ? new Promise((resolve) => setTimeout(() => resolve(send()), delay)) : send();
}

module.exports = { test, expect: base.expect, respond };
