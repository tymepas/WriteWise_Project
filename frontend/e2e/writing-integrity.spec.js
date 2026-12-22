// Writing Studio after reliability stages 4 and 5: integrity findings, unchanged text, optional suggestion and
// provider errors, in a real browser against the production build. Every /api answer is a mock.
const { test, expect, respond } = require("./fixtures");
const mocks = require("./mocks");
const { offscreenElements } = require("./layout");

async function generate(page, answer, text = "Job posting: Field Supervisor. Requirements: Hindi and English.") {
  await page.route("**/api/generate", (route) => respond(route, answer));
  await page.goto("/");
  await page.getByTestId("main-input").fill(text);
  await page.getByTestId("generate-btn").click();
}

test("findings are listed under the result, each with what it is, and the result stays usable", async ({ page }) => {
  await generate(page, { json: mocks.generateWithFindings });
  const region = page.getByRole("region", { name: "Check before you use this" });
  await expect(region).toBeVisible();
  const items = region.getByRole("listitem");
  await expect(items).toHaveCount(3);
  await expect(items.nth(0)).toContainText("Differs from your text");
  await expect(items.nth(0)).toContainText("In your text: “5 years leading field interview teams”");
  await expect(items.nth(1)).toContainText("Not in your text");
  await expect(items.nth(1)).toContainText("The result says \"fluent\" about you.");
  await expect(items.nth(2)).toContainText("May have changed");
  await expect(page.getByTestId("integrity-footnote")).toContainText("They can be wrong and they can miss changes");
  // The text is shown as generated and can still be copied and regenerated; no suggestion was sent, so none is shown.
  await expect(page.getByTestId("output-card")).toContainText("I am fluent in both Hindi and English");
  await expect(page.getByTestId("copy-btn")).toBeEnabled();
  await expect(page.getByTestId("regenerate-btn")).toBeEnabled();
  await expect(page.getByTestId("eval-suggestion")).toHaveCount(0);
  await expect(page.getByTestId("main-input")).toHaveValue("Job posting: Field Supervisor. Requirements: Hindi and English.");
});

test("a result without findings shows no findings and no claim that it was checked", async ({ page }) => {
  await generate(page, { json: mocks.generateResult });
  await expect(page.getByTestId("output-card")).toBeVisible();
  await expect(page.getByTestId("integrity-findings")).toHaveCount(0);
  await expect(page.getByTestId("unchanged-note")).toHaveCount(0);
  expect(await page.getByTestId("output-section").innerText()).not.toMatch(/verified|no issues|nothing found/i);
});

test("a text that needed no change comes back with a note that says so", async ({ page }) => {
  await generate(page, { json: mocks.generateUnchanged }, mocks.generateUnchanged.output);
  await expect(page.getByTestId("unchanged-note")).toHaveText("Nothing was changed: this is your text as you wrote it.");
  await expect(page.getByTestId("output-card")).toHaveText(mocks.generateUnchanged.output);
  await expect(page.getByTestId("integrity-findings")).toHaveCount(0);
});

for (const theme of ["light", "dark"]) {
  for (const [width, height] of [[1366, 900], [375, 812]]) {
    test(`findings fit the ${theme} theme at ${width}px and use its warning colours`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await generate(page, { json: mocks.generateWithFindings });
      await page.getByTestId(`theme-${theme}`).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      const region = page.getByTestId("integrity-findings");
      await region.scrollIntoViewIfNeeded();
      await expect(region).toBeVisible();
      expect(await offscreenElements(page)).toEqual([]);
      const colours = await region.evaluate((el) => {
        const root = getComputedStyle(document.documentElement);
        const probe = document.createElement("div");
        document.body.appendChild(probe);
        const as = (token, property) => {
          probe.style[property] = root.getPropertyValue(token);
          return getComputedStyle(probe)[property];
        };
        const expected = { background: as("--warn-bg", "backgroundColor"), title: as("--warn", "color"), text: as("--text-2", "color") };
        probe.remove();
        return {
          expected,
          background: getComputedStyle(el).backgroundColor,
          title: getComputedStyle(el.querySelector(".integrity-title")).color,
          text: getComputedStyle(el.querySelector(".integrity-message")).color,
          box: el.getBoundingClientRect().width, inner: el.scrollWidth,
        };
      });
      expect(colours.background).toBe(colours.expected.background);
      expect(colours.title).toBe(colours.expected.title);
      expect(colours.text).toBe(colours.expected.text);
      expect(colours.inner).toBeLessThanOrEqual(Math.ceil(colours.box) + 1); // nothing is cut off inside the panel
    });
  }
}

for (const [status, detail] of [
  [422, "The AI service declined to process this text. Its automatic filter does this for some texts, sometimes by mistake, and it does not say which part it objected to. Your text has not been changed: you can try again, or reword it slightly."],
  [429, "WriteWise is busy right now. Please try again in a moment."],
  [504, "The AI service took too long to respond. Your text has not been changed. Please try again."],
]) {
  test(`a provider failure (${status}) is explained, the text is kept and nothing is sent again`, async ({ page }) => {
    let requests = 0;
    await page.route("**/api/generate", (route) => {
      requests += 1;
      return respond(route, { status, json: { detail } });
    });
    await page.goto("/");
    await page.getByTestId("main-input").fill("The reports was sent to the client yesterday.");
    await page.getByTestId("generate-btn").click();
    await expect(page.getByText(detail)).toBeVisible();
    await expect(page.getByTestId("main-input")).toHaveValue("The reports was sent to the client yesterday.");
    await expect(page.getByTestId("output-section")).toHaveCount(0);
    await expect(page.getByTestId("generate-btn")).toBeEnabled();
    expect(requests).toBe(1);
  });
}
