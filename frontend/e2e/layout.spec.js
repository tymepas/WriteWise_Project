const { test, expect, respond } = require("./fixtures");
const { headerProblems, offscreenElements } = require("./layout");
const mocks = require("./mocks");

// Phones, tablets and common laptop / desktop screens (width x height).
const VIEWPORTS = [
  [320, 640], [375, 812], [390, 844], [430, 932],
  [768, 1024], [900, 900], [1024, 768],
  [1280, 720], [1366, 768], [1440, 900], [1600, 900], [1920, 1080], [2560, 1440],
];
const DESKTOPS = VIEWPORTS.filter(([width]) => width >= 1024);

const box = (locator) => locator.evaluate((el) => {
  const r = el.getBoundingClientRect();
  return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height };
});

for (const [width, height] of VIEWPORTS) {
  test(`header and page fit at ${width}x${height} in both studios`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    for (const studio of ["writing", "conversation"]) {
      await page.getByTestId(`studio-${studio}`).click();
      await expect(page.getByTestId(`studio-panel-${studio}`)).toBeVisible();
      await expect.poll(() => headerProblems(page), { message: `${studio} header` }).toEqual([]);
      expect(await offscreenElements(page), `${studio} page`).toEqual([]);
      await expect(page.getByRole("button", { name: "Writing Studio" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Conversation Studio" })).toBeVisible();
      await expect(page.getByRole("radiogroup", { name: "Theme" })).toBeVisible();
    }
  });
}

test("header order: brand, then Writing and Conversation Studio, then status and theme", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  // The web fonts swap in after load and re-centre the studio switch by a pixel or two. Measuring
  // one button before the swap and the next after it compared two different layouts.
  await page.evaluate(() => document.fonts.ready);
  const writing = await box(page.getByTestId("studio-writing"));
  const conversation = await box(page.getByTestId("studio-conversation"));
  const logo = await box(page.locator(".ww-logo"));
  const status = await box(page.getByTestId("ai-status"));
  const theme = await box(page.getByTestId("theme-switch"));
  // The two studio buttons touch, so allow sub-pixel rounding between them.
  expect(logo.right).toBeLessThan(writing.left);
  expect(writing.right).toBeLessThanOrEqual(conversation.left + 1);
  expect(writing.left).toBeLessThan(conversation.left);
  expect(conversation.right).toBeLessThan(status.left);
  expect(status.right).toBeLessThan(theme.left);
  // The studio switch is centred in the header on desktop.
  const header = await box(page.locator(".site-header"));
  const navCentre = (writing.left + conversation.right) / 2;
  expect(Math.abs(navCentre - (header.left + header.width / 2))).toBeLessThan(40);
});

test("theme buttons are 44px touch targets on phones and still fit", async ({ page }) => {
  for (const width of [320, 375]) {
    await page.setViewportSize({ width, height: 700 });
    await page.goto("/");
    for (const name of ["Light theme", "Dark theme", "Match system theme"]) {
      const target = await box(page.getByRole("radio", { name }));
      expect(target.width).toBeGreaterThanOrEqual(44);
      expect(target.height).toBeGreaterThanOrEqual(44);
    }
    for (const name of ["Writing Studio", "Conversation Studio"]) {
      expect((await box(page.getByRole("button", { name }))).height).toBeGreaterThanOrEqual(44);
    }
    expect(await headerProblems(page)).toEqual([]);
  }
});

for (const [width, height] of DESKTOPS) {
  test(`Conversation Studio inputs are aligned and Generate is on screen at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await page.getByTestId("studio-conversation").click();
    const [received, intent] = await Promise.all(
      [page.locator(".cs-field").nth(0), page.locator(".cs-field").nth(1)].map(box));
    expect(Math.abs(received.top - intent.top)).toBeLessThanOrEqual(1);
    expect(Math.abs(received.height - intent.height)).toBeLessThanOrEqual(1);
    expect((await box(page.getByTestId("cs-intent-input"))).height).toBeGreaterThanOrEqual(270);
    expect((await box(page.getByTestId("cs-generate-btn"))).bottom).toBeLessThanOrEqual(height);
  });
}

// Both studios fill the same shared shell: same width and outer margins, before and after generating.
for (const [width, height] of [[1280, 720], [1440, 900], [1600, 900], [1920, 1080], [2560, 1440]]) {
  test(`both studios share one workspace width and margins at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.route("**/api/conversation/turn", (route) => respond(route, { json: mocks.conversationInitial }));
    await page.goto("/");
    const writing = await box(page.locator("#studio-panel-writing .workspace"));
    const shell = await box(page.locator(".shell"));
    expect(Math.abs(writing.left - shell.left)).toBeLessThanOrEqual(1);
    expect(Math.abs(writing.width - shell.width)).toBeLessThanOrEqual(1);
    expect(Math.abs(writing.left - (width - writing.right))).toBeLessThanOrEqual(1);

    await page.getByTestId("studio-conversation").click();
    for (const selector of [".cs-root", ".cs-inputs", "[data-testid='conversation-guide']"]) {
      const area = await box(page.locator(selector));
      expect(Math.abs(area.left - writing.left), `${selector} left`).toBeLessThanOrEqual(1);
      expect(Math.abs(area.width - writing.width), `${selector} width`).toBeLessThanOrEqual(1);
    }
    const generate = page.getByRole("button", { name: "Generate response" });
    await expect(generate).toBeEnabled();
    expect((await box(generate)).bottom).toBeLessThanOrEqual(height);

    await page.getByTestId("cs-example-btn").click();
    await generate.click();
    await expect(page.getByTestId("cs-reply-text")).toBeVisible();
    const generated = await box(page.getByTestId("cs-workspace"));
    expect(Math.abs(generated.left - writing.left)).toBeLessThanOrEqual(1);
    expect(Math.abs(generated.width - writing.width)).toBeLessThanOrEqual(1);
    // The wide workspace keeps the reply at a comfortable reading width.
    const reply = await page.getByTestId("cs-reply-text").evaluate((el) => {
      const size = parseFloat(getComputedStyle(el).fontSize);
      return el.getBoundingClientRect().width / size;
    });
    expect(reply).toBeLessThanOrEqual(42);
  });
}

test("Writing Studio Generate is on screen without scrolling on 900px and taller screens", async ({ page }) => {
  for (const [width, height] of [[1440, 900], [1600, 900], [1920, 1080]]) {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    expect((await box(page.getByTestId("generate-btn"))).bottom).toBeLessThanOrEqual(height);
  }
});

test("Conversation Studio inputs stack on phones at a usable height", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  const [received, intent] = await Promise.all(
    [page.getByTestId("cs-received-input"), page.getByTestId("cs-intent-input")].map(box));
  expect(intent.top).toBeGreaterThan(received.bottom);
  for (const field of [received, intent]) {
    expect(field.height).toBeGreaterThanOrEqual(150);
    expect(field.height).toBeLessThanOrEqual(812 * 0.4);
  }
  await page.getByTestId("cs-generate-btn").scrollIntoViewIfNeeded();
  await expect(page.getByTestId("cs-generate-btn")).toBeInViewport();
});

test("textareas can be resized vertically", async ({ page }) => {
  await page.goto("/");
  expect(await page.getByTestId("main-input").evaluate((el) => getComputedStyle(el).resize)).toBe("vertical");
  await page.getByTestId("studio-conversation").click();
  for (const id of ["cs-received-input", "cs-intent-input"]) {
    expect(await page.getByTestId(id).evaluate((el) => getComputedStyle(el).resize)).toBe("vertical");
  }
});

test("workflow guides show before generation and leave no gap after it", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.route("**/api/generate", (route) => respond(route, { json: mocks.generateResult }));
  await page.route("**/api/conversation/turn", (route) => respond(route, { json: mocks.conversationInitial }));
  await page.goto("/");

  const guide = page.getByRole("region", { name: "How Writing Studio works" });
  await expect(guide).toBeVisible();
  const gapBefore = await page.evaluate(() =>
    document.querySelector("#studio-panel-writing .workspace-main").getBoundingClientRect().top);
  await page.getByTestId("main-input").fill("Their going to the office tomorow.");
  await page.getByTestId("generate-btn").click();
  await expect(page.getByTestId("output-section")).toBeVisible();
  await expect(page.getByTestId("writing-guide")).toHaveCount(0);
  const gapAfter = await page.evaluate(() =>
    document.querySelector("#studio-panel-writing .workspace-main").getBoundingClientRect().top);
  // The result state tightens the mode bar by a few pixels; the old hidden-guide band was ~40px.
  expect(Math.abs(gapAfter - gapBefore)).toBeLessThanOrEqual(8);

  await page.getByTestId("studio-conversation").click();
  await expect(page.getByRole("region", { name: "How Conversation Studio works" })).toBeVisible();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  await expect(page.getByTestId("cs-reply-text")).toBeVisible();
  await expect(page.getByTestId("conversation-guide")).toHaveCount(0);
});

test("workflow guide entrance animation is off with reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const durations = await page.locator("[data-testid='writing-guide'] .workflow-step").evaluateAll((steps) =>
    steps.map((el) => getComputedStyle(el).animationName));
  expect(durations).toEqual(["none", "none", "none", "none"]);
});

test("the page background covers the whole scrolled document in both themes", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.route("**/api/conversation/turn", (route) => respond(route, { json: mocks.conversationInitial }));
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  await expect(page.getByTestId("cs-reply-text")).toBeVisible();
  for (const theme of ["dark", "light"]) {
    await page.getByTestId(`theme-${theme}`).click();
    await page.mouse.wheel(0, 10000);
    await page.waitForTimeout(300);
    const coverage = await page.evaluate(() => {
      const root = document.querySelector(".app-root");
      const atBottom = document.elementFromPoint(4, window.innerHeight - 2);
      return {
        scrolled: window.scrollY > 0,
        rootReachesEnd: root.getBoundingClientRect().bottom + window.scrollY >= document.documentElement.scrollHeight - 1,
        bottomIsApp: root.contains(atBottom),
      };
    });
    expect(coverage).toEqual({ scrolled: true, rootReachesEnd: true, bottomIsApp: true });
  }
});

test("header still fits while a request is running (longer status text)", async ({ page }) => {
  for (const width of [960, 1024]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await page.route("**/api/conversation/turn", (route) => respond(route, { json: mocks.conversationInitial, delay: 1500 }));
    await page.getByTestId("studio-conversation").click();
    await page.getByTestId("cs-example-btn").click();
    await page.getByTestId("cs-generate-btn").click();
    await expect(page.getByTestId("ai-status")).toHaveText("WriteWise is working...");
    expect(await headerProblems(page)).toEqual([]);
    await expect(page.getByTestId("cs-reply-text")).toBeVisible();
  }
});

test("conversation and writing results fit on a 375px phone", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.route("**/api/conversation/turn", (route) => respond(route, { json: mocks.conversationInitial }));
  await page.route("**/api/generate", (route) => respond(route, { json: mocks.generateResult }));
  await page.goto("/");
  await page.getByTestId("main-input").fill("Their going to the office tomorow.");
  await page.getByTestId("generate-btn").click();
  await expect(page.getByTestId("output-section")).toBeVisible();
  expect(await offscreenElements(page)).toEqual([]);

  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  await expect(page.getByTestId("cs-reply-text")).toBeVisible();
  expect(await offscreenElements(page)).toEqual([]);
});
