// Workflows that cross Smart Dictation and the two studios. The requests and the checks are the application's own:
// only the AI's answers (backend/tests/integrated_server.py) and the microphone are fake.
const { test, expect } = require("../e2e/fixtures");

const BACKEND = `http://127.0.0.1:${process.env.INTEGRATED_PORT || 8123}`;

test.use({
  launchOptions: { args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] },
  permissions: ["microphone"],
});

const SENDER = "Please confirm whether you can complete the remaining 150 interviews by Friday.";
const suggestion = (original, proposed, category) => ({ original, proposed, category, reason: "The speaker corrects this." });
const unchanged = (transcript, corrections = []) => ({
  transcript, cleanup: { cleaned_transcript: transcript, review_notes: [], possible_corrections: corrections },
});

/** Scripts the fake provider, opens the app with /api going to the real backend, and returns the requests the browser made. */
async function open(page, scenario) {
  const set = await page.request.post(`${BACKEND}/test/script`, { data: scenario });
  expect(set.ok()).toBe(true);
  const sent = [];
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (request.method() === "POST") sent.push({ path: url.pathname, body: url.pathname.endsWith("transcribe") ? null : request.postDataJSON() });
    const response = await route.fetch({ url: BACKEND + url.pathname + url.search });
    await route.fulfill({ response });
  });
  await page.goto("/");
  return sent;
}

const provider = async (page) => (await page.request.get(`${BACKEND}/test/calls`)).json();

async function dictate(page, target) {
  await page.getByTestId(`dictate-${target}`).click();
  const start = page.getByTestId("dictation-start");
  if (await start.isVisible().catch(() => false)) await start.click();
  await expect(page.getByTestId("dictation-timer")).toContainText("0:01 /");
  await page.getByTestId("dictation-stop").click();
  await page.getByTestId("dictation-transcribe").click();
  await expect(page.getByTestId("dictation-review")).toBeVisible();
}

async function tidy(page) {
  await page.getByTestId("dictation-cleanup").click();
  await page.getByLabel(/Cleaned version/).check();
}

const items = (page) => page.getByTestId("dictation-suggestion");
const transcript = (page) => page.getByTestId("dictation-transcript");

async function insert(page) {
  const spoken = page.getByTestId("dictation-confirm-corrections");
  if (await spoken.isVisible().catch(() => false)) await spoken.check();
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("dictation-dialog")).toBeHidden();
}

async function converse(page, intent) {
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-received-input").fill(SENDER);
  if (intent) {
    await page.getByTestId("cs-intent-input").fill(intent);
    await generate(page);
  }
}

async function generate(page) {
  await page.getByTestId("cs-generate-btn").click();
  await expect(page.getByTestId("cs-workspace")).toBeVisible();
}

async function apply(page, count) {
  await page.getByTestId("cs-refine-btn").click();
  await expect(page.getByTestId("cs-history").getByRole("listitem")).toHaveCount(count);
}

const group = (page, label) => page.getByTestId("cs-ledger").locator(".cs-group")
  .filter({ has: page.getByRole("heading", { name: label, exact: true }) }).getByRole("listitem");
const checks = (page) => page.getByTestId("cs-check-warnings");

test("A. Writing Studio: accept one correction, reject another, insert; nothing is generated", async ({ page }) => {
  const spoken = "We ordered ninety, sorry, ninety-five chairs. The delivery is on 12 March, I mean, 14 March.";
  const sent = await open(page, unchanged(spoken, [
    suggestion("ninety, sorry, ninety-five chairs", "ninety-five chairs", "number"),
    suggestion("12 March, I mean, 14 March", "14 March", "date"),
  ]));
  await dictate(page, "main-input");
  await tidy(page);
  await expect(items(page)).toHaveCount(2);
  await expect(transcript(page)).toHaveValue(spoken); // nothing is applied before a decision
  await items(page).nth(0).getByTestId("dictation-accept").click();
  await items(page).nth(1).getByTestId("dictation-reject").click();
  await insert(page);
  await expect(page.getByTestId("main-input")).toHaveValue("We ordered ninety-five chairs. The delivery is on 12 March, I mean, 14 March.");
  expect(sent.map((r) => r.path)).toEqual(["/api/dictation/transcribe", "/api/dictation/cleanup"]);
});

test("B. Dictated intention: a corrected figure and a refused deadline hold in the ledger and the checks", async ({ page }) => {
  const spoken = "We completed seventy interviews, actually seventy-five interviews. Do not commit to Friday.";
  const meant = "We completed seventy-five interviews. Do not commit to Friday.";
  const sent = await open(page, {
    ...unchanged(spoken, [suggestion("seventy interviews, actually seventy-five interviews", "seventy-five interviews", "number")]),
    turns: [{
      reply: "We completed 75 interviews, and everything will be with you by Friday.",
      facts: [
        { text: "The user completed 75 interviews", source: "user" }, { text: "150 interviews remain", source: "sender" },
        { text: "Two additional vendors were hired", source: "user" },
      ],
      constraints: ["Do not commit to Friday"],
    }],
  });
  await converse(page);
  await dictate(page, "cs-intent");
  await tidy(page);
  await items(page).first().getByTestId("dictation-accept").click();
  await insert(page);
  await expect(page.getByTestId("cs-intent-input")).toHaveValue(meant);
  expect(sent.some((r) => r.path.endsWith("/turn"))).toBe(false); // inserting does not generate
  await generate(page);
  expect((await provider(page)).turns[0].intent).toBe(meant);
  await expect(group(page, "Facts from you")).toHaveText(["The user completed 75 interviews"]);
  await expect(group(page, "Stated by the sender")).toHaveText(["150 interviews remain"]);
  await expect(group(page, "Unconfirmed")).toHaveText(["Two additional vendors were hired"]);
  await expect(checks(page)).toContainText("commit to Friday, which you said you do not want");
});

test("C. Dictated refinement: earlier preferences stay, and the user's own dictated promise counts", async ({ page }) => {
  const promise = "We will finish the remaining interviews by Monday.";
  const spoken = "Confirm we will finish by Tuesday, I mean, Monday.";
  const held = ["Do not commit to Friday", "Keep the reply short", "Use a formal tone"];
  const sent = await open(page, {
    ...unchanged(spoken, [suggestion("Tuesday, I mean, Monday", "Monday", "date")]),
    turns: [
      { reply: "We cannot confirm Friday.", facts: [], constraints: held.slice(0, 1) },
      { reply: "We cannot confirm Friday.", facts: [], constraints: held.slice(0, 1) }, // the model forgets both preferences
      { reply: promise, facts: [], constraints: held.slice(0, 1) },
    ],
  });
  await converse(page, "Do not commit to Friday.");
  await page.getByTestId("cs-instruction-input").fill("Make it shorter and more formal");
  await apply(page, 1);
  await expect(group(page, "Style and length")).toHaveText(held.slice(1));

  await dictate(page, "cs-instruction");
  await tidy(page);
  await items(page).first().getByTestId("dictation-accept").click();
  await insert(page);
  await expect(page.getByTestId("cs-instruction-input")).toHaveValue("Confirm we will finish by Monday.");
  expect(sent.filter((r) => r.path.endsWith("/turn"))).toHaveLength(2); // not applied until the user does
  await apply(page, 2);
  await expect(group(page, "Style and length")).toHaveText(held.slice(1));
  await expect(group(page, "Commitments you made")).toHaveText(["Confirm we will finish by Monday"]);
  await expect(checks(page)).not.toContainText("Monday");
});

test("D. Dictating into a picked suggestion does not turn its words into permission", async ({ page }) => {
  const chip = "Offer to share the full dataset.";
  const promise = "You will receive the full dataset.";
  const sent = await open(page, {
    ...unchanged("Make it warm."),
    turns: [
      { reply: "We cannot confirm Friday.", facts: [], constraints: [], suggestions: [chip] },
      { reply: promise, facts: [{ text: "The full dataset is ready to share", source: "user" }], constraints: [] },
      { reply: promise, facts: [], constraints: [] },
    ],
  });
  await converse(page, "Do not commit to Friday.");
  await page.getByRole("button", { name: chip }).click();
  await dictate(page, "cs-instruction");
  await insert(page);
  await expect(page.getByTestId("cs-suggestion-hint")).toBeVisible();
  await apply(page, 1);
  const body = sent.filter((r) => r.path.endsWith("/turn"))[1].body;
  expect(body.suggested_text).toBe(chip);
  expect(body.instruction).toContain("Make it warm");
  await expect(checks(page)).toContainText("comes from an AI suggestion");
  await expect(group(page, "Unconfirmed")).toHaveText(["The full dataset is ready to share"]);
  // The mark never reaches the provider, and the promise stays unauthorised a turn later.
  expect(JSON.stringify((await provider(page)).turns)).not.toContain("suggested_text");
  await page.getByTestId("cs-instruction-input").fill("Make it shorter");
  await apply(page, 2);
  await expect(checks(page)).toContainText("comes from an AI suggestion");
});

test("E. Conflicting dictated commitments must be resolved before the text can be inserted", async ({ page }) => {
  const sent = await open(page, {
    ...unchanged("We will deliver on Friday. We cannot commit to Friday."),
    turns: [{ reply: "The interviews will be delivered by Friday.", facts: [], constraints: ["Do not commit to Friday"] }],
  });
  await converse(page);
  await dictate(page, "cs-intent");
  await expect(page.getByTestId("dictation-conflict")).toContainText("Friday");
  await expect(page.getByTestId("dictation-insert")).toBeDisabled();
  await transcript(page).fill("We cannot commit to Friday.");
  await expect(page.getByTestId("dictation-insert")).toBeEnabled();
  await insert(page);
  expect(sent.filter((r) => r.path.endsWith("/turn"))).toEqual([]);
  await generate(page);
  await expect(checks(page)).toContainText("you said you do not want to commit to");
});

test("F. Accept, reverse, then edit by hand: the checks follow the text and the final words are the ones sent", async ({ page }) => {
  const spoken = "We completed seventy interviews, actually seventy-five interviews, today.";
  await open(page, {
    ...unchanged(spoken, [suggestion("seventy interviews, actually seventy-five interviews", "seventy-five interviews", "number")]),
    turns: [{ reply: "We completed 80 interviews today.", facts: [{ text: "We completed 80 interviews today", source: "user" }, { text: "We completed 75 interviews today", source: "user" }], constraints: [] }],
  });
  await converse(page);
  await dictate(page, "cs-intent");
  await tidy(page);
  await items(page).first().getByTestId("dictation-accept").click();
  await expect(transcript(page)).toHaveValue("We completed seventy-five interviews, today.");
  await items(page).first().getByTestId("dictation-reject").click();
  await expect(transcript(page)).toHaveValue(spoken);
  await transcript(page).fill("We completed 80 interviews today.");
  await expect(items(page).first()).toHaveAttribute("data-status", "stale");
  await insert(page);
  await generate(page);
  expect((await provider(page)).turns[0].intent).toBe("We completed 80 interviews today.");
  await expect(group(page, "Facts from you")).toHaveText(["We completed 80 interviews today"]);
  await expect(group(page, "Unconfirmed")).toHaveText(["We completed 75 interviews today"]); // the correction that was reversed
});

test("G. Undo and reset take the permission and the ledger back with them", async ({ page }) => {
  const promise = "Everything will be with you by Monday.";
  const sent = await open(page, {
    turns: [
      { reply: "We cannot confirm Friday.", facts: [], constraints: ["Do not commit to Friday"] },
      { reply: promise, facts: [], constraints: ["Do not commit to Friday"] },
      { reply: promise, facts: [], constraints: ["Do not commit to Friday"] },
      { reply: promise, facts: [], constraints: [] },
    ],
  });
  await converse(page, "Do not commit to Friday.");
  await page.getByTestId("cs-instruction-input").fill("Confirm we will have everything with them by Monday");
  await apply(page, 1);
  await expect(group(page, "Commitments you made")).toHaveCount(1);
  await expect(page.getByTestId("cs-warnings")).toContainText("No commitment check was triggered");

  await page.getByTestId("cs-undo-btn").click();
  await expect(group(page, "Commitments you made")).toHaveCount(0);
  await page.getByTestId("cs-instruction-input").fill("Make it warmer");
  await apply(page, 1);
  expect(sent[sent.length - 1].body.history).toEqual([]);
  await expect(checks(page)).toContainText(promise); // the undone permission no longer counts

  await page.getByTestId("cs-reset-btn").click();
  // The app puts the cursor in the first box shortly after a reset; typing before that would end up there.
  await expect(page.getByTestId("cs-received-input")).toBeFocused();
  await converse(page, "Thank them.");
  expect(sent[sent.length - 1].body).toEqual({ received_message: SENDER, intent: "Thank them." });
  await expect(checks(page)).toContainText(promise);
});

test("H. With dictation switched off both studios work as before", async ({ page }) => {
  const sent = await open(page, { dictation: false, turns: [{ reply: "We cannot confirm Friday.", facts: [], constraints: [] }] });
  await expect(page.getByTestId("main-input")).toBeEditable();
  await expect(page.getByTestId("dictate-main-input")).toHaveCount(0);
  await converse(page, "Do not commit to Friday.");
  await expect(page.getByTestId("cs-reply-text")).toHaveText("We cannot confirm Friday.");
  expect(sent.map((r) => r.path)).toEqual(["/api/conversation/turn"]);
  expect((await provider(page)).transcribe).toBe(0);
});

test("An assumption stays unconfirmed, is never sent back to the AI, and the user can confirm it", async ({ page }) => {
  const fact = { text: "The team has deployed additional vendors", source: "user" };
  await open(page, {
    turns: [
      { reply: "Our team has deployed additional vendors.", facts: [fact], constraints: [] },
      { reply: "Our team has deployed additional vendors, thank you.", facts: [fact], constraints: [] },
      { reply: "Our team has deployed additional vendors.", facts: [fact], constraints: [] },
    ],
  });
  await converse(page, "We completed 75 interviews.");
  await expect(group(page, "Unconfirmed")).toHaveText([fact.text]);
  await page.getByTestId("cs-instruction-input").fill("Make it warmer");
  await apply(page, 1);
  await expect(group(page, "Unconfirmed")).toHaveText([fact.text]);
  expect((await provider(page)).turns[1].facts).toEqual([]);
  await page.getByTestId("cs-instruction-input").fill("Yes, we have deployed additional vendors");
  await apply(page, 2);
  await expect(group(page, "Unconfirmed")).toHaveCount(0);
  await expect(group(page, "Facts from you")).toHaveText([fact.text]);
});
