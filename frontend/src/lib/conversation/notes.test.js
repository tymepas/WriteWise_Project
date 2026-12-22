import { samePoint, splitNotes } from "./notes";

const results = require("../../../../backend/tests/evidence/docs/phase-4-evaluation/phase-4-results-2026-12-16.json");

const notesOf = (record) => record.app_response.warnings.filter((w) => w.source === "model").map((w) => w.message);

test.each([
  ["The extension to Monday has not been agreed.", "The Monday extension has not yet been agreed.", true],
  ["The extension to Monday has not been agreed.", "The sender has not yet agreed to an extension until Monday.", true],
  ["The extension to Monday has not been agreed.", "The extension to Wednesday has not been agreed.", false],
  ["The extension to Monday has not been agreed.", "The extension to Monday has been agreed.", false],
  ["The extension to Monday has not been agreed.", "The annex cost remains unconfirmed.", false],
  ["The balance of 4,200 is not settled.", "The balance of 1,500 is not settled.", false],
])("%s / %s", (a, b, same) => {
  expect(samePoint(a, b)).toBe(same);
  expect(samePoint(b, a)).toBe(same);
});

test("the recorded refinements repeat one point; the notes that are new stay new", () => {
  const record = (id) => results.requests.find((r) => r.scenario === id);
  const first = notesOf(record("CS-02"));
  ["CS-03", "CS-04", "CS-05"].forEach((id) => {
    expect(splitNotes(notesOf(record(id)), first)).toEqual({ fresh: [], repeated: notesOf(record(id)) });
  });
  // H8 raises the fee question for the first time, H9 repeats it.
  expect(splitNotes(notesOf(record("H8")), notesOf(record("H1"))).fresh).toEqual(notesOf(record("H8")));
  expect(splitNotes(notesOf(record("H9")), notesOf(record("H8"))).repeated).toEqual(notesOf(record("H9")));
});

test("every note is kept in one list or the other", () => {
  const notes = ["The extension has not been agreed.", "Something new about the budget."];
  const { fresh, repeated } = splitNotes(notes, ["The extension has not yet been agreed."]);
  expect([...fresh, ...repeated].sort()).toEqual([...notes].sort());
  expect(splitNotes(notes)).toEqual({ fresh: notes, repeated: [] });
});
