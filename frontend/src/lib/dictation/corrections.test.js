// Applying, reversing and following suggested corrections. Pure functions.
import { forbiddenChanges } from "./cleanup";
import { decide, followEdit, placeSuggestions, undecided } from "./corrections";

const at = (text, words, from = 0) => {
  const start = text.indexOf(words, from);
  return { start, end: start + words.length };
};
const make = (text, ...changes) => changes.map(([original, proposed, anchor], i) => (
  { id: `c${i + 1}`, original, proposed, reason: "r", category: "number", anchors: { original: anchor || at(text, original), cleaned: null } }));

const TEXT = "Send 70, sorry, 75 boxes on Monday, no, Tuesday. Thanks.";
const list = () => placeSuggestions(make(TEXT, ["70, sorry, 75", "75"], ["Monday, no, Tuesday", "Tuesday"]), "original", TEXT);

test("decisions change only their own words, in any order, and can be reversed exactly", () => {
  let state = { text: TEXT, list: list() };
  const run = (id, status) => { state = decide(state.text, state.list, id, status); };
  run("c2", "accepted");
  expect(state.text).toBe("Send 70, sorry, 75 boxes on Tuesday. Thanks.");
  run("c1", "accepted");
  expect(state.text).toBe("Send 75 boxes on Tuesday. Thanks.");
  run("c2", "rejected");
  expect(state.text).toBe("Send 75 boxes on Monday, no, Tuesday. Thanks.");
  run("c1", "pending");
  expect(state.text).toBe(TEXT);
  expect(undecided(state.list)).toBe(1);
  run("c1", "rejected");
  run("c1", "rejected"); // twice changes nothing
  run("nope", "accepted");
  expect(state.text).toBe(TEXT);
});

test("suggestions follow edits elsewhere and are switched off by edits inside or against them", () => {
  const follow = (after, from = list(), before = TEXT) => followEdit(from, before, after).map((s) => s.status);
  expect(follow(`Please ${TEXT}`)).toEqual(["pending", "pending"]);
  expect(follow(TEXT.replace("boxes", "crates"))).toEqual(["pending", "pending"]);
  expect(follow(TEXT.replace("sorry", "no"))).toEqual(["stale", "pending"]);
  expect(follow(TEXT.replace("70,", "170,"))).toEqual(["stale", "pending"]); // glued to the number
  expect(follow(TEXT.replace("75 boxes", "750 boxes"))).toEqual(["stale", "pending"]);
  expect(follow("Something else entirely.")).toEqual(["stale", "stale"]);
  expect(follow("")).toEqual(["stale", "stale"]);

  const moved = followEdit(list(), TEXT, `Please ${TEXT}`);
  expect(decide(`Please ${TEXT}`, moved, "c2", "accepted").text).toBe("Please Send 70, sorry, 75 boxes on Tuesday. Thanks.");
  // A stale one can never be applied, even if the text is restored.
  const stale = followEdit(followEdit(list(), TEXT, "x"), "x", TEXT);
  expect(decide(TEXT, stale, "c1", "accepted").text).toBe(TEXT);
});

test("an edit inside an accepted correction is never overwritten", () => {
  const accepted = decide(TEXT, list(), "c1", "accepted");
  const mine = accepted.text.replace("75", "76");
  const after = followEdit(accepted.list, accepted.text, mine);
  expect(after[0].status).toBe("stale");
  expect(decide(mine, after, "c1", "rejected").text).toBe(mine);
});

test("text that changed without being followed is left alone", () => {
  const result = decide(TEXT.replace("70", "90"), list(), "c1", "accepted");
  expect(result.text).toBe(TEXT.replace("70", "90"));
  expect(result.list[0].status).toBe("stale");
});

test("repeated words: the position decides, not the first match", () => {
  const text = "Call Nair. Then call Nair again.";
  const second = at(text, "Nair", 10);
  const placed = placeSuggestions(make(text, ["Nair", "Nayar", second]), "original", text);
  expect(decide(text, placed, "c1", "accepted").text).toBe("Call Nair. Then call Nayar again.");
});

test("Hindi, Hinglish and emoji text is changed at the right place", () => {
  const text = "👍🏽 हमने सत्तर, नहीं पचहत्तर फॉर्म 😀 bheje, Friday nahi.";
  const placed = placeSuggestions(make(text, ["सत्तर, नहीं पचहत्तर", "पचहत्तर"]), "original", text);
  const done = decide(text, placed, "c1", "accepted");
  expect(done.text).toBe("👍🏽 हमने पचहत्तर फॉर्म 😀 bheje, Friday nahi.");
  expect(decide(done.text, done.list, "c1", "pending").text).toBe(text);
});

test.each([
  ["outside the text", { start: 5, end: 500 }], ["backwards", { start: 9, end: 5 }], ["not whole numbers", { start: 5.5, end: 8 }],
  ["other words", { start: 0, end: 4 }], ["in the middle of a word", { start: 19, end: 22 }], ["missing", null],
])("a position that is %s is not accepted", (_, anchor) => {
  const [c] = make(TEXT, ["70, sorry, 75", "75"]);
  expect(placeSuggestions([{ ...c, anchors: { original: anchor } }], "original", TEXT)).toEqual([]);
});

test("half an emoji, overlaps, repeats, empty and over-long replacements are not accepted", () => {
  const emoji = "ok 😀 go";
  expect(placeSuggestions([{ id: "a", original: "\uDE00 go", proposed: "x", anchors: { original: { start: 4, end: 8 } } }], "original", emoji)).toEqual([]);
  const placed = placeSuggestions([
    ...make(TEXT, ["70, sorry, 75", "75"], ["75 boxes", "80 boxes"], ["Thanks", "  "], ["Thanks", "x".repeat(301)]),
    { ...make(TEXT, ["Thanks", "Regards"])[0], id: "c1" },
  ], "original", TEXT);
  expect(placed.map((s) => s.proposed)).toEqual(["75"]);
});

test("words that would be lost are carried along, and odd values from a server are ignored", () => {
  const [c] = make(TEXT, ["70, sorry, 75", "75"]);
  const loss = (value) => placeSuggestions([{ ...c, also_removes: value }], "original", TEXT)[0].alsoRemoves;
  expect(loss(["boxes", 5, "", null])).toEqual(["boxes"]);
  expect(loss(undefined)).toEqual([]);
  expect(loss("boxes")).toEqual([]);
});

test("forbidden changes are found, and spelling variants are not mistaken for them", () => {
  expect(forbiddenChanges("we can not come and i cant call", "We cannot come and I can't call.")).toEqual([]);
  expect(forbiddenChanges("um we have 70 boxes", "We have 70 boxes.")).toEqual([]);
  expect(forbiddenChanges("we have 70 boxes", "We have 75 boxes.")).toEqual(["number"]);
  expect(forbiddenChanges("we might not come", "We come.")).toEqual(["uncertainty", "negation"]);
  expect(forbiddenChanges("kal mat aana", "Kal aana.")).toEqual(["negation"]);
});

// ---------- Stage 2: a high-impact correction needs a second, explicit confirmation ----------

test("a high-impact suggestion is not applied by accepting alone; rejecting and taking back need no confirmation", () => {
  const [c] = make(TEXT, ["70, sorry, 75", "75"]);
  const marked = placeSuggestions([{ ...c, high_impact: ["condition", "negation", "made up", 5] }], "original", TEXT);
  expect(marked[0].highImpact).toEqual(["negation", "condition"]); // known kinds only, in a fixed order
  const unconfirmed = decide(TEXT, marked, marked[0].id, "accepted");
  expect(unconfirmed).toEqual({ text: TEXT, list: marked }); // nothing changes
  expect(decide(TEXT, marked, marked[0].id, "accepted", { confirmed: "yes" }).text).toBe(TEXT); // only true confirms
  const confirmed = decide(TEXT, marked, marked[0].id, "accepted", { confirmed: true });
  expect(confirmed.text).toBe(TEXT.replace("70, sorry, 75", "75"));
  // Taking the decision back, and rejecting, work as for every other suggestion.
  expect(decide(confirmed.text, confirmed.list, marked[0].id, "pending").text).toBe(TEXT);
  expect(decide(TEXT, marked, marked[0].id, "rejected").list[0].status).toBe("rejected");
});

test("a suggestion without the mark, or with an odd value for it, is an ordinary one", () => {
  const [c] = make(TEXT, ["70, sorry, 75", "75"]);
  for (const value of [undefined, null, [], "negation", ["unknown"]]) {
    const [item] = placeSuggestions([{ ...c, high_impact: value }], "original", TEXT);
    expect(item.highImpact).toEqual([]);
    expect(decide(TEXT, [item], item.id, "accepted").text).toBe(TEXT.replace("70, sorry, 75", "75"));
  }
});
