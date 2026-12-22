// Conversation Studio's context ledger in the interface. axios is mocked, so nothing leaves the test.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import axios from "axios";
import { toast } from "sonner";
import App from "@/App";

jest.mock("axios");

const initial = {
  turn_type: "initial",
  understanding: { summary: "They want Friday.", sender_concerns: [], requested_actions: [], deadlines: [], uncertainties: [] },
  reply: "Could we extend the deadline to Monday?",
  commentary: "Asks for Monday.",
  clarifying_question: null,
  facts: [{ text: "We completed 70 interviews today", source: "user" }, { text: "150 interviews remain", source: "sender" }],
  constraints: ["Do not commit to Friday", "Keep the reply short"],
  constraint_kinds: ["content", "length"],
  ledger_changes: [],
  warnings: [],
  suggestions: [],
  secrets_redacted: null,
  mock: false,
};

const refined = {
  ...initial,
  turn_type: "refinement",
  understanding: null,
  reply: "We will finish by Monday.",
  constraints: ["Do not commit to Friday", "Keep the reply short", "Confirm we will finish by Monday", "Use a formal tone", "Do not include a greeting"],
  constraint_kinds: ["content", "length", "commitment", "tone", "format"],
  ledger_changes: [{ action: "added", kind: "constraint", before: "", after: "Confirm we will finish by Monday" }],
};

beforeEach(() => {
  axios.post.mockReset();
  axios.post.mockRejectedValue(new Error("Unexpected API call in a component test"));
});

// The toaster is shared by all tests: an "Undo" left from one would be found by the next.
afterEach(() => { toast.dismiss(); });

async function generate(response = initial) {
  render(<App />);
  fireEvent.click(screen.getByTestId("studio-conversation"));
  fireEvent.click(screen.getByTestId("cs-example-btn"));
  axios.post.mockResolvedValueOnce({ data: response });
  fireEvent.click(screen.getByTestId("cs-generate-btn"));
  await screen.findByTestId("cs-workspace");
}

async function refine(text, response) {
  axios.post.mockResolvedValueOnce({ data: response });
  fireEvent.change(screen.getByTestId("cs-instruction-input"), { target: { value: text } });
  fireEvent.click(screen.getByTestId("cs-refine-btn"));
  await waitFor(() => expect(screen.getByTestId("cs-reply-text")).toHaveTextContent(response.reply));
}

function group(label) {
  const heading = within(screen.getByTestId("cs-ledger")).queryByRole("heading", { name: label });
  return heading && within(heading.parentElement).queryAllByRole("listitem").map((item) => item.textContent);
}

test("constraints are grouped by what they are about, and empty groups are not shown", async () => {
  await generate();
  expect(group("Your constraints")).toEqual(["Do not commit to Friday"]);
  expect(group("Style and length")).toEqual(["Keep the reply short"]);
  expect(group("Commitments you made")).toBeNull();
  expect(group("Facts from you")).toEqual(["We completed 70 interviews today"]);
  expect(group("Stated by the sender")).toEqual(["150 interviews remain"]);

  await refine("Confirm we will finish by Monday, formally and without a greeting", refined);
  expect(group("Commitments you made")).toEqual(["Confirm we will finish by Monday"]);
  expect(group("Style and length")).toEqual(["Keep the reply short", "Use a formal tone", "Do not include a greeting"]);
});

test("the request carries every constraint in order and nothing the server works out itself", async () => {
  await generate();
  await refine("Make it formal", refined);
  const body = axios.post.mock.calls[1][1];
  expect(body.constraints).toEqual(initial.constraints);
  expect(Object.keys(body).sort()).toEqual(
    ["constraints", "current_draft", "earlier_instructions", "earlier_instructions_omitted", "facts", "history",
      "instruction", "intent", "received_message"]);
  expect(body.earlier_instructions).toEqual([]);
  expect(body.earlier_instructions_omitted).toBe(false);
});

test("undo brings back the earlier ledger, and reset clears it", async () => {
  await generate();
  await refine("Confirm we will finish by Monday", refined);
  fireEvent.click(screen.getByTestId("cs-undo-btn"));
  expect(screen.getByTestId("cs-reply-text")).toHaveTextContent(initial.reply);
  expect(group("Style and length")).toEqual(["Keep the reply short"]);
  expect(group("Commitments you made")).toBeNull();

  fireEvent.click(screen.getByTestId("cs-reset-btn"));
  expect(screen.queryByTestId("cs-ledger")).toBeNull();
  expect(screen.getByTestId("cs-intent-input")).toHaveValue("");
});

const lastBody = () => axios.post.mock.calls[axios.post.mock.calls.length - 1][1];

async function refineMany(count, text = (n) => `Change number ${n}`) {
  for (let n = 1; n <= count; n += 1) {
    // Each reply differs, so the helper can wait for it.
    await refine(text(n), { ...initial, reply: `Reply ${n}.` }); // eslint-disable-line no-await-in-loop
  }
}

test("instructions beyond the last ten are still sent, separately from the history", async () => {
  await generate();
  await refineMany(13);
  const body = lastBody();
  expect(body.history.map((turn) => turn.instruction)).toEqual(
    Array.from({ length: 10 }, (_, i) => `Change number ${i + 3}`));
  // Only the words: no drafts, so nothing here could be mistaken for what the user said.
  expect(body.earlier_instructions).toEqual([{ instruction: "Change number 1" }, { instruction: "Change number 2" }]);
  expect(body.earlier_instructions_omitted).toBe(false);

  // Undo takes the instruction back, so it no longer counts either.
  fireEvent.click(screen.getByTestId("cs-undo-btn"));
  await refine("Another change", { ...initial, reply: "After undo." });
  expect(lastBody().history.map((turn) => turn.instruction)).not.toContain("Change number 13");
  expect(lastBody().earlier_instructions).toHaveLength(2);
}, 30000);

test("long older instructions are dropped oldest first, and the server is told", async () => {
  await generate();
  await refineMany(24, (n) => `${n} ${"x".repeat(990)}`);
  const body = lastBody();
  expect(body.earlier_instructions).toHaveLength(12);
  expect(body.earlier_instructions[0].instruction.startsWith("2 ")).toBe(true);
  expect(body.earlier_instructions_omitted).toBe(true);
}, 30000);

test("words from a suggestion are marked as the AI's, also when the user adds to them", async () => {
  await generate({ ...initial, suggestions: ["Make it warmer"] });
  fireEvent.click(screen.getByRole("button", { name: "Make it warmer" }));
  fireEvent.change(screen.getByTestId("cs-instruction-input"), { target: { value: "Make it warmer and confirm Monday" } });
  axios.post.mockResolvedValueOnce({ data: { ...initial, reply: "Warmer." } });
  fireEvent.click(screen.getByTestId("cs-refine-btn"));
  await waitFor(() => expect(screen.getByTestId("cs-reply-text")).toHaveTextContent("Warmer."));
  expect(lastBody()).toMatchObject({ instruction: "Make it warmer and confirm Monday", suggested_text: "Make it warmer" });

  // The mark stays with that turn and does not stick to the next, typed one.
  await refine("Make it formal", refined);
  expect(lastBody()).not.toHaveProperty("suggested_text");
  expect(lastBody().history[0]).toMatchObject({ suggested_text: "Make it warmer" });
});

const type = (value) => fireEvent.change(screen.getByTestId("cs-instruction-input"), { target: { value } });

async function applyAndRead(reply) {
  axios.post.mockResolvedValueOnce({ data: { ...initial, reply, suggestions: ["Offer to share the full dataset."] } });
  fireEvent.click(screen.getByTestId("cs-refine-btn"));
  await waitFor(() => expect(screen.getByTestId("cs-reply-text")).toHaveTextContent(reply));
  return lastBody();
}

test.each([
  ["capital letter", "offer to share the full dataset."], ["punctuation", "Offer to share the full dataset"],
  ["spelling", "Offer to share the full data set."], ["spaces", "Offer  to share the full dataset."],
  ["another word", "Offer to share the whole dataset."], ["partial deletion", "share the dataset"],
  ["added text", "offer to share the full dataset, and make it warm"], ["paraphrase", "Promise them the data"],
])("editing a suggestion does not remove its mark: %s", async (_, edited) => {
  const chip = "Offer to share the full dataset.";
  await generate({ ...initial, suggestions: [chip] });
  fireEvent.click(screen.getByRole("button", { name: chip }));
  expect(screen.queryByTestId("cs-suggestion-hint")).toBeNull();
  type(edited);
  expect(screen.getByTestId("cs-suggestion-hint")).toHaveTextContent("clear the box and write it yourself");
  const body = await applyAndRead("First.");
  expect(body).toMatchObject({ instruction: edited.trim(), suggested_text: chip });
  expect(screen.queryByTestId("cs-suggestion-hint")).toBeNull();
  // The mark is kept with the turn and not passed on to the next instruction.
  type("Confirm we will share the approved dataset.");
  const next = await applyAndRead("Second.");
  expect(next).not.toHaveProperty("suggested_text");
  expect(next.history[0]).toMatchObject({ suggested_text: chip });
});

test("clearing the box starts a new instruction; putting the suggestion back brings the mark back", async () => {
  const chip = "Offer to share the full dataset.";
  await generate({ ...initial, suggestions: [chip] });
  fireEvent.click(screen.getByRole("button", { name: chip }));
  type("");
  type("Confirm we will share the approved dataset.");
  expect(await applyAndRead("Own words.")).not.toHaveProperty("suggested_text");

  fireEvent.click(screen.getByRole("button", { name: chip }));
  type("");
  type(chip); // Ctrl+Z, or pasting it back
  type("Offer to share the whole dataset");
  expect(await applyAndRead("Restored.")).toMatchObject({ suggested_text: chip });
});

test("the mark survives a reset that is undone, and not one that is kept", async () => {
  const chip = "Make it warmer";
  await generate({ ...initial, suggestions: [chip] });
  fireEvent.click(screen.getByRole("button", { name: chip }));
  type("Make it warmest");
  fireEvent.click(screen.getByTestId("cs-reset-btn"));
  fireEvent.click(await screen.findByRole("button", { name: "Undo" }));
  await screen.findByTestId("cs-workspace");
  expect(await applyAndRead("After undo.")).toMatchObject({ instruction: "Make it warmest", suggested_text: chip });
});

test("a failed request keeps the mark, and a cleared box does not", async () => {
  await generate({ ...initial, suggestions: ["Make it warmer"] });
  const choose = () => fireEvent.click(screen.getByRole("button", { name: "Make it warmer" }));
  choose();
  fireEvent.click(screen.getByTestId("cs-refine-btn")); // rejected by the default mock
  await screen.findByTestId("cs-error");
  axios.post.mockRejectedValueOnce(new Error("again"));
  fireEvent.click(screen.getByTestId("cs-refine-btn"));
  await waitFor(() => expect(axios.post).toHaveBeenCalledTimes(3));
  expect(lastBody()).toMatchObject({ suggested_text: "Make it warmer" });
  await screen.findByTestId("cs-error");

  type("");
  await refine("Confirm we will finish by Monday", refined);
  expect(lastBody()).not.toHaveProperty("suggested_text");
});

test("after a reset nothing of the old conversation is sent", async () => {
  await generate();
  await refine("Confirm we will finish by Monday", refined);
  fireEvent.click(screen.getByTestId("cs-reset-btn"));
  fireEvent.click(screen.getByTestId("cs-example-btn"));
  axios.post.mockResolvedValueOnce({ data: initial });
  fireEvent.click(screen.getByTestId("cs-generate-btn"));
  await screen.findByTestId("cs-workspace");
  await refine("Make it formal", { ...refined, reply: "New conversation." });
  expect(lastBody().history).toEqual([]);
  expect(lastBody().earlier_instructions).toEqual([]);
  expect(JSON.stringify(lastBody())).not.toContain("finish by Monday");
});

test("a server that does not send constraint kinds still works: everything is a plain constraint", async () => {
  const { constraint_kinds: _, ...older } = initial;
  await generate(older);
  expect(group("Your constraints")).toEqual(initial.constraints);
  expect(group("Style and length")).toBeNull();
});

// ---------- Phase 4D: unconfirmed facts and repeated notes ----------

const assumed = { text: "The team has deployed additional vendors", source: "assumed" };

test("a fact neither person stated is listed as unconfirmed, never as the user's or the sender's", async () => {
  await generate({ ...initial, facts: [...initial.facts, assumed] });
  expect(group("Unconfirmed")).toEqual([assumed.text]);
  expect(group("Facts from you")).toEqual(["We completed 70 interviews today"]);
  expect(group("Stated by the sender")).toEqual(["150 interviews remain"]);
  expect(screen.getByTestId("cs-unconfirmed")).toHaveTextContent("not found in your words or the message");

  // It goes back with the label the server gave it, and leaves once the server says it is the user's.
  await refine("Yes, we have deployed additional vendors", { ...refined, facts: [...initial.facts, { ...assumed, source: "user" }] });
  expect(lastBody().facts).toContainEqual(assumed);
  expect(group("Unconfirmed")).toBeNull();
  expect(group("Facts from you")).toContain(assumed.text);

  fireEvent.click(screen.getByTestId("cs-undo-btn"));
  expect(group("Unconfirmed")).toEqual([assumed.text]);
});

test("without assumptions there is no extra group, and an unknown label is not shown as verified", async () => {
  await generate();
  expect(screen.queryByTestId("cs-unconfirmed")).toBeNull();
  await refine("Make it formal", { ...refined, facts: [{ text: "Something else", source: "new-label" }] });
  expect(group("Unconfirmed")).toEqual(["Something else"]);
  expect(group("Facts from you")).toEqual([]);
});

// ---------- Stage 1: a fact the user may have taken back ----------

test("a fact that waits for the user's word is shown apart, keeps its source, and goes back as the server sent it", async () => {
  const waiting = { text: "We completed 70 interviews today", source: "user", status: "unconfirmed", reason: "unclear_withdrawal" };
  await generate();
  expect(screen.queryByTestId("cs-waiting")).toBeNull();
  await refine("Ignore that, I mixed it up", { ...refined, facts: [waiting, initial.facts[1]] });
  expect(group("Needs your word")).toEqual([waiting.text]);
  expect(group("Facts from you")).toEqual([]);
  expect(group("Unconfirmed")).toBeNull(); // it is the user's own fact, not an assumption of the AI
  expect(screen.getByTestId("cs-waiting")).toHaveTextContent("kept but not used until you say");

  await refine("We did complete 70 interviews today", { ...refined, reply: "Seventy are done.", facts: [initial.facts[0], initial.facts[1]] });
  expect(lastBody().facts).toContainEqual(waiting);
  expect(screen.queryByTestId("cs-waiting")).toBeNull();
  expect(group("Facts from you")).toEqual([waiting.text]);
});

const notes = (label) => {
  const heading = within(screen.getByTestId("cs-warnings")).queryByRole("heading", { name: label });
  return heading && within(heading.parentElement).queryAllByRole("listitem").map((item) => item.textContent);
};
const NOTE = { message: "The extension to Monday has not been agreed.", source: "model" };
const NOTE_AGAIN = { message: "The Monday extension has not yet been agreed.", source: "model" };
const CHECK = { message: "The reply states Monday as a firm commitment, but you asked to request it, not promise it.", source: "check" };

test("an AI note that comes back is shown as still applying; an automatic check is always shown in full", async () => {
  await generate({ ...initial, warnings: [CHECK, NOTE] });
  expect(notes("Notes from the AI")).toEqual([NOTE.message]);
  expect(screen.queryByTestId("cs-repeated-notes")).toBeNull();

  const fresh = { message: "The reply leaves the budget question unanswered.", source: "model" };
  await refine("Make it formal", { ...refined, warnings: [CHECK, NOTE_AGAIN, fresh] });
  expect(notes("Notes from the AI")).toEqual([fresh.message]);
  expect(notes("Still applies, from an earlier version")).toEqual([NOTE_AGAIN.message]);
  expect(within(screen.getByTestId("cs-check-warnings")).getAllByRole("listitem")).toHaveLength(1);
  expect(screen.getByTestId("cs-check-warnings")).toHaveTextContent(CHECK.message);

  // Undo: the first version shows its note as new again.
  fireEvent.click(screen.getByTestId("cs-undo-btn"));
  expect(notes("Notes from the AI")).toEqual([NOTE.message]);
  expect(screen.queryByTestId("cs-repeated-notes")).toBeNull();
});

test("the plan note is shown among the automatic checks, in full, on every version", async () => {
  // The server's note for a promise that rests on a plan in the present tense. The page does not read its wording.
  const PLAN = {
    message: 'This commitment rests on a plan you stated in the present tense, not on a promise in so many words. You wrote: "Floor plan goes out tonight." '
      + 'Make sure the reply promises no more than that. Check: "I will send the floor plan tonight."',
    source: "check",
  };
  await generate({ ...initial, warnings: [PLAN] });
  expect(screen.getByTestId("cs-check-warnings")).toHaveTextContent(PLAN.message);

  await refine("Make it shorter", { ...refined, warnings: [PLAN, CHECK] });
  expect(within(screen.getByTestId("cs-check-warnings")).getAllByRole("listitem")).toHaveLength(2);
  expect(screen.getByTestId("cs-check-warnings")).toHaveTextContent(PLAN.message);
  expect(screen.queryByTestId("cs-repeated-notes")).toBeNull();   // never folded away as "still applies"
});

test("a new conversation does not remember the notes of the last one", async () => {
  await generate({ ...initial, warnings: [NOTE] });
  fireEvent.click(screen.getByTestId("cs-reset-btn"));
  fireEvent.click(screen.getByTestId("cs-example-btn"));
  axios.post.mockResolvedValueOnce({ data: { ...initial, warnings: [NOTE_AGAIN] } });
  fireEvent.click(screen.getByTestId("cs-generate-btn"));
  await screen.findByTestId("cs-workspace");
  expect(notes("Notes from the AI")).toEqual([NOTE_AGAIN.message]);
});
