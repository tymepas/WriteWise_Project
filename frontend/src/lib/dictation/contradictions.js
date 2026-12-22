// Possible conflicting commitments in a transcript. A local heuristic, with no AI call.
//
// Speech recognition can turn a spoken correction into ordinary words: in the Stage A live test,
// "No, wait" came back as "I know it", leaving "We will finish this by Friday. ... We cannot commit
// to the Friday." with no correction phrase to detect. This check looks at meaning instead of
// phrases: one clause commits to a deadline (or to guaranteeing or confirming something) and
// another clause rules out the same thing.
//
// It is deliberately conservative, preferring a missed case to a false alarm:
// - a clause counts only if it has a commitment word (will, can, finish, guarantee, confirm...);
// - requests, extensions, conditions, hedges and questions never count as commitments;
// - a negated clause counts as ruling out every deadline it mentions;
// - only the same deadline (or the same guaranteed/confirmed object) on both sides is a conflict.
// "We cannot deliver by Friday, but we can deliver by Monday" is not a conflict (two deadlines).
// It does not resolve anything: the user decides what the text should say. In Conversation Studio an
// unresolved conflict blocks insertion, because a commitment left in the intention counts as the
// user's authority for a promise in the reply (Conversation Studio's commitment check accepts it).

const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const DEVANAGARI_WEEKDAYS = {
  "सोमवार": "monday", "मंगलवार": "tuesday", "बुधवार": "wednesday", "गुरुवार": "thursday",
  "शुक्रवार": "friday", "शनिवार": "saturday", "रविवार": "sunday",
};
const MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december";

const COMMITMENT = /\b(?:will|'ll|shall|can|promise[sd]?|commit(?:s|ted|ment)?|guarantee[sd]?|confirm(?:s|ed)?|ensure[sd]?|assure[sd]?|definitely|certainly|deliver(?:s|ed|y)?|finish(?:es|ed)?|complete[sd]?|completion|done|submit(?:s|ted)?|send|ready|on track)\b/;
// Requests, conditions and hedges are not commitments. Nor is reported speech ("the client expects
// Friday", "they said we would finish"): attributing a statement is how a user clarifies that two
// statements do not conflict, so it must not be read as the user's own promise.
const NOT_A_COMMITMENT = /\b(?:request(?:s|ed|ing)?|ask(?:s|ed|ing)?|extension|propose[sd]?|suggest(?:s|ed)?|prefer|hope|try|trying|aim|maybe|might|perhaps|possibly|probably|if|unless|whether|would like|said|says|expect(?:s|ed)?|want(?:s|ed)?|mention(?:s|ed)?|claim(?:s|ed)?|told|thinks?|believes?)\b/;
const NEGATION = /\b(?:not|no|never|cannot|can't|won't|don't|doesn't|didn't|isn't|aren't|shouldn't|wouldn't|couldn't|unable|nahi|nahin)\b|नहीं|मत/;
const OBJECT_VERBS = /\b(guarantee[sd]?|promise[sd]?|confirm(?:s|ed)?|commit(?:s|ted)? to)\s+(?:the\s+|a\s+|an\s+|our\s+|your\s+)?([a-z][a-z-]{3,})/g;
const VERB_ROOTS = [["guarantee", "guarantee"], ["promise", "promise"], ["confirm", "confirm"], ["commit", "commit to"]];
const FILLER_OBJECTS = new Set(["that", "this", "them", "these", "those", "with", "anything", "something", "everything"]);

const MAX_EXCERPT = 160;

// Sentences (ending punctuation kept, so questions stay recognisable), then contrast words and
// self-correction phrases ("Friday, no wait, we cannot..."), so each side keeps its own negation.
// Not every comma: that would cut negations off from the words they apply to.
// No lookbehind: older Safari versions cannot parse it, and Babel cannot transpile it.
const CLAUSE_BREAK = /,?\s+(?:but|however|although|no,?\s+wait|no,?\s+sorry|sorry|i mean|or rather|actually)\b,?\s*/i;

function clauses(text) {
  const normalized = String(text ?? "").replace(/\b([ap])\.m\./gi, "$1m").replace(/(\d)\.(\d)/g, "$1,$2");
  const sentences = normalized.match(/[^.!?;।\n]+[.!?;।]*/g) || [];
  return sentences
    .flatMap((sentence) => sentence.split(CLAUSE_BREAK))
    .map((part) => part.trim())
    .filter((part) => /[\p{L}\p{N}]/u.test(part));
}

function deadlines(clause) {
  const lower = clause.toLowerCase();
  const found = new Set();
  for (const day of WEEKDAYS) if (new RegExp(`\\b${day}\\b`).test(lower)) found.add(day);
  for (const [word, day] of Object.entries(DEVANAGARI_WEEKDAYS)) if (clause.includes(word)) found.add(day);
  for (const match of lower.matchAll(/\b(today|tonight|tomorrow|eod)\b/g)) found.add(match[1] === "eod" ? "end of day" : match[1]);
  for (const match of lower.matchAll(/\bend of (?:the )?(day|week|month)\b/g)) found.add(`end of ${match[1]}`);
  for (const match of lower.matchAll(new RegExp(`\\b(\\d{1,2})(?:st|nd|rd|th)?\\s+(?:of\\s+)?(${MONTHS})\\b`, "g"))) found.add(`${match[2]} ${Number(match[1])}`);
  for (const match of lower.matchAll(new RegExp(`\\b(${MONTHS})\\s+(\\d{1,2})(?:st|nd|rd|th)?\\b`, "g"))) found.add(`${match[1]} ${Number(match[2])}`);
  for (const match of lower.matchAll(/\bthe\s+(\d{1,2})(?:st|nd|rd|th)\b/g)) found.add(`the ${Number(match[1])}`);
  for (const match of lower.matchAll(/\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)/g)) {
    found.add(`${Number(match[1])}${match[2] ? `:${match[2]}` : ""} ${match[3].replace(/\./g, "")}`);
  }
  return [...found];
}

function objects(clause) {
  const lower = clause.toLowerCase();
  const found = new Set();
  for (const match of lower.matchAll(OBJECT_VERBS)) {
    if (FILLER_OBJECTS.has(match[2])) continue;
    const verb = VERB_ROOTS.find(([root]) => match[1].startsWith(root))[1];
    found.add(`${verb} ${match[2]}`);
  }
  return [...found];
}

const excerpt = (clause) => (clause.length > MAX_EXCERPT ? `${clause.slice(0, MAX_EXCERPT - 1).trimEnd()}…` : clause);
const label = (subject) => subject.charAt(0).toUpperCase() + subject.slice(1);

/**
 * [{ subject, commits, rulesOut, commitsClause, rulesOutClause }] for each deadline or
 * guaranteed/confirmed object that one clause commits to and another rules out. `commits` and
 * `rulesOut` are display excerpts (shortened with "…" if long); the *Clause fields are the full
 * clauses, which the review uses to select them in the transcript.
 */
export function findCommitmentConflicts(text) {
  const affirmed = new Map();
  const denied = new Map();
  for (const clause of clauses(text)) {
    const lower = clause.toLowerCase().replace(/’/g, "'");
    if (!COMMITMENT.test(lower)) continue;
    const subjects = [...deadlines(clause), ...objects(clause)];
    if (!subjects.length) continue;
    if (NEGATION.test(lower) || NEGATION.test(clause)) {
      subjects.forEach((subject) => denied.has(subject) || denied.set(subject, clause));
    } else if (!NOT_A_COMMITMENT.test(lower) && !clause.endsWith("?")) {
      subjects.forEach((subject) => affirmed.has(subject) || affirmed.set(subject, clause));
    }
  }
  // One entry per pair of clauses: a deadline and an object found in the same two clauses are the
  // same conflict, so the first subject (deadlines come first) labels it.
  const pairs = new Map();
  for (const subject of affirmed.keys()) {
    if (!denied.has(subject)) continue;
    const key = `${affirmed.get(subject)}\u0000${denied.get(subject)}`;
    if (!pairs.has(key)) {
      pairs.set(key, {
        subject: label(subject),
        commits: excerpt(affirmed.get(subject)),
        rulesOut: excerpt(denied.get(subject)),
        commitsClause: affirmed.get(subject),
        rulesOutClause: denied.get(subject),
      });
    }
  }
  return [...pairs.values()];
}
