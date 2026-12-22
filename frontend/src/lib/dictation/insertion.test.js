import { hasLineBreaks, planInsertion, prepareText, readSelection } from "@/lib/dictation/insertion";

const plan = (overrides) => planInsertion({ maxLength: 2000, multiline: true, ...overrides });

test("an empty field receives the transcript as is", () => {
  const result = plan({ value: "", text: "We completed 75 interviews." });
  expect(result.nextValue).toBe("We completed 75 interviews.");
  expect(result.caret).toBe(27);
  expect(result.fits).toBe(true);
});

test("text is inserted at the cursor with a space on each side", () => {
  const result = plan({ value: "Hello world", selection: { start: 5, end: 5 }, text: "there" });
  expect(result.nextValue).toBe("Hello there world");
  expect(result.caret).toBe("Hello there".length);
});

test("no extra space is added next to existing whitespace or before punctuation", () => {
  expect(plan({ value: "Hello  world", selection: { start: 6, end: 6 }, text: "dear" }).nextValue).toBe("Hello dear world");
  expect(plan({ value: "Thanks.", selection: { start: 6, end: 6 }, text: "a lot" }).nextValue).toBe("Thanks a lot.");
});

test("a selection is kept unless replacement is explicitly chosen", () => {
  const value = "Hello world";
  const selection = { start: 6, end: 11 };
  expect(plan({ value, selection, text: "there" }).nextValue).toBe("Hello world there");
  const replaced = plan({ value, selection, text: "there", replaceSelection: true });
  expect(replaced.nextValue).toBe("Hello there");
  expect(replaced.replaced).toBe(5);
});

test("without a usable cursor the transcript is appended and existing text is preserved", () => {
  for (const selection of [null, { start: 3, end: 99 }, { start: 5, end: 2 }, { start: "a", end: 1 }]) {
    expect(plan({ value: "Existing notes.", selection, text: "New point." }).nextValue).toBe("Existing notes. New point.");
  }
});

test("multiline transcripts keep their line breaks in multiline fields", () => {
  const result = plan({ value: "", text: "First line.\r\nSecond line.\n\nThird." });
  expect(result.nextValue).toBe("First line.\nSecond line.\n\nThird.");
});

test("a single-line field gets spaces instead of line breaks and loses no words", () => {
  const text = "Keep it short.\n\nMention   Monday.\nNo jargon.";
  expect(hasLineBreaks(text)).toBe(true);
  expect(prepareText(text, { multiline: false })).toBe("Keep it short. Mention Monday. No jargon.");
  expect(plan({ value: "Formal", multiline: false, text }).nextValue).toBe("Formal Keep it short. Mention Monday. No jargon.");
});

test("Hindi and other Unicode text is inserted unchanged", () => {
  const hindi = "हम शुक्रवार तक वादा नहीं कर सकते।";
  const result = plan({ value: "Note:", text: hindi });
  expect(result.nextValue).toBe(`Note: ${hindi}`);
  expect(plan({ value: "Hi 👋", selection: { start: 2, end: 2 }, text: "café" }).nextValue).toBe("Hi café 👋");
});

test("a transcript over the limit is never truncated and reports the exact overage", () => {
  const value = "a".repeat(1990);
  const text = "b".repeat(30);
  const result = plan({ value, text });
  expect(result.fits).toBe(false);
  expect(result.overBy).toBe(1990 + 1 + 30 - 2000);
  expect(result.insert).toBe(text);
  expect(result.nextValue).toHaveLength(2021);
  expect(result.available).toBe(2000 - 1990 - 1);
});

test("character counting matches the field's maxLength (UTF-16 units)", () => {
  const result = planInsertion({ value: "", text: "😀😀", maxLength: 3, multiline: true });
  expect(result.overBy).toBe(1);
});

test("an empty transcript does not fit", () => {
  expect(plan({ value: "x", text: "   " }).fits).toBe(false);
});

test("readSelection returns null when the element has no selection API", () => {
  expect(readSelection(null)).toBeNull();
  const broken = {};
  Object.defineProperty(broken, "selectionStart", { get() { throw new Error("no selection"); } });
  expect(readSelection(broken)).toBeNull();
  expect(readSelection({ selectionStart: 2, selectionEnd: 4 })).toEqual({ start: 2, end: 4 });
});
