import axios from "axios";
import { diffWords, findSpokenCorrections, forbiddenChanges, normalizeTranscript, riskKind, riskyChanges } from "@/lib/dictation/cleanup";
import { fetchStatus, limitReached } from "@/lib/dictation/transcription";

test.each([
  [{ response: { status: 429, data: { limit_reached: "transcription" } } }, "transcription"],
  [{ response: { status: 429, data: { limit_reached: "cleanup" } } }, "cleanup"],
  [{ response: { status: 429, data: { detail: "busy" } } }, null], // provider rate limit: temporary
  [{ response: { status: 503, data: { limit_reached: "cleanup" } } }, null], // marker only counts on 429
  [{ response: { status: 429, data: { limit_reached: "everything" } } }, null],
  [{}, null], // network error
])("limitReached tells a spent session cap from other errors: %j", (error, expected) => {
  expect(limitReached(error)).toBe(expected);
});

jest.mock("axios");

test.each([
  [{ available: true, cleanup_available: true }, { available: true, cleanupAvailable: true }],
  [{ available: false, cleanup_available: true }, { available: false, cleanupAvailable: true }],
  [{ available: true, cleanup_available: false }, { available: true, cleanupAvailable: false }],
  [{ available: false, cleanup_available: false }, { available: false, cleanupAvailable: false }],
])("status reports transcription and cleanup independently: %j", async (data, expected) => {
  axios.get.mockResolvedValueOnce({ data });
  expect(await fetchStatus()).toMatchObject(expected);
});

test("local normalisation changes whitespace only", () => {
  const text = "  um   actually  no,\tnot Friday.\r\n\r\n\r\n maybe   approximately 70  ";
  expect(normalizeTranscript(text)).toBe("um actually no, not Friday.\n\nmaybe approximately 70");
});

test("meaningful words are never removed locally", () => {
  for (const word of ["Actually", "No", "Not", "Cannot", "Maybe", "Approximately"]) {
    expect(normalizeTranscript(` ${word} `)).toBe(word);
  }
});

test("spoken self-corrections are pointed out, not resolved", () => {
  const found = findSpokenCorrections("We completed seventy interviews actually seventy-five today");
  expect(found).toHaveLength(1);
  expect(found[0]).toContain("seventy interviews actually seventy-five");
  expect(findSpokenCorrections("We will finish by Friday, no sorry, we cannot promise Friday.")[0]).toContain("no sorry");
  expect(findSpokenCorrections("Monday kar do, matlab Tuesday")).toHaveLength(1);
  expect(findSpokenCorrections("We can meet on Monday.")).toEqual([]);
});

test("Devanagari correction phrases are pointed out, and the excerpt count is bounded", () => {
  expect(findSpokenCorrections("हम सत्तर, मतलब पचहत्तर इंटरव्यू पूरे कर चुके हैं")[0]).toContain("मतलब पचहत्तर");
  expect(findSpokenCorrections("शुक्रवार तक, नहीं नहीं, सोमवार तक")).toHaveLength(1);
  const many = Array.from({ length: 6 }, (_, i) => `item ${i} actually item ${i + 10} and then some padding words here`).join(". ");
  expect(findSpokenCorrections(many)).toHaveLength(4);
  expect(findSpokenCorrections(many, { limit: Infinity })).toHaveLength(6);
});

test("risky word kinds are recognised in English, Hinglish and Hindi", () => {
  expect(riskKind("75")).toBe("number");
  expect(riskKind("seventy-five,")).toBe("number");
  expect(riskKind("can't")).toBe("negation");
  expect(riskKind("नहीं")).toBe("negation");
  expect(riskKind("nahi")).toBe("negation");
  expect(riskKind("promise")).toBe("commitment");
  expect(riskKind("Maybe")).toBe("uncertainty");
  expect(riskKind("Friday.")).toBe("date");
  expect(riskKind("interviews")).toBeNull();
});

test("the word diff ignores punctuation and case, and marks risky changes", () => {
  const diff = diffWords(
    "um we completed seventy interviews actually seventy-five today and we can't promise friday",
    "We completed 75 interviews today and we promise Friday.",
  );
  const removed = diff.filter((part) => part.type === "removed").map((part) => part.text);
  const added = diff.filter((part) => part.type === "added").map((part) => part.text);
  expect(removed).toEqual(["um", "seventy", "actually", "seventy-five", "can't"]);
  expect(added).toEqual(["75"]);
  expect(riskyChanges(diff).sort()).toEqual(["negation", "number"]);
});

test("an unchanged text produces no risky changes", () => {
  const diff = diffWords("We cannot promise Friday.", "we cannot promise friday");
  expect(diff.every((part) => part.type === "same")).toBe(true);
  expect(riskyChanges(diff)).toEqual([]);
});

// ---------- Stage 2: the second check knows what the server's check knows ----------

test("conditions, spoken Hindi numbers and the words that were missing are risky kinds too", () => {
  expect(riskKind("only")).toBe("condition");
  expect(riskKind("unless,")).toBe("condition");
  expect(riskKind("agar")).toBe("condition");
  expect(riskKind("अगर")).toBe("condition");
  expect(riskKind("पचास")).toBe("number");
  expect(riskKind("sattar")).toBe("number");
  expect(riskKind("nahee")).toBe("negation");
  expect(riskKind("promises")).toBe("commitment");
  expect(riskKind("somvar")).toBe("date");
  expect(riskKind("सोमवार")).toBe("date");
});

test("a lost condition and a lost Hindi number are forbidden changes; kept ones are not", () => {
  expect(forbiddenChanges("we can ship only if the payment arrives", "We can ship. The payment arrives.")).toEqual(["condition"]);
  expect(forbiddenChanges("the event goes ahead unless it rains", "The event goes ahead.")).toEqual(["condition"]);
  expect(forbiddenChanges("हमने पचास फॉर्म जमा किए", "हमने फॉर्म जमा किए।")).toEqual(["number"]);
  expect(forbiddenChanges("report abhi ready nahee hai", "Report abhi ready hai.")).toEqual(["negation"]);
  expect(forbiddenChanges("we can ship only if the payment arrives", "We can ship only if the payment arrives.")).toEqual([]);
});
