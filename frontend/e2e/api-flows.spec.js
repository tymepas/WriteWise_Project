// Generation flows with mocked API responses (intercepted in the browser).
const { test, expect, respond } = require("./fixtures");
const mocks = require("./mocks");
const { headerProblems, offscreenElements } = require("./layout");

test("Conversation Studio: loading, first draft, refinement and undo", async ({ page }) => {
  const requests = [];
  await page.route("**/api/conversation/turn", (route) => {
    const body = route.request().postDataJSON();
    requests.push(body);
    return respond(route, { json: body.instruction ? mocks.conversationRefined : mocks.conversationInitial, delay: 600 });
  });
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  await expect(page.getByTestId("cs-loading")).toBeVisible();
  await expect(page.getByTestId("cs-reply-text")).toHaveText(mocks.INITIAL_REPLY);
  await expect(page.getByTestId("cs-understanding")).toContainText("Confirm completion by Friday");
  await expect(page.getByTestId("cs-ledger")).toContainText("We completed 70 interviews today");
  await expect(page.getByTestId("cs-ai-notes")).toContainText("firm Monday commitment");

  // A suggestion only fills the instruction box; nothing is sent until the user applies it.
  await page.getByRole("button", { name: "Make it shorter" }).first().click();
  await expect(page.getByTestId("cs-instruction-input")).toHaveValue("Make it shorter");
  expect(requests).toHaveLength(1);

  await page.getByTestId("cs-refine-btn").click();
  await expect(page.getByTestId("cs-refining")).toBeVisible();
  await expect(page.getByTestId("cs-reply-text")).toHaveText(mocks.SHORT_REPLY);
  await expect(page.getByTestId("cs-ledger-changes")).toContainText("Keep the reply short");
  expect(requests[1]).toMatchObject({ instruction: "Make it shorter", current_draft: mocks.INITIAL_REPLY });
  expect(requests[1].facts).toEqual(mocks.conversationInitial.facts);

  await page.getByTestId("cs-undo-btn").click();
  await expect(page.getByTestId("cs-reply-text")).toHaveText(mocks.INITIAL_REPLY);
});

test("Conversation Studio: lasting preferences are grouped, kept, replaced on request, and undone", async ({ page }) => {
  const requests = [];
  const answers = [mocks.conversationInitial, mocks.conversationRefined, mocks.conversationGrew, mocks.conversationOverridden];
  await page.route("**/api/conversation/turn", (route) => {
    requests.push(route.request().postDataJSON());
    return respond(route, { json: answers[requests.length - 1] });
  });
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  const ledger = page.getByTestId("cs-ledger");
  await expect(ledger).toContainText("Do not commit to Friday");
  // No empty groups: they appear only when there is something to show.
  await expect(ledger).not.toContainText("Style and length");
  await expect(ledger).not.toContainText("Commitments you made");

  const refine = async (text) => {
    await page.getByTestId("cs-instruction-input").fill(text);
    await page.getByTestId("cs-refine-btn").click();
    await expect(page.getByTestId("cs-history").getByRole("listitem").last()).toHaveText(text);
  };
  const style = ledger.locator(".cs-group", { hasText: "Style and length" });

  await refine("Make it shorter");
  await expect(style.getByRole("listitem")).toHaveText(["Keep the reply short"]);

  await refine("Make it more diplomatic");
  await expect(style.getByRole("listitem")).toHaveText(["Keep the reply short", "Use a diplomatic tone"]);
  await expect(page.getByTestId("cs-reply-text")).toHaveText(mocks.conversationGrew.reply);
  await expect(page.getByTestId("cs-check-warnings")).toContainText("grown from 20 to 30 words");
  // The ledger goes back as plain constraints; the groups are for display only.
  expect(requests[2].constraints).toEqual(mocks.conversationRefined.constraints);
  expect(requests[2]).not.toHaveProperty("constraint_kinds");
  expect(requests).toHaveLength(3);

  await refine("Actually, provide a detailed explanation");
  await expect(style.getByRole("listitem")).toHaveText(["Give a detailed reply"]);
  await expect(page.getByTestId("cs-ledger-changes")).toContainText("Updated constraint");

  await page.getByTestId("cs-undo-btn").click();
  await expect(style.getByRole("listitem")).toHaveText(["Keep the reply short", "Use a diplomatic tone"]);
});

test("Conversation Studio: a picked suggestion is marked, and instructions older than ten turns still reach the server", async ({ page }) => {
  const requests = [];
  await page.route("**/api/conversation/turn", (route) => {
    requests.push(route.request().postDataJSON());
    return respond(route, { json: requests.length === 1 ? mocks.conversationInitial : mocks.conversationRefined });
  });
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  const apply = async (count) => {
    await page.getByTestId("cs-refine-btn").click();
    await expect(page.getByTestId("cs-history").getByRole("listitem")).toHaveCount(count);
  };
  await page.getByRole("button", { name: "Make it shorter" }).first().click();
  await apply(1);
  expect(requests[1]).toMatchObject({ instruction: "Make it shorter", suggested_text: "Make it shorter" });

  for (let n = 2; n <= 12; n += 1) {
    await page.getByTestId("cs-instruction-input").fill(n === 2 ? "Confirm we will finish by Monday" : `Change ${n}`);
    await apply(n);
  }
  const last = requests[requests.length - 1];
  expect(last).not.toHaveProperty("suggested_text");
  expect(last.history).toHaveLength(10);
  expect(last.earlier_instructions).toEqual([{ instruction: "Make it shorter", suggested_text: "Make it shorter" }]);
  expect(last.history[0].instruction).toBe("Confirm we will finish by Monday");
  expect(last.earlier_instructions_omitted).toBe(false);
});

test("Conversation Studio: real edits keep a suggestion marked; clearing the box starts the user's own instruction", async ({ page }) => {
  const chip = "Offer to share the full dataset.";
  const requests = [];
  await page.route("**/api/conversation/turn", (route) => {
    requests.push(route.request().postDataJSON());
    return respond(route, { json: { ...mocks.conversationInitial, suggestions: [chip] } });
  });
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  const box = page.getByTestId("cs-instruction-input");
  const apply = async () => {
    const before = requests.length;
    await page.getByTestId("cs-refine-btn").click();
    await expect.poll(() => requests.length).toBe(before + 1);
    await expect(box).toHaveValue("");
    return requests[before];
  };

  // Keystrokes: delete the full stop, then change the first letter.
  await page.getByRole("button", { name: chip }).click();
  await box.press("End");
  await box.press("Backspace");
  await box.press("Home");
  await box.press("Delete");
  await box.pressSequentially("o");
  await expect(page.getByTestId("cs-suggestion-hint")).toBeVisible();
  expect(await apply()).toMatchObject({ instruction: "offer to share the full dataset", suggested_text: chip });

  // Deleting everything and undoing it brings the AI's text back, and the mark with it.
  await box.fill(""); // the applied chip is no longer offered, so paste it back
  await box.fill(chip);
  await box.press("End");
  await box.press("Backspace");
  expect(await apply()).toMatchObject({ suggested_text: chip });

  await box.pressSequentially("Confirm we will share the approved dataset.");
  await expect(page.getByTestId("cs-suggestion-hint")).toHaveCount(0);
  expect(await apply()).not.toHaveProperty("suggested_text");
});

for (const [width, height, theme] of [[375, 812, "dark"], [1366, 900, "light"]]) {
  test(`Conversation Studio: a fact that waits for the user's word is shown apart, sent back as it came, and fits at ${width}px (${theme})`, async ({ page }) => {
    const bodies = [];
    await page.route("**/api/conversation/turn", (route) => {
      bodies.push(route.request().postDataJSON());
      return respond(route, { json: bodies.length === 1 ? mocks.conversationInitial : mocks.conversationWaiting });
    });
    await page.setViewportSize({ width, height });
    await page.addInitScript((value) => localStorage.setItem("writewise.theme", value), theme);
    await page.goto("/");
    await page.getByTestId("studio-conversation").click();
    await page.getByTestId("cs-example-btn").click();
    await page.getByTestId("cs-generate-btn").click();
    await expect(page.getByTestId("cs-workspace")).toBeVisible();
    await expect(page.getByTestId("cs-waiting")).toHaveCount(0);

    await page.getByTestId("cs-instruction-input").fill("Scratch the interviews");
    await page.getByTestId("cs-refine-btn").click();
    const waiting = page.getByTestId("cs-waiting");
    const fact = mocks.conversationInitial.facts[0].text;
    await expect(waiting).toContainText(fact);
    await expect(waiting).toContainText("kept but not used until you say");
    await expect(page.getByTestId("cs-ledger").locator(".cs-group", { hasText: "Facts from you" })).not.toContainText(fact);
    await expect(page.getByTestId("cs-unconfirmed")).toHaveCount(0); // the user's own fact, not an assumption of the AI
    await expect(page.getByTestId("cs-check-warnings")).toContainText("is wrong or should only be left out of the reply");
    expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe(theme);
    expect(await offscreenElements(page)).toEqual([]);
    expect(await headerProblems(page)).toEqual([]);

    // The next request carries the fact exactly as the server sent it: the browser neither confirms nor drops it.
    await page.getByTestId("cs-instruction-input").fill("Make it warmer");
    await page.getByTestId("cs-refine-btn").click();
    await expect.poll(() => bodies.length).toBe(3);
    expect(bodies[2].facts).toContainEqual({ text: fact, source: "user", status: "unconfirmed", reason: "unclear_withdrawal" });
  });
}

for (const [width, height, theme] of [[320, 740, "light"], [375, 812, "dark"], [1366, 900, "light"], [1366, 900, "dark"]]) {
  test(`Conversation Studio: unconfirmed facts and repeated notes are shown apart and fit at ${width}px (${theme})`, async ({ page }) => {
    let turn = 0;
    await page.route("**/api/conversation/turn", (route) => {
      turn += 1;
      return respond(route, { json: turn === 1 ? mocks.conversationInitial : mocks.conversationUnconfirmed });
    });
    await page.setViewportSize({ width, height });
    await page.addInitScript((value) => localStorage.setItem("writewise.theme", value), theme);
    await page.goto("/");
    await page.getByTestId("studio-conversation").click();
    await page.getByTestId("cs-example-btn").click();
    await page.getByTestId("cs-generate-btn").click();
    await expect(page.getByTestId("cs-workspace")).toBeVisible();
    await expect(page.getByTestId("cs-unconfirmed")).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe(theme);
    expect(await offscreenElements(page)).toEqual([]);

    await page.getByTestId("cs-instruction-input").fill("Make it more confident");
    await page.getByTestId("cs-refine-btn").click();
    const unconfirmed = page.getByTestId("cs-unconfirmed");
    await expect(unconfirmed).toContainText("additional vendors");
    await expect(page.getByTestId("cs-ledger").locator(".cs-group", { hasText: "Facts from you" })).not.toContainText("vendors");
    await expect(page.getByTestId("cs-check-warnings")).toContainText("Monday as a firm commitment");
    await expect(page.getByTestId("cs-repeated-notes")).toContainText("firm commitment to Monday");
    expect(await offscreenElements(page)).toEqual([]);
    expect(await headerProblems(page)).toEqual([]);
    const dir = process.env.DICTATION_SCREENSHOT_DIR; // a folder outside the repository
    if (dir) await page.screenshot({ path: `${dir}/unconfirmed-${width}-${theme}.png`, fullPage: true });
  });
}

test("Conversation Studio: copy, then reset and undo the reset", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.route("**/api/conversation/turn", (route) => respond(route, { json: mocks.conversationInitial }));
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  await expect(page.getByTestId("cs-reply-text")).toHaveText(mocks.INITIAL_REPLY);

  await page.getByTestId("cs-copy-btn").click();
  await expect(page.getByTestId("cs-copy-btn")).toHaveText("Copied");
  // The Windows clipboard stores line breaks as CRLF.
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied.replace(/\r\n/g, "\n")).toBe(mocks.INITIAL_REPLY);

  await page.getByTestId("cs-reset-btn").click();
  await expect(page.getByTestId("cs-compose")).toBeVisible();
  await expect(page.getByTestId("cs-intent-input")).toHaveValue("");
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByTestId("cs-reply-text")).toHaveText(mocks.INITIAL_REPLY);
});

test("Conversation Studio: an API error is shown and the inputs are kept", async ({ page }) => {
  await page.route("**/api/conversation/turn", (route) =>
    respond(route, { status: 503, json: { detail: "The AI service is temporarily unavailable. Please try again." } }));
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  const intent = await page.getByTestId("cs-intent-input").inputValue();
  await page.getByTestId("cs-generate-btn").click();
  await expect(page.getByTestId("cs-error")).toContainText("temporarily unavailable");
  await expect(page.getByTestId("cs-intent-input")).toHaveValue(intent);
  await expect(page.getByTestId("ai-status")).toHaveText("Ready to reply");
});

test("Writing Studio: loading card, then result with self-check scores", async ({ page }) => {
  let payload;
  await page.route("**/api/generate", (route) => {
    payload = route.request().postDataJSON();
    return respond(route, { json: mocks.generateResult, delay: 600 });
  });
  await page.goto("/");
  await page.getByTestId("studio-writing").click();
  await page.getByRole("tab", { name: /Grammar/ }).click();
  await page.getByTestId("main-input").fill("Their going to the office tomorow.");
  await page.getByTestId("generate-btn").click();
  await expect(page.getByTestId("loading-card")).toBeVisible();
  await expect(page.getByTestId("ai-status")).toHaveText("WriteWise is working...");
  await expect(page.getByTestId("output-card")).toContainText("corrected the grammar");
  await expect(page.getByTestId("score-clarity")).toContainText("9");
  await expect(page.getByTestId("ai-status")).toHaveText("Ready to write");
  expect(payload).toMatchObject({ mode: "grammar", input: "Their going to the office tomorow." });
});

test("Writing Studio: a missing OpenAI key is reported without breaking the app", async ({ page }) => {
  await page.route("**/api/generate", (route) =>
    respond(route, { status: 500, json: { detail: "LLM API key not configured." } }));
  await page.goto("/");
  await page.getByTestId("studio-writing").click();
  await page.getByTestId("main-input").fill("Some text.");
  await page.getByTestId("generate-btn").click();
  await expect(page.getByText("Writing Studio is not available on this server yet.")).toBeVisible();
  await expect(page.getByTestId("context-panel")).toHaveAttribute("aria-label", "Quick start");
  await expect(page.getByTestId("main-input")).toHaveValue("Some text.");
});
