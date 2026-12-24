const { test, expect } = require("./fixtures");
const { generateResult } = require("./mocks");

test("the module, stylesheet and icon load locally and unknown API requests fail closed", async ({ page, request, baseURL }) => {
  const errors = [];
  const assets = [];
  page.on("pageerror", (error) => errors.push(error.name));
  page.on("response", (response) => {
    const url = new URL(response.url());
    if (url.origin === baseURL && url.pathname.startsWith("/assets/")) {
      assets.push([url.pathname, response.status(), response.headers()["content-type"]]);
    }
  });
  await page.goto("/");
  await expect(page.getByTestId("main-input")).toBeVisible();
  await expect(page.locator('script[type="module"][src^="/assets/"]')).toHaveCount(1);
  expect(assets).toEqual(expect.arrayContaining([
    [expect.stringMatching(/\.js$/), 200, expect.stringContaining("javascript")],
    [expect.stringMatching(/\.css$/), 200, expect.stringContaining("text/css")],
  ]));
  const icon = await page.locator('link[rel="icon"]').getAttribute("href");
  expect(icon).toBe("/favicon.svg");
  const image = await request.get(icon);
  expect(image.status()).toBe(200);
  expect(image.headers()["content-type"]).toBe("image/svg+xml");
  const missing = await request.get("/api/not-a-route");
  expect(missing.status()).toBe(503);
  expect(missing.headers()["content-type"]).toBe("application/json");
  expect(errors).toEqual([]);
});

for (const mode of ["auto", "grammar", "email", "tone", "rewrite", "paraphrase", "summarize", "expand", "shorten", "humanize", "prompt"]) {
  test("same-origin Writing generation for " + mode, async ({ page, baseURL }) => {
    const sent = [];
    await page.route("**/api/generate", (route) => {
      const req = route.request();
      sent.push([req.method(), req.url(), req.postDataJSON()]);
      return route.fulfill({ json: generateResult });
    });
    await page.goto("/");
    const action = mode === "expand" || mode === "shorten";
    await page.getByTestId("mode-tab-" + (action ? "expand_shorten" : mode)).click();
    if (action) await page.getByTestId("action-" + mode).click();
    const input = "Please confirm the workshop date.";
    await page.getByTestId("main-input").fill(input);
    await page.getByTestId("generate-btn").click();
    await expect(page.getByTestId("output-section")).toBeVisible();
    expect(sent).toEqual([["POST", baseURL + "/api/generate", expect.objectContaining({ mode, input })]]);
  });
}

test("profile preferences survive reload and reach the same-origin variations request", async ({ page, baseURL }) => {
  await page.route("**/api/generate", (route) => route.fulfill({ json: generateResult }));
  await page.goto("/");
  await page.getByTestId("personalization-toggle").click();
  await page.getByTestId("skills-input").fill("Workshop planning");
  await page.reload();
  await page.getByTestId("mode-tab-email").click();
  await page.getByTestId("main-input").fill("Invite the team to a workshop.");
  await page.getByTestId("variations-switch").click();
  const sent = page.waitForRequest(baseURL + "/api/generate");
  await page.getByTestId("generate-btn").click();
  expect((await sent).postDataJSON()).toMatchObject({ skills: "Workshop planning", variations: true });
  await expect(page.getByTestId("output-section")).toBeVisible();
});
