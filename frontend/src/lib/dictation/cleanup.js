// Local, meaning-preserving transcript helpers. Nothing here deletes or rewrites words.
//
// - normalizeTranscript: outer whitespace, repeated spaces and runs of blank lines only.
// - findSpokenCorrections: points at phrases such as "actually" or "no sorry" so the user checks
//   them. It does not decide what was meant.
// - diffWords: word-level comparison of the original and a proposed cleanup, marking changes to
//   numbers, negations, commitments, uncertainty, dates and conditions for review. A heuristic,
//   not a proof that the meaning is unchanged.
//
// The word lists repeat those of backend/transcript_safety.py on purpose: this is a second,
// independent check of the final text. backend/tests/test_stage0_parity.py compares the two.

export function normalizeTranscript(text) {
  const lines = String(text ?? "")
    .replace(/\r\n?/g, "\n")
    .split("\n")
    .map((line) => line.replace(/[ \t\u00a0]+/g, " ").trim());
  return lines.join("\n").replace(/\n{3,}/g, "\n\n").trim();
}

const CORRECTION_MARKERS = [
  /\b(?:actually|no,? sorry|sorry,? no|no,? wait|wait,? no|i mean|i meant|or rather|scratch that|make that|correction|matlab|nahi,? nahi)\b/gi,
  // Devanagari: JavaScript's \b only understands ASCII words, so these are matched as plain phrases.
  /(?:मतलब|नहीं,? नहीं|सॉरी|असल में|माफ़ कीजिए)/g,
];

/** Short excerpts around phrases that often signal a spoken self-correction. */
export function findSpokenCorrections(text, { context = 32, limit = 4 } = {}) {
  const source = String(text ?? "");
  const found = [];
  const matches = CORRECTION_MARKERS.flatMap((pattern) => [...source.matchAll(pattern)]).sort((a, b) => a.index - b.index);
  for (const match of matches) {
    const start = Math.max(0, match.index - context);
    const end = Math.min(source.length, match.index + match[0].length + context);
    const excerpt = `${start > 0 ? "..." : ""}${source.slice(start, end).trim()}${end < source.length ? "..." : ""}`;
    if (!found.includes(excerpt)) found.push(excerpt);
    if (found.length >= limit) break;
  }
  return found;
}

const words = (list) => new Set(list.trim().split(/\s+/));
const NUMBER_WORDS = words(`zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen
  fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred
  thousand million billion lakh lakhs crore crores half quarter dozen first second third`);
// Spoken Hindi numbers, as on the server (HINDI_NUMBERS). Not complete: an unknown one is an ordinary word.
const HINDI_NUMBERS = words(`ek chaar paanch panch chhe saat aath nau das tees chalis pachas sattar pachhattar
  assi nabbe sau hazaar hazar एक दो तीन चार पांच पाँच छह सात आठ नौ दस बीस तीस चालीस पचास साठ सत्तर
  पचहत्तर अस्सी नब्बे सौ हज़ार हजार लाख करोड़`);
const NEGATIONS = words(`not no never cannot can't won't don't doesn't didn't isn't aren't wasn't weren't
  shouldn't wouldn't couldn't haven't hasn't hadn't nothing none nobody neither nor without unable nahi nahin
  nahee mat na नहीं नही मत न`);
const COMMITMENTS = words(`will shall promise promised promises commit committed commitment guarantee guaranteed confirm
  confirmed definitely certainly surely ensure must deliver pakka zaroor`);
const UNCERTAINTY = words(`maybe might perhaps probably possibly approximately around about roughly likely
  unlikely unsure estimate shayad शायद lagbhag लगभग`);
const DATES = words(`monday tuesday wednesday thursday friday saturday sunday today tomorrow tonight yesterday
  weekend january february march april may june july august september october november december morning
  afternoon evening noon midnight eod week month year deadline aaj kal parso
  somvar mangalvar budhvar guruvar shukravar shanivar ravivar सोमवार मंगलवार बुधवार गुरुवार शुक्रवार
  शनिवार रविवार आज कल परसों मंडे फ्राइडे`);
// Words that tie a statement to a condition or a limit. Losing one makes a promise unconditional.
const CONDITIONS = words(`if unless only except excluding including provided subject until till agar sirf tak अगर सिर्फ तक`);

/** Which kind of important detail a word is, if any. */
export function riskKind(token) {
  const word = token.toLowerCase().replace(/’/g, "'").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{M}\p{N}']+$/gu, "");
  if (!word) return null;
  if (/\p{N}/u.test(word) || word.split("-").some((part) => NUMBER_WORDS.has(part)) || HINDI_NUMBERS.has(word)) return "number";
  if (NEGATIONS.has(word) || word.endsWith("n't")) return "negation";
  if (COMMITMENTS.has(word)) return "commitment";
  if (UNCERTAINTY.has(word)) return "uncertainty";
  if (DATES.has(word)) return "date";
  if (CONDITIONS.has(word)) return "condition";
  return null;
}

const MAX_DIFF_CELLS = 600_000;
const comparable = (token) => token.toLowerCase().replace(/[^\p{L}\p{M}\p{N}']/gu, "");

/**
 * Word-level diff of `before` and `after`: [{ type: "same" | "removed" | "added", text, risk }].
 * Punctuation and capitalisation changes count as the same word.
 */
export function diffWords(before, after) {
  const a = String(before ?? "").split(/\s+/).filter(Boolean);
  const b = String(after ?? "").split(/\s+/).filter(Boolean);
  const mark = (type) => (text) => ({ type, text, risk: type === "same" ? null : riskKind(text) });
  if (a.length * b.length > MAX_DIFF_CELLS) {
    return [...a.map(mark("removed")), ...b.map(mark("added"))];
  }
  const ka = a.map(comparable);
  const kb = b.map(comparable);
  // Longest common subsequence table, filled from the end.
  const table = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i -= 1) {
    for (let j = b.length - 1; j >= 0; j -= 1) {
      table[i][j] = ka[i] === kb[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
    }
  }
  const out = [];
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (ka[i] === kb[j]) {
      out.push(mark("same")(b[j]));
      i += 1;
      j += 1;
    } else if (table[i + 1][j] >= table[i][j + 1]) {
      out.push(mark("removed")(a[i]));
      i += 1;
    } else {
      out.push(mark("added")(b[j]));
      j += 1;
    }
  }
  while (i < a.length) out.push(mark("removed")(a[i++]));
  while (j < b.length) out.push(mark("added")(b[j++]));
  return out;
}

// "can not" / "cannot" and "cant" / "can't" are the same word to a reader.
const sameSpelling = (text) =>
  String(text ?? "").replace(/’/g, "'").replace(/\bcan not\b/gi, "cannot")
    .replace(/\b(ca|do|did|does|is|are|was|were|should|would|could|have|has|had)nt\b/gi, "$1n't");

/**
 * Kinds of important detail that a routine cleanup changed although it never may. The server already
 * rebuilds the cleaned text from the original words; this is a second, independent check.
 */
export const forbiddenChanges = (source, cleaned) =>
  riskyChanges(diffWords(sameSpelling(source), sameSpelling(cleaned)));

/** Kinds of important detail that changed between two versions, for a summary line. */
export function riskyChanges(diff) {
  return [...new Set(diff.filter((part) => part.type !== "same" && part.risk).map((part) => part.risk))];
}
