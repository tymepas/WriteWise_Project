// The AI's advisory notes come back on every refinement, often as the same point in other words ("The extension
// has not been agreed"). A point already shown is listed separately and more quietly. It is never hidden, and the
// automatic checks do not pass through here at all.

const COMMON = new Set(("a an and any are as at be been but by can could did do does for from had has have if in into is it its " +
  "may might of on or so still than that the their them then there they this to was were will with would yet you your").split(" "));
const DAYS = /\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\b(?:today|tomorrow)\b|\d+(?:[.,]\d+)*/g;
const DENIES = /\b(?:not|no|never|cannot|without|un\w+ed)\b|n['’]t\b/;

const stem = (word) => word.replace(/(?:ation|ing|ion|ed|es|s)$/, "");

function wordsOf(text) {
  return new Set((text.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [])
    .filter((word) => !COMMON.has(word) && (word.length > 2 || /\d/.test(word))).map(stem));
}

/** Whether two notes make the same point. Another day, another figure or "not" on one side only makes it a new one. */
export function samePoint(a, b) {
  const [x, y] = [a.toLowerCase(), b.toLowerCase()];
  if (DENIES.test(x) !== DENIES.test(y)) return false;
  const [figuresA, figuresB] = [x, y].map((text) => new Set(text.match(DAYS) || []));
  if (figuresA.size && figuresB.size && ![...figuresA].some((figure) => figuresB.has(figure))) return false;
  const [wordsA, wordsB] = [wordsOf(a), wordsOf(b)];
  const shared = [...wordsA].filter((word) => wordsB.has(word)).length;
  return shared >= 2 && shared / Math.min(wordsA.size, wordsB.size) >= 0.6;
}

/** { fresh, repeated }: the notes of this version, split by whether an earlier version already showed the point. */
export function splitNotes(notes, seen = []) {
  const isRepeat = (note) => seen.some((earlier) => samePoint(note, earlier));
  return { fresh: notes.filter((note) => !isRepeat(note)), repeated: notes.filter(isRepeat) };
}
