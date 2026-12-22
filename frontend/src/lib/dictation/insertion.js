// Where and how a confirmed transcript goes into a field. Pure functions, so every case is testable.
//
// Lengths use String.length (UTF-16 code units), the same unit as the fields' maxLength and the
// CharCount counters. The backend counts code points, which is never more, so a value that fits
// here also fits the server's limit.

/** Text as it will be inserted. Single-line fields get spaces instead of line breaks (shown in review). */
export function prepareText(text, { multiline }) {
  const normalized = String(text ?? "").replace(/\r\n?/g, "\n");
  if (multiline) return normalized.trim();
  return normalized
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .join(" ")
    .replace(/[ \t]+/g, " ")
    .trim();
}

export const hasLineBreaks = (text) => /\r|\n/.test(String(text ?? "").trim());

function validSelection(selection, value) {
  return (
    selection &&
    Number.isInteger(selection.start) &&
    Number.isInteger(selection.end) &&
    selection.start >= 0 &&
    selection.start <= selection.end &&
    selection.end <= value.length
  );
}

/**
 * Plans inserting `text` into a field holding `value`.
 *
 * - No usable selection (the field was never focused, or it changed since dictation began): append.
 * - A cursor: insert there.
 * - A selection: insert after it, or replace it only when `replaceSelection` is true.
 * A space is added between the new text and neighbouring words; nothing else is changed.
 * The plan never truncates: `overBy` says how far over the limit the result would be.
 */
export function planInsertion({ value = "", selection = null, text, multiline = true, maxLength, replaceSelection = false }) {
  const insert = prepareText(text, { multiline });
  let start = value.length;
  let end = value.length;
  if (validSelection(selection, value)) {
    start = replaceSelection ? selection.start : selection.end;
    end = selection.end;
  }
  const before = value.slice(0, start);
  const after = value.slice(end);
  const lead = insert && before && !/\s$/.test(before) ? " " : "";
  const trail = insert && after && !/^[\s.,;:!?)\]}।]/.test(after) ? " " : "";
  const nextValue = before + lead + insert + trail + after;
  const limit = Number.isFinite(maxLength) ? maxLength : Infinity;
  const overBy = Math.max(0, nextValue.length - limit);
  return {
    insert,
    nextValue,
    caret: before.length + lead.length + insert.length,
    replaced: end - start,
    // Characters the transcript itself can use in this field.
    available: Math.max(0, limit - (before.length + after.length + lead.length + trail.length)),
    overBy,
    fits: insert.length > 0 && overBy === 0,
  };
}

/** The current cursor or selection of a text field, or null when it cannot be trusted. */
export function readSelection(element) {
  if (!element) return null;
  try {
    const { selectionStart: start, selectionEnd: end } = element;
    return Number.isInteger(start) && Number.isInteger(end) ? { start, end } : null;
  } catch {
    return null; // some input types do not expose a selection
  }
}
