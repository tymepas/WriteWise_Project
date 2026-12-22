// Suggested corrections that the user accepts or rejects one at a time. Pure functions, no AI call.
//
// The server says where each suggestion sits in each version of the transcript. From then on its place is
// tracked here through the user's own edits. A suggestion is only ever applied where the text still reads
// exactly as it did when the user saw it; if that part was edited, the suggestion is switched off ("stale")
// instead of guessing a new place.
//
// A suggestion the server marks `high_impact` (the speaker's own correction that also changes a "not", a
// condition, a doubt, a promise, a figure or a date) is never accepted by one click: decide() applies it
// only with `confirmed: true`, which the review sets after a second, explicit confirmation.

const MAX_CHARS = 300;
// The kinds of material change the server may name. Anything else is ignored.
export const IMPACT_KINDS = ["negation", "condition", "uncertainty", "commitment", "number", "date"];
const WORD_CHAR = /[\p{L}\p{M}\p{N}]/u;

const wordsOf = (text) => text.toLowerCase().match(/[\p{L}\p{M}\p{N}]+/gu) || [];

/** Whether every word of `part` appears in `whole`, in the same order. */
function contains(whole, part) {
  let i = 0;
  for (const word of whole) if (word === part[i]) i += 1;
  return i === part.length;
}

// A position in the middle of a word (or of an emoji) never belongs to a suggestion.
function cutsAWord(text, index) {
  if (index <= 0 || index >= text.length) return false;
  if (/[\uDC00-\uDFFF]/.test(text[index])) return true;
  const before = String.fromCodePoint(text.codePointAt(index - (/[\uDC00-\uDFFF]/.test(text[index - 1]) ? 2 : 1)));
  return WORD_CHAR.test(before) && WORD_CHAR.test(String.fromCodePoint(text.codePointAt(index)));
}

const shown = (item) => (item.status === "accepted" ? item.proposed : item.before);
const fits = (text, item) =>
  text.slice(item.start, item.end) === shown(item) && !cutsAWord(text, item.start) && !cutsAWord(text, item.end);

/**
 * The server's suggestions for one version ("original" or "cleaned") of the transcript, checked again
 * here. One that does not fit the text exactly, or overlaps another, is left out.
 */
export function placeSuggestions(corrections, version, text) {
  const placed = [];
  const sorted = [...(corrections || [])].sort((a, b) => (a.anchors?.[version]?.start ?? 0) - (b.anchors?.[version]?.start ?? 0));
  for (const c of sorted) {
    const anchor = c.anchors?.[version];
    if (!anchor || !Number.isInteger(anchor.start) || !Number.isInteger(anchor.end)) continue;
    if (anchor.start < 0 || anchor.end <= anchor.start || anchor.end > text.length) continue;
    if (typeof c.proposed !== "string" || !c.proposed.trim() || c.proposed.length > MAX_CHARS) continue;
    const before = text.slice(anchor.start, anchor.end);
    const same = version === "original" ? before === c.original : wordsOf(before).length > 0 && contains(wordsOf(c.original), wordsOf(before));
    const item = {
      id: String(c.id), before, proposed: c.proposed, reason: c.reason || "", category: c.category || "wording",
      alsoRemoves: (Array.isArray(c.also_removes) ? c.also_removes : []).filter((word) => typeof word === "string" && word),
      highImpact: IMPACT_KINDS.filter((kind) => Array.isArray(c.high_impact) && c.high_impact.includes(kind)),
      start: anchor.start, end: anchor.end, status: "pending",
    };
    if (!same || !fits(text, item) || placed.some((p) => p.id === item.id || p.end > item.start)) continue;
    placed.push(item);
  }
  return placed;
}

/**
 * The user's decision on one suggestion: "accepted", "rejected" or "pending" (undecided again).
 * Returns the new text and list. Only that suggestion's own words change; the others only move.
 * Accepting a high-impact suggestion needs `confirmed: true`; without it nothing changes. Rejecting it or
 * taking a decision back never needs a confirmation.
 */
export function decide(text, list, id, status, { confirmed = false } = {}) {
  const item = list.find((s) => s.id === id);
  if (!item || item.status === "stale" || item.status === status) return { text, list };
  if (status === "accepted" && item.highImpact?.length > 0 && confirmed !== true) return { text, list };
  if (!fits(text, item)) {
    return { text, list: list.map((s) => (s.id === id ? { ...s, status: "stale" } : s)) };
  }
  const next = { ...item, status };
  const insert = shown(next);
  const delta = insert.length - (item.end - item.start);
  next.end = item.start + insert.length;
  return {
    text: text.slice(0, item.start) + insert + text.slice(item.end),
    list: list.map((s) => {
      if (s.id === id) return next;
      return s.start >= item.end ? { ...s, start: s.start + delta, end: s.end + delta } : s;
    }),
  };
}

/**
 * Keeps the suggestions in place after the user edited the text. The edit is taken as one change (what
 * lies between the common start and the common end). A suggestion it touches becomes stale.
 */
export function followEdit(list, before, after) {
  if (!list.length || before === after) return list;
  const shorter = Math.min(before.length, after.length);
  let head = 0;
  while (head < shorter && before[head] === after[head]) head += 1;
  let tail = 0;
  while (tail < shorter - head && before[before.length - 1 - tail] === after[after.length - 1 - tail]) tail += 1;
  const changedEnd = before.length - tail;
  const delta = after.length - before.length;
  return list.map((item) => {
    if (item.status === "stale") return item;
    let moved = null;
    if (item.end <= head) moved = item;
    else if (item.start >= changedEnd) moved = { ...item, start: item.start + delta, end: item.end + delta };
    return moved && fits(after, moved) ? moved : { ...item, status: "stale" };
  });
}

export const undecided = (list) => list.filter((item) => item.status === "pending").length;
