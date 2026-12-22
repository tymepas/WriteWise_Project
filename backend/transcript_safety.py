"""Keeps AI transcript cleanup from changing what was said. Pure text functions: no AI call, no state.

The model returns a cleaned transcript and a list of suggested corrections. Neither is trusted:

- rebuild() lines the model's version up with the source word by word and writes the text again from the
  *source's* words. Only a small set of changes is taken over as routine: filler sounds that are never
  words, stuttered function words, punctuation, capitals and a few spacing fixes. Every other change is
  undone, so a number, a name or a "not" cannot disappear because the model did not mention it.
- A change that was undone can still be offered to the user, one at a time, as a suggestion.
- place_corrections() accepts a suggestion only if its wording is found exactly once in the source, its
  replacement adds no detail that was not said, and it does not overlap another one. Words it would drop
  although the speaker did not correct them are kept where that is certain, and named otherwise.
- Since Stage 2 (December 2026) a suggestion is offered for one click only if it is the speaker's own
  spoken correction, a filler or repeated word, or a similar-sounding recognition correction that touches
  no name and no protected word. A lost "not", condition, doubt or fact, an unsaid word and another name
  are withheld (withheld_reason), whether the model listed the change or made it silently; naming the lost
  words is no reason to offer it. A speaker's own correction that also changes a "not", a condition, a
  promise, a doubt or a figure is marked high-impact, so that the review asks for a second confirmation.
- review_points() names places in the transcript itself that can be read in two ways: two similar names,
  two days for one thing, two figures that sound alike. It decides nothing.

It compares words, not meaning. It cannot tell whether what was said is true, or whether punctuation
between two ordinary words shifts the emphasis.
"""
import difflib
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from secret_redaction import REDACTED, redact_secrets

# ---------- Vocabulary (English, Hindi in both scripts) ----------

NUMBER_WORDS = frozenset("""
zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen
seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand
million billion lakh lakhs crore crores half quarter dozen first second third
""".split())
# Spoken Hindi numbers that come up in corrections. Not complete (and without "do", "teen", "bees" and "saath",
# which are also ordinary words): an unknown one is treated as a word, which is still never changed without the user.
HINDI_NUMBERS = frozenset("""
ek chaar paanch panch chhe saat aath nau das tees chalis pachas sattar pachhattar
assi nabbe sau hazaar hazar एक दो तीन चार पांच पाँच छह सात आठ नौ दस बीस तीस चालीस पचास साठ सत्तर
पचहत्तर अस्सी नब्बे सौ हज़ार हजार लाख करोड़
""".split())
NEGATIONS = frozenset("""
not no never cannot can't won't don't doesn't didn't isn't aren't wasn't weren't shouldn't wouldn't
couldn't haven't hasn't hadn't mustn't nothing none nobody neither nor without unable nahi nahin
nahee mat na नहीं नही मत न
""".split())
COMMITMENTS = frozenset("""
will shall promise promised promises commit committed commitment guarantee guaranteed confirm confirmed
definitely certainly surely ensure must deliver pakka zaroor
""".split())
UNCERTAINTY = frozenset("""
maybe might perhaps probably possibly approximately around about roughly likely unlikely unsure
estimate shayad शायद lagbhag लगभग
""".split())
DATES = frozenset("""
monday tuesday wednesday thursday friday saturday sunday today tomorrow tonight yesterday weekend
january february march april may june july august september october november december
morning afternoon evening noon midnight eod week month year deadline aaj kal parso
somvar mangalvar budhvar guruvar shukravar shanivar ravivar सोमवार मंगलवार बुधवार गुरुवार शुक्रवार
शनिवार रविवार आज कल परसों मंडे फ्राइडे
""".split())
MONTHS = frozenset("january february march april june july august september october november december".split())
CONDITIONS = frozenset("""
if unless only except excluding including provided subject until till agar sirf tak अगर सिर्फ तक
""".split())

# Sounds that are never words in the supported languages. "ER" in capitals is left alone, and so are "like",
# "you know", "so" and "matlab": those often carry meaning, so removing them is offered, never done.
FILLER_SOUNDS = frozenset("um umm ummm uh uhh uhm er erm err hmm hmmm mmm अं अंम उम्म हम्म".split())
FILLER_PHRASES = frozenset("like you know basically sort of kind i mean so well matlab actually toh yaar मतलब".split())
# Only these are dropped when repeated. Many other repeats are meant or are correct grammar: "very very", "no no",
# "so so", "when I saw it it was gone", "I told you you could", "checked in in March", figures, and Hindi pairs
# such as "alag alag".
STUTTERED = frozenset("the a an and or but we i my our your".split())
# Small words the model sometimes tidies away. They are put back without bothering the user.
_MINOR = STUTTERED | frozenset("""
to of is are was it in on at for with he she they this be if so before after that there then just as by from
""".split())
# Words that tie a statement to a condition, a limit or another event. A sentence break beside one can cut the
# tie: "we will pay if they approve" is not "We will pay. If they approve, ...". So a break is neither added
# nor removed there.
TIES = frozenset("""
if unless only except excluding including provided until till when once after before while because whether without
agar sirf jab अगर सिर्फ जब
""".split())
# Words that decide yes or no on their own. Punctuation next to them can turn a sentence around
# ("No, we can deliver" / "No we can't deliver"), so it stays as it was in the source.
POLARITY = frozenset("""
no not never yes cannot nahi nahin nahee mat na haan ha नहीं नही मत न हाँ हां
""".split())
_ASKS = frozenset("""
who what when where why how which whose can could will would shall should do does did is are was were may
have has had am kya kab kaun kaise kyun kahan क्या कब कौन कैसे क्यों कहाँ
""".split())
# Spacing slips whose joined form means the same. "May be" / "maybe" or "every day" / "everyday" do not.
_JOINED = {("can", "not"): "cannot", ("e", "mail"): "email", ("web", "site"): "website", ("week", "end"): "weekend"}
_NO_APOSTROPHE = {word.replace("'", ""): word for word in NEGATIONS if word.endswith("n't")}

# Words that announce a spoken correction: "12 March, no, 14 March".
CORRECTION_MARKERS = frozenset("""
actually sorry no wait rather correction instead oops matlab nahi nahin नहीं नही मतलब सॉरी असल
""".split())
# Markers of more than one word. The browser's hint for the reviewer (findSpokenCorrections in
# frontend/src/lib/dictation/cleanup.js) has listed "i meant", "or rather", "scratch that" and "make that" since Phase 2;
# the server did not know them, so "six, make that eight" was withheld as a deletion the model had made up, and
# "sixty or rather sixty-five" was offered with the "or" left standing.
_MARKER_PHRASES = frozenset((("i", "mean"), ("i", "meant"), ("or", "rather"), ("make", "that"), ("scratch", "that")))
# These are ordinary words too ("please make that payment today", "that is what I meant"). They announce a correction
# only between two versions of one thing (_same_thing_twice); anywhere else they are words like any other.
_ORDINARY_TOO = frozenset((("i", "meant"), ("make", "that"), ("scratch", "that")))
# Words that say how firmly something is meant. A correction from one to another ("we will, I mean, we might") replaces
# it; the first one is not a word the correction merely left out.
_MODALS = frozenset("can could should would may will shall must might won't can't cannot couldn't shouldn't wouldn't".split())
# Times and days are dates to the reader, although a figure changes.
_TIME_WORDS = MONTHS | frozenset("am pm a.m p.m o'clock oclock baje बजे".split())
# Small words that carry nothing on their own once the words around them are gone.
_GLUE = _MINOR | frozenset("""
we i you they he she me us them has have had been be am as than too also very please ko ka ki ke se ne को का की के से ने
""".split())

# Titles before a person's name. The two written forms of one title are the same word to a reader.
TITLES = frozenset("mr mrs ms miss mister missus dr doctor prof professor sir madam shri smt sri श्री डॉक्टर डॉ".split())
_TITLE_FORMS = {"doctor": "dr", "mister": "mr", "missus": "mrs", "professor": "prof", "डॉक्टर": "डॉ"}
# Fillers as whole phrases. "I like the blue one" and "you know the size" use the same words as statements,
# so a phrase counts as a filler only where it is not followed or led by the words of such a statement.
_FILLER_RUNS = (("you", "know"), ("i", "mean"), ("sort", "of"), ("kind", "of"), ("like",), ("basically",), ("so",), ("well",),
                ("actually",), ("matlab",), ("toh",), ("yaar",), ("मतलब",))
_LIKES = frozenset("i you we they he she people who would i'd we'd you'd they'd to do don't does doesn't did didn't really also not".split())
_KNOWS_WHAT = frozenset("""
the a an this that these those my your his her our their its what how why where when who which whom it him them me us
everything nothing something someone somebody
""".split())
# How a sentence starts that only limits the one before it. A break the model adds in front of such a start cuts a
# statement from its condition, its "not", its doubt or its date: "We can ship. On Friday only if the payment arrives."
_LIMIT_STARTS = (("as", "long", "as"), ("so", "long", "as"), ("in", "case"), ("on", "condition"), ("subject", "to"), ("depending", "on"),
                 ("even", "if"), ("even", "though"), ("provided",), ("providing",), ("assuming",), ("maybe",), ("perhaps",),
                 ("probably",), ("possibly",), ("hopefully",), ("shayad",), ("शायद",), ("not",), ("never",), ("only",), ("unless",),
                 ("if",), ("except",), ("but", "not"), ("but", "only"), ("and", "not"), ("and", "only"), ("or", "not"))
_PREPOSITIONS = frozenset("on in at by for with to from during within per through via".split())
_SUBORDINATORS = frozenset("if unless when once while because although though since agar jab अगर जब".split())
_LIMIT_WORDS = frozenset("if unless only except provided until till agar sirf tak अगर सिर्फ तक".split())
# Figures that recognition confuses: "forty" and "fourteen", "80" and "18".
_SOUND_ALIKE_FIGURES = {
    **{a: b for a, b in zip("thirty forty fifty sixty seventy eighty ninety".split(),
                             "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())},
    **{str(tens): str(10 + tens // 10) for tens in range(30, 100, 10)},
}
_WEEKDAYS = frozenset("""
monday tuesday wednesday thursday friday saturday sunday somvar mangalvar budhvar guruvar shukravar shanivar ravivar
सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार
""".split())
_HAPPENS = frozenset("is are was were starts start begins begin opens open happens runs takes will be hai hoga होगा है".split())
# "The shop is closed on Sunday. Come on Sunday at ten.": a day that is ruled out, and the same day to come on.
_CLOSED = frozenset("closed shut band बंद".split())
_COME = frozenset("come visit collect meet deliver aana aao aaiye आना आओ आइए".split())

# ---------- Words with their positions ----------

_MARKS = "̀-ͯऀ-ॣ०-෿‌‍"
_LETTER = rf"(?:[^\W\d_]|[{_MARKS}])"
# Punctuation and spaces live between tokens. Everything else is a token, so a currency sign, a percent
# sign or an emoji cannot get lost between two words.
_BETWEEN = r"\s.,;:!?…'\"“”‘’()\[\]{}।॥\-–—"
_TOKEN = re.compile(
    rf"\d+(?:[.,:/]\d+)*{_LETTER}*|[^\W\d_]{_LETTER}*(?:['’]{_LETTER}+)*\d*|[ऀ-ॣ०-෿]{_LETTER}*"
    rf"|(?<![\w)])-(?=\d)|[^{_BETWEEN}]"
)


@dataclass(frozen=True)
class Token:
    text: str
    start: int
    end: int
    key: str


def _key(word: str) -> str:
    word = word.casefold().replace("’", "'")
    return _NO_APOSTROPHE.get(word, word)


def tokenize(text: str) -> List[Token]:
    return [Token(m.group(0), m.start(), m.end(), _key(m.group(0))) for m in _TOKEN.finditer(text)]


def _is_number(key: str) -> bool:
    return key[:1].isdigit() or key in NUMBER_WORDS or key in HINDI_NUMBERS


def _details(tokens: List[Token]) -> Counter:
    """The words whose change would change the meaning: figures, dates, negations, promises, conditions."""
    vocabularies = (("negation", NEGATIONS), ("commitment", COMMITMENTS), ("date", DATES),
                    ("condition", UNCERTAINTY | CONDITIONS))
    found = Counter()
    for token in tokens:
        # A currency or percent sign belongs to its figure.
        if _is_number(token.key) or not any(ch.isalnum() for ch in token.key):
            found[("number", token.key)] += 1
        else:
            kind = next((name for name, words in vocabularies if token.key in words), None)
            if kind:
                found[(kind, token.key)] += 1
    return found


def _scripts(text: str) -> set:
    return {"devanagari" if "ऀ" <= ch <= "ॿ" else "latin" if ch.isascii() or "À" <= ch <= "ɏ" else "other"
            for ch in text if ch.isalpha()}


def utf16(text: str, index: int) -> int:
    """A Python character index as a JavaScript string index (an emoji counts as two there)."""
    return len(text[:index].encode("utf-16-le")) // 2


# ---------- The routine cleaned text ----------

@dataclass
class Edit:
    """Something the model changed that is not routine: source tokens first..last (inclusive) to `proposed`."""
    first: int
    last: int
    proposed: str
    kind: str = ""  # "filler" or "repeated" for a deletion of that sort, "moved" for a change of order


@dataclass
class Rebuilt:
    text: str
    spans: Dict[int, Tuple[int, int]]  # source token index -> position in `text`
    edits: List[Edit] = field(default_factory=list)
    added: int = 0  # places where the model added words that were not said
    # Dates beside a sentence break the model added: "we will call you Monday the office is closed" can be read two ways.
    breaks_at: List[str] = field(default_factory=list)
    rejected: bool = False  # the model rewrote the text, so its version was not used at all

    def span(self, first: int, last: int) -> Optional[Tuple[int, int]]:
        """Where source words first..last are now. Filler sounds at either end are no longer there."""
        left = [i for i in range(first, last + 1) if i in self.spans]
        return (self.spans[left[0]][0], self.spans[left[-1]][1]) if left else None


# Below these shares of common words the answer is a rewrite, a translation (few of its words were said) or a
# summary (it covers little of the source).
MIN_SAID = 0.6
MIN_COVERED = 0.4
MAX_EDIT_WORDS = 30


def _is_filler_sound(token: Token) -> bool:
    return token.key in FILLER_SOUNDS and not (token.text.isupper() and len(token.text) > 1)


def _routine_deletion(source: List[Token], first: int, last: int) -> bool:
    words = [t for t in source[first:last] if not _is_filler_sound(t)]
    if not words:
        return True
    # "we we need": the same word directly before or after the deleted one.
    return len(words) == 1 and words[0].key in STUTTERED and any(
        0 <= i < len(source) and source[i].key == words[0].key for i in (first - 1, last))


def _marks(gap: str) -> str:
    return "".join(gap.split())


def rebuild(source: str, proposed: str) -> Rebuilt:
    """The source with the model's routine changes, and the other changes it made."""
    src, new = tokenize(source), tokenize(proposed)
    unchanged = Rebuilt(source, {i: (t.start, t.end) for i, t in enumerate(src)})
    if not src:
        return unchanged
    codes = difflib.SequenceMatcher(None, [t.key for t in src], [t.key for t in new], autojunk=False).get_opcodes()
    common = sum(i2 - i1 for tag, i1, i2, _, _ in codes if tag == "equal")
    fillers = sum(t.key in FILLER_SOUNDS for t in src)
    if common < MIN_SAID * len(new) or common < MIN_COVERED * max(1, len(src) - fillers):
        unchanged.rejected = True
        return unchanged

    kept: List[Tuple[int, Optional[int]]] = []  # (source index, index in the model's version or None)
    edits: List[Edit] = []
    added = 0
    joined = {}
    for tag, i1, i2, j1, j2 in codes:
        if tag == "equal":
            kept.extend((i1 + k, j1 + k) for k in range(i2 - i1))
            continue
        if tag == "delete" and _routine_deletion(src, i1, i2):
            continue
        pair = tuple(t.key for t in src[i1:i2])
        if tag == "replace" and j2 - j1 == 1 and _JOINED.get(pair) == new[j1].key:
            # One word now; it stands for both source words.
            joined[i1] = new[j1].text
            kept.append((i1, j1))
            continue
        # Not routine: the source words stay. An addition with nothing removed is simply left out.
        # Filler sounds among them may still go, unless the model itself kept them.
        kept.extend((i, None) for i in range(i1, i2) if not (tag == "delete" and _is_filler_sound(src[i])))
        if tag == "insert":
            added += 1
        elif tag == "delete" and all(t.key in _MINOR or t.key in FILLER_SOUNDS or not any(map(str.isalnum, t.key))
                                     for t in src[i1:i2]):
            pass  # an article or a currency sign that went missing: put back, nothing to ask
        elif i2 - i1 <= MAX_EDIT_WORDS:
            edits.append(_edit(src, new, proposed, i1, i2, j1, j2))
        else:
            added += 1

    text, spans, breaks_at = _write(source, src, proposed, new, kept, joined)
    return Rebuilt(text, spans, edits, added, breaks_at)


def _edit(src, new, proposed, i1, i2, j1, j2) -> Edit:
    run = [t.key for t in src[i1:i2]]
    counts, theirs = Counter(t.key for t in src), Counter(t.key for t in new)
    kind = ""
    if j1 == j2 and all(key in FILLER_PHRASES or key in FILLER_SOUNDS for key in run):
        kind = "filler"
    elif j1 == j2 and (run == [t.key for t in src[max(0, i1 - len(run)):i1]] or run == [t.key for t in src[i2:i2 + len(run)]]):
        kind = "repeated"
    elif any(theirs[key] >= counts[key] for key in set(run) - {t.key for t in new[j1:j2]} - _MINOR):
        # Words that went elsewhere in the model's version: offering half of a reordering would lose them.
        kind = "moved"
    if j1 == j2:
        # A deletion is shown with the words around it, so there is something to replace it with.
        before, after = i1 > 0 and j1 > 0, i2 < len(src) and j2 < len(new)
        i1, j1 = (i1 - 1, j1 - 1) if before else (i1, j1)
        i2, j2 = (i2 + 1, j2 + 1) if after else (i2, j2)
    return Edit(i1, i2 - 1, proposed[new[j1].start:new[j2 - 1].end] if j2 > j1 else "", kind)


_BREAK = re.compile(r"[.!?;।\n]")


def _write(source, src, proposed, new, kept, joined) -> Tuple[str, Dict[int, Tuple[int, int]], List[str]]:
    """Source words in source order, with the model's capitals and the punctuation it may decide."""
    out, spans, length = [], {}, 0
    breaks_at: List[str] = []
    sentence_start = None
    sentence: List[str] = []  # the words of the sentence being written

    def gap_after(tokens, text, index):
        return text[tokens[index].end: tokens[index + 1].start if index + 1 < len(tokens) else len(text)]

    for position, (i, j) in enumerate(kept):
        token = src[i]
        # The model's capital is taken over only together with its punctuation.
        theirs = j is not None and position == 0 and j == 0
        if position:
            prev_i, prev_j = kept[position - 1]
            follows = j is not None and prev_j is not None and j == prev_j + 1
            # All punctuation the source has between the two words, also around a removed filler.
            spoken = "".join(gap_after(src, source, k) for k in range(prev_i, i))
            theirs_gap = gap_after(new, proposed, prev_j) if follows else None
            # A break the model adds here: does what follows only limit what stands before it?
            cut = bool(theirs_gap is not None and _BREAK.search(theirs_gap) and not _BREAK.search(spoken)
                       and _cuts_off_a_limit(sentence, _until_the_next_break(source, src, proposed, new, kept, position)))
            gap, turned_down = _choose_gap(spoken, theirs_gap, src[prev_i].key, token.key, sentence_start, cut)
            theirs = follows and not turned_down
            if _BREAK.search(gap) and not _BREAK.search(spoken):
                breaks_at.extend(src[k].text for k in (prev_i, i) if src[k].key in DATES)
            out.append(gap)
            length += len(gap)
            if re.search(r"[.!?।\n]", gap):
                sentence_start = None
                sentence = []
        word = joined.get(i) or (new[j].text if theirs else token.text)
        # "US" or "IT" must not become "us" or "it".
        if i not in joined and token.text.isupper() and len(token.text) > 1:
            word = token.text
        sentence_start = sentence_start or token.key
        sentence.append(token.key)
        spans[i] = (length, length + len(word))
        out.append(word)
        length += len(word)

    last_i, last_j = kept[-1]
    source_tail = source[src[-1].end:] if last_i == len(src) - 1 else gap_after(src, source, last_i)
    tail = proposed[new[-1].end:] if last_j is not None and last_j == len(new) - 1 else source_tail
    if not _allowed(tail) or ("?" in tail) != ("?" in source_tail) and not ("?" in tail and sentence_start in _ASKS):
        tail = source_tail or "."
    first_i, first_j = kept[0]
    lead = proposed[: new[0].start] if first_j == 0 else source[: src[0].start] if first_i == 0 else ""
    lead = lead if _allowed(lead) else ""
    text = lead + "".join(out) + tail
    shifted = {i: (a + len(lead), b + len(lead)) for i, (a, b) in spans.items()}
    return text.rstrip(), shifted, list(dict.fromkeys(breaks_at))


def _allowed(gap: str) -> bool:
    return re.fullmatch(rf"[{_BETWEEN}]*", gap) is not None


MAX_SENTENCE_LOOKAHEAD = 16


def _until_the_next_break(source, src, proposed, new, kept, position) -> List[str]:
    """The words from kept[position] up to the next sentence break, the model's where it kept the words in a row,
    the source's otherwise."""
    keys = []
    for q in range(position, min(len(kept), position + MAX_SENTENCE_LOOKAHEAD)):
        i, j = kept[q]
        keys.append(src[i].key)
        if q + 1 == len(kept):
            break
        next_i, next_j = kept[q + 1]
        if j is not None and next_j == j + 1:
            gap = proposed[new[j].end:new[next_j].start]
        else:
            gap = source[src[i].end:src[next_i].start]
        if _BREAK.search(gap):
            break
    return keys


def _cuts_off_a_limit(before: List[str], after: List[str]) -> bool:
    """Whether a new sentence that starts with `after` would only limit the statement `before`: a condition, a "not",
    a doubt, or a time or place that belongs to it. Word patterns: it knows no grammar, so it errs towards keeping the
    transcript's own form, which is always a possible reading."""
    if not before or not after:
        return False
    if any(tuple(after[:len(start)]) == start for start in _LIMIT_STARTS):
        return True
    if after[0] in _PREPOSITIONS:
        # "We do not ship. On Sundays." / "We can ship. On Friday only if ..." / "If the payment arrives. On Thursday we ..."
        return len(after) <= 3 or before[0] in _SUBORDINATORS or any(key in _LIMIT_WORDS for key in after)
    return False


def _choose_gap(source_gap, new_gap, before, after, sentence_start, cut=False) -> Tuple[str, bool]:
    """(what to put between two words, whether the model's punctuation was turned down)."""
    if new_gap is None:
        # Around a removed filler sound the source has two gaps in a row (", , " or two spaces).
        gap = re.sub(r"([,.;:])(?:\s*[,.;:])+", r"\1", source_gap)
        return (gap if "\n" in gap else re.sub(r"[ \t]+", " ", gap)), False
    # "example.com", "a.m.", "follow-up": one written form. "10-15", "1 50": figures.
    if source_gap and not re.search(r"\s", source_gap) or _is_number(before) and _is_number(after) and "-" not in new_gap:
        return source_gap, new_gap != source_gap
    was, now = _marks(source_gap), _marks(new_gap)
    changed = was != now
    polar = {before, after} & POLARITY or before in NEGATIONS
    question = ("?" in was) != ("?" in now) and not ("?" in now and sentence_start in _ASKS)
    tie = {before, after} & TIES and bool(_BREAK.search(source_gap)) != bool(_BREAK.search(new_gap))
    if not _allowed(new_gap) or changed and (polar or question) or tie or cut:
        return (was + " " if was else " "), True
    return new_gap if new_gap else source_gap, False


# ---------- Suggested corrections ----------

MAX_CORRECTION_CHARS = 300
_OUTER = " \t\r\n.,;:!?…।\"“”'‘’"


@dataclass
class Correction:
    first: int
    last: int
    original: str
    proposed: str
    reason: str
    category: str
    also_removes: List[str] = field(default_factory=list)
    # For the speaker's own correction: the kinds of material meaning it changes besides what was corrected
    # ("negation", "condition", "uncertainty", "commitment", "number", "date"). Empty for an ordinary suggestion.
    high_impact: List[str] = field(default_factory=list)


def find_words(source: List[Token], excerpt: str) -> List[int]:
    """Where the excerpt's words occur in a row (index of the first one), whatever the punctuation."""
    keys = [t.key for t in tokenize(excerpt)]
    if not keys:
        return []
    all_keys = [t.key for t in source]
    return [i for i in range(len(all_keys) - len(keys) + 1) if all_keys[i:i + len(keys)] == keys]


def categorise(original: str, proposed: str, claimed: str = "", parts: Optional[Tuple[int, int]] = None) -> str:
    """What is being corrected. The words win over what the model calls it. `parts` is _retake() of the model's own
    proposal, if words were kept since; what a suggestion merely leaves out is named by also_removed()."""
    said, wanted = tokenize(original), tokenize(proposed)
    parts = parts or _retake(said, wanted)
    if parts:
        # Compare the two versions. The "no" of "12 March, no, 14 March" announces the correction; no refusal is lost.
        said = said[:parts[0]]
    before, after = _details(said), _details(wanted)
    lost, gained = {kind for kind, _ in before - after}, {kind for kind, _ in after - before}
    order = ("negation", "commitment", "number", "date", "condition")
    kind = next((k for k in order if k in lost & gained), None) or next((k for k in order if k in lost | gained), None)
    if kind and not (parts and claimed in ("name", "term") and kind not in lost & gained | {"negation", "commitment"}):
        # "12 March" to "14 March" or "5 pm" to "6 pm" changes a figure, but to the reader it is a date or time.
        dated = all(any(t.key in _TIME_WORDS or re.fullmatch(r"\d[\d:.]*[ap]m", t.key) for t in tokens)
                    or re.search(r"(?i)\b[ap]\.m\b", text) for tokens, text in ((said, original), (wanted, proposed)))
        return "date" if kind == "number" and dated else kind
    gone = Counter(t.key for t in said) - Counter(t.key for t in wanted)
    new = Counter(t.key for t in wanted) - Counter(t.key for t in said)
    if gone and not new and all(key in FILLER_PHRASES or key in FILLER_SOUNDS for key in gone):
        return "filler"
    return claimed if claimed in ("name", "term", "filler") else "wording"


def _marker_phrase(tokens: List[Token], i: int) -> Optional[Tuple[str, ...]]:
    """The two-word marker that word i is part of ("I mean", "or rather", "make that"), or None."""
    for pair in (tuple(t.key for t in tokens[i:i + 2]), tuple(t.key for t in tokens[max(0, i - 1):i + 1])):
        if pair in _MARKER_PHRASES:
            return pair
    return None


def _is_marker(tokens: List[Token], i: int) -> bool:
    """A word that announces a correction: one of CORRECTION_MARKERS, or either word of a marker of two words."""
    return tokens[i].key in CORRECTION_MARKERS or _marker_phrase(tokens, i) is not None


def _only_between_versions(tokens: List[Token], i: int) -> bool:
    """Whether word i is a marker only because of a phrase that is also ordinary speech ("make that", "I meant")."""
    return tokens[i].key not in CORRECTION_MARKERS and _marker_phrase(tokens, i) in _ORDINARY_TOO


def _same_thing_twice(first: List[Token], second: List[Token]) -> bool:
    """Two versions of one thing: a word of the first comes again in the second ("one large coffee, make that two large
    coffees"), or the first ends on a figure or a day and the second starts with one ("Tuesday, make that Wednesday").
    "Send it today, make that payment tomorrow" has neither: two instructions, of which none corrects the other."""
    if {t.key for t in first if t.key not in _GLUE} & {t.key for t in second if t.key not in _GLUE}:
        return True
    ends, starts = [u for u in _units(first) if u[0] or u[1][0] not in _GLUE], [u for u in _units(second) if u[0] or u[1][0] not in _GLUE]
    return bool(ends and starts) and ends[-1][0] in ("number", "date") and ends[-1][0] == starts[0][0]


def _stance(token: Token) -> bool:
    """A modal verb, a doubt or a "not": how firmly something is said."""
    return token.key in _MODALS or token.key in NEGATIONS or token.key in UNCERTAINTY


def _retake(said: List[Token], wanted: List[Token]) -> Optional[Tuple[int, int]]:
    """For "first version, marker, second version" with the second version proposed: (end of the first version,
    start of the second). None for anything else."""
    start = len(said) - len(wanted)
    if start < 2 or not wanted or [t.key for t in said[start:]] != [t.key for t in wanted]:
        return None
    for i in range(1, start):
        if not _is_marker(said, i):
            continue
        # "No" and "नहीं" also refuse things. They announce a correction only right before the second version.
        if said[i].key in NEGATIONS and not all(_is_marker(said, k) for k in range(i, start)):
            continue
        # "70 form jama nahi, 75 form": "nahi" also ends a refusal. It counts only if all of it is said again.
        if said[i].key in NEGATIONS and said[i].key != "no" and i > len(wanted):
            continue
        if any(said[k].key in NEGATIONS and not _is_marker(said, k) for k in range(i, start)):
            return None
        # "Make that", "scratch that", "I meant": a marker only where the same thing is said twice, and only with the
        # second version right behind it. In "send it today make that payment tomorrow" a suggestion of "tomorrow" alone
        # would pass over "payment": the words after the marker are then no second version, and nothing is offered.
        if _only_between_versions(said, i) and not (all(_is_marker(said, k) for k in range(i, start)) and _same_thing_twice(
                [t for k, t in enumerate(said[:i]) if not _is_marker(said, k)], said[start:])):
            continue
        while i > 1 and said[i - 1].key == "no":  # "no wait", "no sorry"
            i -= 1
        return i, start
    return None


_KINDS = (("negation", NEGATIONS), ("commitment", COMMITMENTS), ("date", DATES), ("condition", UNCERTAINTY | CONDITIONS))


def _kind(token: Token) -> Optional[str]:
    """The class _details() gives one word, without building a counter for it (it is asked for every word of a transcript)."""
    key = token.key
    if _is_number(key) or not any(ch.isalnum() for ch in key):
        return "number"
    return next((name for name, words in _KINDS if key in words), None)


def _units(tokens: List[Token]) -> List[Tuple[Optional[str], Tuple[str, ...], List[Token]]]:
    """Tokens with neighbouring figures taken together, so "ninety" and "ninety-five" are one thing each."""
    units = []
    for token in tokens:
        kind = _kind(token)
        if units and kind == "number" == units[-1][0]:
            units[-1] = ("number", units[-1][1] + (token.key,), units[-1][2] + [token])
        else:
            units.append((kind, (token.key,), [token]))
    return units


def keep_unrelated(source: str, tokens: List[Token], first: int, last: int, proposed: str,
                   parts: Optional[Tuple[int, int]]) -> str:
    """The replacement, with the spoken words it leaves out although the correction is not about them.

    "70 interviews today, sorry, we completed 75 interviews" corrects the figure; "today" still stands. This is
    done only when the replacement has the shape of the start of the first version ("70 interviews" /
    "75 interviews") and nothing after it speaks of the same kind of detail. Only words from the transcript
    are added, in the order they were said. In every other case the replacement stays as it is.
    """
    said, wanted = tokens[first:last + 1], tokenize(proposed)
    if not parts:
        return proposed
    version, target = _units(said[:parts[0]]), _units(wanted)
    rest = version[len(target):]
    if not rest or any(a[1] != b[1] and (a[0] not in ("number", "date") or a[0] != b[0]) for a, b in zip(version, target)):
        return proposed
    if any(kind == "negation" for kind, _, _ in rest):
        return proposed  # it could be the refusal or the start of the correction, so it is named instead
    # "We completed" between the marker and the second version must be a repetition, not something new.
    outside = {t.key for t in tokens[:first] + tokens[last + 1:]} | {t.key for t in said[:parts[0]]} | _GLUE
    if any(not _is_marker(said, i) and said[i].key not in outside for i in range(*parts)):
        return proposed
    # "... 75 interviews tomorrow": the speaker gave a new time, so the old one must not come back. And "we will, I mean,
    # we | might attend": the "will" is what was corrected, by the "might" that follows. Putting it back gave "we will
    # might attend", and hid that the correction changes a promise.
    kinds = {kind for kind, _, _ in rest if kind}
    firm = any(_stance(t) for _, _, unit in rest for t in unit)
    for i in range(last + 1, len(tokens)):
        if re.search(r"[.!?;।\n]", source[tokens[i - 1].end:tokens[i].start]):
            break
        if _kind(tokens[i]) in kinds or tokens[i].key in {key for _, keys, _ in rest for key in keys}:
            return proposed
        if firm and i == last + 1 and _stance(tokens[i]):
            return proposed  # the word that took its place stands right behind the suggestion
    return f"{proposed} {source[rest[0][2][0].start:rest[-1][2][-1].end]}"


def also_removed(tokens: List[Token], first: int, last: int, proposed: str, parts: Optional[Tuple[int, int]]) -> List[str]:
    """Words that would vanish from the transcript although nothing in the replacement stands for them."""
    said, wanted = tokens[first:last + 1], tokenize(proposed)
    left = {t.key for t in tokens[:first] + tokens[last + 1:]} | {t.key for t in wanted}
    named = []
    codes = difflib.SequenceMatcher(None, [t.key for t in said], [t.key for t in wanted], autojunk=False).get_opcodes()
    # A figure, date or similar in the replacement stands for one that was corrected. Without a spoken correction,
    # only a new one does: "seventy boxes" says nothing about the "two vans" that went. A condition, a hedge or a
    # "not" is never made up for by another one, so those are always named.
    corrected = parts or any(_is_marker(said, i) and t.key not in NEGATIONS and not _only_between_versions(said, i) for i, t in enumerate(said))
    new = {j for tag, _, _, j1, j2 in codes if tag != "equal" for j in range(j1, j2)}
    stands_for = Counter(kind for kind, _, _ in _units([t for j, t in enumerate(wanted) if _kind(t) in ("number", "date", "commitment")
                                                          and (corrected or j in new)]))
    swapped = {i for tag, i1, i2, j1, j2 in codes if tag == "replace" and i2 - i1 <= j2 - j1 for i in range(i1, i2)}
    position = 0
    for kind, _, unit in _units(said):
        places = range(position, position + len(unit))
        position += len(unit)
        lost = [t for i, t in zip(places, unit) if t.key not in left and i not in swapped and t.key not in FILLER_SOUNDS
                and not (_is_marker(said, i) and (parts[0] <= i < parts[1] if parts else t.key not in NEGATIONS))]
        if not lost or kind is None and all(t.key in _GLUE for t in lost):
            continue
        if kind and stands_for[kind] > 0:
            stands_for[kind] -= 1
            continue
        named.extend(t.text for t in lost)
    return list(dict.fromkeys(named))


def own_correction(source: str, tokens: List[Token], first: int, last: int, proposed: str) -> Optional[Tuple[int, int]]:
    """_retake() for a suggestion that also holds unchanged words before or after the correction, as the ones do that
    are made from a change in the model's text: "need forty, sorry, forty" to "need forty", where "-five" follows.
    Returns (end of the first version, start of the second) counted in the suggestion's words, or None when the
    speaker did not correct themselves here."""
    said, wanted = tokens[first:last + 1], tokenize(proposed)
    exact = _retake(said, wanted)
    if exact:
        return exact
    # What follows in the same sentence belongs to the second version: "... किए नहीं पचहत्तर | फॉर्म जमा किए".
    rest = []
    for i in range(last + 1, min(len(tokens), last + 1 + MAX_SENTENCE_LOOKAHEAD)):
        if _BREAK.search(source[tokens[i - 1].end:tokens[i].start]):
            break
        rest.append(tokens[i])
    said_keys, wanted_keys = [t.key for t in said], [t.key for t in wanted]
    common = 0
    while common < min(len(said_keys), len(wanted_keys)) and said_keys[common] == wanted_keys[common]:
        common += 1
    for skip in range(common, -1, -1):
        found = _retake(said[skip:] + rest, wanted[skip:] + rest)
        if not found or found[1] + skip > len(said):
            continue
        end, start = found[0] + skip, found[1] + skip
        # The first version has to say something: "no, no, we" is emphasis, not a correction.
        if any(not _is_marker(said, i) and said[i].key not in FILLER_SOUNDS for i in range(skip, end)):
            return end, start
    return _reworded_retake(said, wanted)


def _reworded_retake(said: List[Token], wanted: List[Token]) -> Optional[Tuple[int, int]]:
    """"70 interviews today. Actually, sorry, we completed 75 interviews" with "75 interviews today" proposed: the second
    version, without the words it only repeats and with words of the first version that it did not correct.

    Only for a marker that cannot be a refusal ("sorry", "I mean", "actually"; never "no" or "nahi"), only when the
    proposal uses no word that was not in the two versions, and only when it keeps every figure, date, "not", promise,
    condition and doubt of the second version: what the speaker ended on is theirs, and a suggestion that drops part
    of it is a deletion the model inferred."""
    strong = [i for i in range(1, len(said)) if _is_marker(said, i) and said[i].key not in NEGATIONS]
    if not strong:
        return None
    end = start = strong[-1]
    while end > 1 and _is_marker(said, end - 1):
        end -= 1
    while start < len(said) and _is_marker(said, start):
        start += 1
    first, second = said[:end], said[start:]
    if not second or not any(not _is_marker(said, i) and said[i].key not in FILLER_SOUNDS for i in range(end)):
        return None
    if _only_between_versions(said, strong[-1]) and not _same_thing_twice([t for k, t in enumerate(first) if not _is_marker(said, k)], second):
        return None
    available = Counter(t.key for t in first + second)
    proposed = Counter(t.key for t in wanted)
    if proposed - available:
        return None
    ended_on = Counter(t.key for t in second if _kind(t))
    # What the second version brought has to be in the proposal: one that returns to the first version is no correction.
    earlier = {t.key for t in first}
    brought = [t.key for t in second if t.key not in _GLUE and t.key not in earlier] or [t.key for t in second if t.key not in _GLUE]
    if ended_on - proposed or not any(key in proposed for key in brought):
        return None
    return end, start


_JOINS = frozenset("and or but plus also aur ya lekin par और या लेकिन".split())
_STARTS_A_STATEMENT = frozenset("is are was were will would has have had did does do can could should may might must seems seemed "
                                "hai hain tha thi hoga hogi honge है हैं था थे थी होगा होगी होंगे".split())


def speakers_last_version(source: str, tokens: List[Token], first: int, last: int, proposed: str) -> Optional[str]:
    """"70 visits today, actually 75 visits yesterday" with "75 visits" proposed: the suggestion follows the speaker's
    correction and stops before the end of what they ended on. The correction is the speaker's and stays available;
    the rest of their sentence is not the model's to drop. So what is offered is the suggestion continued to the end of
    the second version, in the speaker's own words ("75 visits yesterday"), or nothing new.

    Only after a marker that cannot be a refusal ("sorry", "I mean", "actually"; never "no" or "nahi"); only when the
    proposal is one unbroken run of words of the second version (a proposal that leaves a word out of the middle, a
    "not" for one, is no shortened correction and is withheld as before); only when the words before that run just
    repeat the words before the excerpt ("Call Mr Shah, actually call Mr Shaw tomorrow"); and only when the proposal
    itself has something the second version brought and is not half of a figure."""
    said, wanted = tokens[first:last + 1], [t.key for t in tokenize(proposed)]
    strong = [i for i in range(1, len(said)) if _is_marker(said, i) and said[i].key not in NEGATIONS]
    if not strong or not wanted:
        return None
    start = strong[-1]
    while start < len(said) and _is_marker(said, start):
        start += 1
    second = said[start:]
    keys = [t.key for t in second]
    # A correction has two versions of one thing: a word of the first comes again in the second ("visits"), or a figure
    # or a day stands for a figure or a day. "I actually like the blue one" has a marker and no second version. And
    # "70 and actually 75 visits happened" adds; it does not correct.
    before = [t for t in said[:strong[-1]] if not _is_marker(said, said.index(t))]
    shared = {t.key for t in before if t.key not in _GLUE} & set(keys)
    kinds = {_kind(t) for t in before} & {_kind(t) for t in second} & {"number", "date"}
    if not before or before[-1].key in _JOINS or not (shared or kinds):
        return None
    runs = [i for i in range(len(keys) - len(wanted) + 1) if keys[i:i + len(wanted)] == wanted]
    if len(runs) != 1 or runs[0] + len(wanted) == len(keys):     # not there, there twice, or nothing was dropped
        return None
    at, after = runs[0], runs[0] + len(wanted)
    lead = keys[:at]
    if lead and lead != [t.key for t in tokens[max(0, first - len(lead)):first]]:
        return None
    # "70 thousand, actually 75 thousand WAS their first ask": what follows is a statement of its own about the new
    # figure, not the rest of a corrected one.
    if second[after].key in _STARTS_A_STATEMENT:
        return None
    # "forty, sorry, forty-five" with "forty" proposed goes back to the first version: it has to hold something the
    # second version brought, and it may not be half of a figure ("seventy" of "seventy-five").
    earlier = {t.key for t in said[:strong[-1]]}
    brought = {t.key for t in second if t.key not in _GLUE and t.key not in earlier}
    number = lambda token: _kind(token) == "number"
    if not brought & set(wanted) or number(second[after - 1]) and number(second[after]) or at and number(second[at - 1]) and number(second[at]):
        return None
    # "kal 70 visits hue, matlab 75 visits parso honge" with the excerpt from "70": the day of the first version stands
    # in front of the excerpt and would stay beside the day of the second. Two days in one sentence is no correction.
    ahead = []
    for i in range(first - 1, -1, -1):
        if _BREAK.search(source[tokens[i].end:tokens[i + 1].start]):
            break
        ahead.append(tokens[i])
    if {_kind(t) for t in ahead} & {_kind(t) for t in second[after:]} & {"number", "date"}:
        return None
    return source[second[at].start:second[-1].end]


def _sound(text: str) -> str:
    letters = "".join(ch for ch in text.casefold() if ch.isalpha() or "ऀ" <= ch <= "ॿ")
    for spelling, sound in (("ph", "f"), ("ck", "k"), ("c", "k"), ("q", "k"), ("z", "s"), ("y", "i"), ("oo", "u"), ("ee", "i")):
        letters = letters.replace(spelling, sound)
    return re.sub(r"(.)\1+", r"\1", letters)


SOUNDS_ALIKE = 0.6


def sounds_alike(said: str, proposed: str) -> bool:
    """Whether two wordings could be one sound heard twice: "blood pleasure" and "blood pressure", "cooper netties" and
    "Kubernetes". Letters only; it knows nothing about meaning, so it never decides alone (withheld_reason)."""
    plain = lambda text: "".join(ch for ch in text.casefold() if ch.isalpha() or "ऀ" <= ch <= "ॿ")
    a, b = plain(said), plain(proposed)
    if not a or not b:
        return False
    return max(difflib.SequenceMatcher(None, a, b, autojunk=False).ratio(),
               difflib.SequenceMatcher(None, _sound(said), _sound(proposed), autojunk=False).ratio()) >= SOUNDS_ALIKE


def _skeleton(key: str) -> str:
    """The first letter and the consonants after it: "sheikh" and "shaikh", "meera" and "mira" share one."""
    word = key
    for spelling, sound in (("sh", "S"), ("ch", "C"), ("th", "T"), ("ph", "f"), ("kh", "k"), ("gh", "g"), ("ck", "k")):
        word = word.replace(spelling, sound)
    word = word.replace("c", "k").replace("q", "k").replace("z", "s")
    return re.sub(r"(.)\1+", r"\1", word[:1] + re.sub(r"[aeiouhwy']", "", word[1:]))


def similar_names(a: str, b: str) -> bool:
    """Two different spellings that could be one name. It never shows that they are one person."""
    if a == b or a[:1] != b[:1] or min(len(a), len(b)) < 3:
        return False
    one, other = _skeleton(a), _skeleton(b)
    return one == other and (len(one) >= 2 or difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.7)


def is_name(source: str, tokens: List[Token], i: int) -> bool:
    """Whether the word stands where a person's or a company's name stands: after a title, or written with a capital
    inside a sentence. A name the recogniser wrote in small letters without a title is not recognised."""
    token = tokens[i]
    if token.key in TITLES or not token.text[:1].isalpha() or _kind(token):
        return False
    if i and tokens[i - 1].key in TITLES:
        return True
    if not token.text[:1].isupper() or token.text.isupper() or len(token.text) < 2 or token.key in ("i", "i'm", "i'll", "i've", "i'd"):
        return False
    starts = i == 0 or bool(_BREAK.search(source[tokens[i - 1].end:token.start]))
    if not starts:
        return True
    # At the start of a sentence every word has a capital. "Priya Menon called": the next word decides.
    return i + 1 < len(tokens) and tokens[i + 1].text[:1].isupper() and not tokens[i + 1].text.isupper() \
        and not _kind(tokens[i + 1]) and not _BREAK.search(source[token.end:tokens[i + 1].start])


def _spelled_out(tokens: List[Token], old: str, new: str) -> bool:
    """The speaker spells the name themselves: "Shaikh with an a, not Sheikh"."""
    keys = [t.key for t in tokens]
    for i, key in enumerate(keys):
        if key != new:
            continue
        clause = keys[i + 1:i + 9]
        letter = any(clause[k] == "with" and clause[k + 1] in ("a", "an") and len(clause[k + 2]) == 1 for k in range(len(clause) - 2))
        cue = letter or any(word in ("spelled", "spelt", "spelling") for word in clause)
        if cue and any(clause[k] == "not" and clause[k + 1] == old for k in range(len(clause) - 1)):
            return True
    return False


def _spelling_clause(run: List[Token], before: Optional[Token]) -> bool:
    """"with an a, not Sheikh" directly after "Shaikh": a spoken spelling, which is no statement that could be lost."""
    keys = [t.key for t in run]
    return bool(before) and len(keys) >= 5 and keys[0] == "with" and keys[1] in ("a", "an") and len(keys[2]) == 1 \
        and keys[-2] == "not" and similar_names(keys[-1], before.key)


def _is_filler_run(tokens: List[Token], first: int, last: int) -> bool:
    """Whether words first..last-1 are filler sounds and whole filler phrases that stand where a filler stands."""
    i = first
    while i < last:
        if tokens[i].key in FILLER_SOUNDS:
            i += 1
            continue
        phrase = next((p for p in _FILLER_RUNS if tuple(t.key for t in tokens[i:i + len(p)]) == p and i + len(p) <= last), None)
        if not phrase:
            return False
        following = tokens[i + len(phrase)].key if i + len(phrase) < len(tokens) else ""
        if phrase == ("like",) and i and tokens[i - 1].key in _LIKES:
            return False  # "I like the blue one"
        if phrase == ("you", "know") and following in _KNOWS_WHAT:
            return False  # "you know the size"
        i += len(phrase)
    return True


def _is_repeat(tokens: List[Token], first: int, last: int) -> bool:
    run = [t.key for t in tokens[first:last]]
    return bool(run) and (run == [t.key for t in tokens[max(0, first - len(run)):first]] or run == [t.key for t in tokens[last:last + len(run)]])


def _fine_kind(token: Token) -> Optional[str]:
    """_kind(), with doubt apart from conditions."""
    kind = _kind(token)
    return "uncertainty" if kind == "condition" and token.key in UNCERTAINTY else kind


_LOSS = {"negation": "loses not", "condition": "loses condition", "uncertainty": "loses doubt"}


def withheld_reason(source: str, tokens: List[Token], first: int, last: int, proposed: str, claimed: str = "") -> Optional[str]:
    """Why a change that the speaker did not make themselves is not offered for one click, or None when it may be.

    Offered: filler sounds and phrases, a word said twice, the other written form of a title, and a replacement
    that sounds like what was said, touches no name and neither loses nor brings a figure, a date, a "not", a
    promise, a condition or a doubt. Everything else keeps the speaker's words: a deletion the model inferred, an
    added word, another name, another fact. That the lost words would be named does not change it."""
    said, wanted = tokens[first:last + 1], tokenize(proposed)
    codes = difflib.SequenceMatcher(None, [t.key for t in said], [t.key for t in wanted], autojunk=False).get_opcodes()
    for tag, i1, i2, j1, j2 in codes:
        if tag == "equal":
            continue
        gone, new = said[i1:i2], wanted[j1:j2]
        if tag == "insert":
            return "adds words"
        kinds = [kind for kind in map(_fine_kind, gone) if kind]
        if tag == "delete":
            if _is_filler_run(tokens, first + i1, first + i2) or (not kinds and _is_repeat(tokens, first + i1, first + i2)):
                continue
            if _spelling_clause(gone, tokens[first + i1 - 1] if first + i1 else None):
                continue
            return next((_LOSS[kind] for kind in ("negation", "condition", "uncertainty") if kind in kinds), "loses words")
        if [_TITLE_FORMS.get(t.key, t.key) for t in gone] == [_TITLE_FORMS.get(t.key, t.key) for t in new]:
            continue  # "doctor" and "Dr"
        if _JOINED.get(tuple(t.key for t in gone)) == "".join(t.key for t in new):
            continue
        if kinds or any(_fine_kind(t) for t in new):
            if _corrected_later(source, tokens, last, gone, new):
                continue  # "70 interviews today. Actually, sorry, we completed 75 interviews": 70 to 75 is the speaker's
            return next((_LOSS[kind] for kind in ("negation", "condition", "uncertainty") if kind in kinds), "changes detail")
        named = [first + i for i in range(i1, i2) if is_name(source, tokens, first + i)]
        if named or claimed == "name":
            changed = [t for t in gone if t.key not in TITLES and _TITLE_FORMS.get(t.key, t.key) not in {u.key for u in new}]
            spelled = len(changed) == 1 and any(_spelled_out(tokens, changed[0].key, t.key) for t in new)
            if not spelled:
                return "another name"
            continue
        if not sounds_alike(" ".join(t.key for t in gone), " ".join(t.key for t in new)) or reverses([t.key for t in gone], [t.key for t in new]):
            return "another word"
    return None


# Words that sound alike and mean the opposite. A recognition correction may fix a misheard word; it may not turn
# "agree" into "disagree" or "minimum" into "maximum" because the letters are close.
# "un" and "non" negate almost any word they stand in front of. The other prefixes do so for some words only: "form" and
# "inform", "port" and "import", "posit" and "deposit", "sent" and "dissent" are different words, not opposites, and a
# misheard "deposit" has to stay correctable. So those prefixes count with the listed words only.
_NEGATING = ("un", "non", "dis", "in", "il", "im", "ir", "mis", "de", "anti")
_NOT_NEGATED = frozenset("unless until unto under uncle union unit unite united units uniform unique universe universal university nonsense "
                         # the longer word is another word, not the opposite of the shorter one
                         "deposit inform informed informs inside import imports imported depress depressed dissent intense invest invested "
                         "increase increased increases decrease decreased intent depart departed delight delighted debar decent delay delayed "
                         "dismission independent design designed discover discovered demand demanded deliver delivered delivers defence defense "
                         "detail details degree deform define defined describe incite income indeed infant inhabit inhabited input instead "
                         "intend intended invaluable inflammable infamous impress impressed imprint impart important deport defer demean "
                         "denote depend deserve detest devote discount discounts display displayed dispose dispute distress district disease "
                         "mistake mission misty antique".split())
_NEGATED_BY = {prefix: frozenset(words.split()) for prefix, words in {
    "dis": "agree agreed agrees agreement allow allowed approve approved approval appear appeared connect connected continue continued "
           "honest like liked likes obey qualify qualified satisfied satisfaction trust trusted able abled advantage comfort respect "
           "believe similar loyal organised organized engage engaged proportionate courage courteous interested regard",
    "in": "correct correctly complete accurate valid formal direct sufficient eligible capable active adequate appropriate dependent "
          "expensive visible secure sane consistent convenient effective efficient experienced flexible frequent significant sincere "
          "tolerant voluntary accessible compatible competent conclusive definite human ability decisive curable audible operable "
          "applicable attentive soluble solvent admissible advisable attentive",
    "il": "legal legally legible literate logical legitimate licit",
    "im": "possible proper properly perfect mature patient polite mobile moral practical probable balance balanced partial personal "
          "precise pure measurable material movable",
    "ir": "regular relevant responsible rational reversible replaceable resistible recoverable revocable",
    "mis": "understood understand informed used placed managed trust represented spelled calculated matched aligned",
    "de": "activate activated regulated valued motivated escalate escalated classified stabilise stabilize certified selected "
          "prioritise prioritize prioritised prioritized listed registered authorised authorized commissioned",
    "a": "typical symmetric symmetrical political moral symptomatic",
    "ab": "normal normally",
    "anti": "",
}.items()}
_REVERSED = frozenset(frozenset(pair.split()) for pair in (
    "increase decrease", "increased decreased", "increases decreases", "include exclude", "included excluded", "including excluding",
    "minimum maximum", "min max", "hire fire", "hired fired", "import export", "inbound outbound", "upload download", "internal external",
    "minor major", "accept reject", "accepted rejected", "before after", "buy sell", "credit debit", "raise lower", "allow deny",
    "allowed denied", "add remove", "added removed", "start stop", "enable disable", "enabled disabled", "inside outside", "on off",
    "can cannot", "can cant", "always never", "above below", "over under", "higher lower", "more less", "most least", "up down",
    "profit loss", "win lose", "won lost", "pass fail", "passed failed", "open closed", "open close", "push pull",
    "sign resign", "signed resigned", "signs resigns"))


def reverses(said: List[str], proposed: List[str]) -> bool:
    """Whether a replacement of one word by another turns the meaning round: a negating prefix on one side only, or a
    listed pair. Letters cannot tell "legal" from "illegal"; this short list can."""
    if len(said) != 1 or len(proposed) != 1 or said[0] == proposed[0]:
        return False
    a, b = said[0], proposed[0]
    if frozenset((a, b)) in _REVERSED:
        return True
    for shorter, longer in ((a, b), (b, a)):
        if any(longer == prefix + shorter and len(shorter) >= 3 for prefix in _NEGATING) and longer not in _NOT_NEGATED:
            return True   # by the letters alone: withheld and said so, which costs the user one edit by hand
        if any(longer == prefix + shorter and shorter in words for prefix, words in _NEGATED_BY.items()):
            return True
        if longer.startswith("hyper") and shorter == "hypo" + longer[5:]:
            return True   # "hypertension" and "hypotension"
    return False


MAX_CORRECTION_DISTANCE = 14


def _corrected_later(source: str, tokens: List[Token], last: int, gone: List[Token], new: List[Token]) -> bool:
    """A figure or a date that the speaker corrects further on, where the suggestion only names the old one: "70" to
    "75" in "we completed 70 interviews today. Actually, sorry, we completed 75 interviews". Only for figures and dates,
    only when a marker that cannot be a refusal ("sorry", "I mean", "actually") stands between the two, and only when
    the new figure or date follows that marker closely. "thirty" to "ninety" because ninety was said somewhere is not
    a correction."""
    if not gone or not new or any(_kind(t) not in ("number", "date") for t in gone + new):
        return False
    wanted = [t.key for t in new]
    breaks = 0
    marker = None
    for i in range(last + 1, min(len(tokens), last + 1 + MAX_CORRECTION_DISTANCE)):
        breaks += bool(_BREAK.search(source[tokens[i - 1].end:tokens[i].start]))
        if breaks > 1:
            return False
        # Not after "make that", "scratch that" or "I meant": between sentences those are ordinary words too often
        # ("We invited thirty people. Please make that ninety percent clear.").
        if _is_marker(tokens, i) and tokens[i].key not in NEGATIONS and not _only_between_versions(tokens, i):
            marker = i
        elif marker is not None and i - marker <= 6 and [t.key for t in tokens[i:i + len(wanted)]] == wanted:
            return True
    return False


_IMPACT_ORDER = ("negation", "condition", "uncertainty", "commitment", "number", "date")


def high_impact(tokens: List[Token], first: int, last: int, proposed: str, parts: Tuple[int, int], dropped: List[str],
                source: str = "") -> List[str]:
    """What the speaker's own correction changes besides the thing it corrects: a "not", a condition, a doubt or a
    promise that the first version had and the second has not (or the other way round), and every figure, date,
    condition or "not" among the words it drops without a replacement."""
    said, wanted = tokens[first:last + 1], tokenize(proposed)
    count = lambda words: Counter(kind for kind in map(_fine_kind, words) if kind in ("negation", "condition", "uncertainty", "commitment"))
    second = list(wanted)
    # "we can, sorry, we | cannot deliver": a suggestion made from the model's text can end before the word that carries
    # the change. Where the first version says how firmly something is meant and the suggestion does not, the words that
    # take its place stand right behind the suggestion, and they are what the speaker ended on.
    # Only the words directly behind it: a "not" further on ("we ship, but not today") makes up for nothing.
    if source and any(_stance(t) for t in said[:parts[0]]) and not any(map(_stance, wanted)):
        for i in range(last + 1, min(len(tokens), last + 4)):
            if _BREAK.search(source[tokens[i - 1].end:tokens[i].start]) or not _stance(tokens[i]):
                break
            second.append(tokens[i])
    before, after = count(said[:parts[0]]), count(second)
    # A "not" or a promise counts in both directions. A condition or a doubt counts when it is lost: one the speaker
    # adds in the second version makes it more careful, and is theirs in full.
    kinds = set(before - after) | {kind for kind in after - before if kind in ("negation", "commitment")}
    kinds |= {kind for word in dropped for kind in map(_fine_kind, tokenize(word)) if kind}
    return [kind for kind in _IMPACT_ORDER if kind in kinds]


def problem_with(source: str, original: str, proposed: str) -> Optional[str]:
    """Why a replacement may not be offered as a one-click change, or None."""
    if not proposed:
        return "no replacement"
    if len(original) > MAX_CORRECTION_CHARS or len(proposed) > MAX_CORRECTION_CHARS or "…" in proposed:
        return "too long"
    if len(proposed) > 2 * len(original) + 60:
        return "adds too much"
    if "\n" in proposed or REDACTED in original + proposed or "REDACTED" in proposed or redact_secrets(proposed)[1]:
        return "unsafe text"
    if [t.key for t in tokenize(original)] == [t.key for t in tokenize(proposed)]:
        return "no change"
    if not _scripts(proposed) <= _scripts(original):
        return "changes the script"
    said = {detail for detail in _details(tokenize(source))}
    if any(detail not in said for detail in _details(tokenize(proposed))):
        return "not said"
    return None


@dataclass
class Placed:
    corrections: List[Correction]
    others: List[dict]  # could not be applied: {"original", "reason", "why"}
    unknown: int  # suggestions about words that are not in the source
    left_out: int  # changes in the model's text that are neither applied nor offered


def place_corrections(source: str, listed: List[dict], edits: List[Edit]) -> Placed:
    tokens = tokenize(source)
    placed: List[Correction] = []
    others: List[dict] = []
    unknown = left_out = 0

    def overlaps(first: int, last: int) -> bool:
        return any(first <= c.last and c.first <= last for c in placed)

    def add(first: int, last: int, proposed: str, reason: str, claimed: str) -> Optional[str]:
        original = source[tokens[first].start:tokens[last].end]
        proposed = proposed.strip(_OUTER)
        parts = _retake(tokens[first:last + 1], tokenize(proposed))
        proposed = keep_unrelated(source, tokens, first, last, proposed, parts)
        why = problem_with(source, original, proposed)
        if why:
            return why
        if any((c.first, c.last, c.proposed.casefold()) == (first, last, proposed.casefold()) for c in placed):
            return "no change"  # the same suggestion twice
        if overlaps(first, last):
            return "overlaps"
        # The speaker's own correction, also where the suggestion holds unchanged words around it.
        own = parts or own_correction(source, tokens, first, last, proposed)
        if not own:
            # The speaker corrected themselves and the suggestion drops part of their last version: offer that version whole.
            whole = speakers_last_version(source, tokens, first, last, proposed)
            retake = (_retake(tokens[first:last + 1], tokenize(whole)) or own_correction(source, tokens, first, last, whole)) if whole else None
            if retake and not problem_with(source, original, whole):
                proposed, own = whole, retake
        if own and all(_is_marker(tokens[first:last + 1], i) or tokens[first + i].key in FILLER_SOUNDS for i in range(own[0])):
            own = None  # "No, no, we cannot": the first "no" is emphasis, not a version that was corrected
        if not own:
            withheld = withheld_reason(source, tokens, first, last, proposed, claimed)
            if withheld:
                return withheld
        category = categorise(original, proposed, claimed, own)
        dropped = [] if category == "filler" else also_removed(tokens, first, last, proposed, own)
        impact = high_impact(tokens, first, last, proposed, own, dropped, source) if own else []
        placed.append(Correction(first, last, original, proposed, reason, category, dropped, impact))
        return None

    for item in listed:
        excerpt = item["original"].strip()
        found = find_words(tokens, excerpt)
        if not found:
            unknown += 1
            continue
        if len(found) > 1:
            why = "appears more than once"
        else:
            first = found[0]
            why = add(first, first + len(tokenize(excerpt)) - 1, item["proposed"], item["reason"], item.get("category", ""))
        if why and why != "no change":
            others.append({"original": excerpt, "reason": item["reason"], "why": why})
    for edit in edits:
        if overlaps(edit.first, edit.last):
            continue  # the listed suggestion covers it
        if edit.kind == "moved" or add(edit.first, edit.last, edit.proposed, _EDIT_REASONS[edit.kind],
                                       "filler" if edit.kind else ""):
            left_out += 1
    return Placed(sorted(placed, key=lambda c: c.first), others, unknown, left_out)


_EDIT_REASONS = {
    "filler": "These may be filler words.",
    "repeated": "This is said twice.",
    "": "The AI worded this differently. Accept it only if it is what you meant.",
}


# ---------- Places the transcript itself leaves open ----------

@dataclass(frozen=True)
class ReviewPoint:
    kind: str           # "names", "days", "figures" or "conflict"
    words: Tuple[str, ...]  # as they were said, in the order they were said


def _figure_units(tokens: List[Token]) -> List[Tuple[int, int, str]]:
    """Runs of neighbouring figures: (index of the first word, index after the last, the figure as one key)."""
    units, i = [], 0
    while i < len(tokens):
        if _kind(tokens[i]) == "number":
            j = i
            while j < len(tokens) and _kind(tokens[j]) == "number":
                j += 1
            units.append((i, j, " ".join(t.key for t in tokens[i:j])))
            i = j
        else:
            i += 1
    return units


def review_points(source: str) -> List[ReviewPoint]:
    """Places that can be read in two ways, found by narrow word rules in the transcript itself:

    - two similar names where names stand ("Mr Shah" and "Mr Shaw", "Meera" and "Mira");
    - one thing said to be on two different weekdays ("the workshop is on Monday the workshop starts on Tuesday");
    - two figures that sound alike offered as alternatives ("forty or maybe fourteen");
    - a day on which something is closed, and the same day as the day to come ("closed on Sunday. Come on Sunday").

    It decides nothing and corrects nothing: each point only asks the speaker to look. Narrow on purpose; most
    unclear places are beyond word rules, and no point here does not mean the transcript is clear."""
    tokens = tokenize(source)
    points: List[ReviewPoint] = []

    names = {}
    for i, token in enumerate(tokens):
        if is_name(source, tokens, i):
            names.setdefault(token.key, token.text)
    keys = list(names)
    for a in range(len(keys)):
        for b in range(a + 1, len(keys)):
            if similar_names(keys[a], keys[b]):
                points.append(ReviewPoint("names", (names[keys[a]], names[keys[b]])))

    # "the workshop is on monday the workshop starts on tuesday": the same thing, named again, on another day.
    said_on = {}  # the thing -> (index of its day, the day)
    for i, token in enumerate(tokens):
        if token.key not in _WEEKDAYS:
            continue
        base = max(0, i - 6)
        verb = next((k for k in range(i - 1, base, -1) if tokens[k].key in _HAPPENS), None)
        if verb is None or any(_is_marker(tokens, k) for k in range(base, i)):
            continue
        while verb - 1 > base and tokens[verb - 1].key in _HAPPENS:  # "will be", "takes place" is not covered
            verb -= 1
        subject = tokens[verb - 1]
        if subject.key in _GLUE or _kind(subject) or not subject.text[:1].isalpha():
            continue
        earlier = said_on.get(subject.key)
        if earlier is None:
            said_on[subject.key] = (i, token)
        elif earlier[1].key != token.key and verb - 1 > earlier[0] and not any(_is_marker(tokens, k) for k in range(earlier[0], i)):
            # Named again after the first day, with another day and no word of correction between them.
            points.append(ReviewPoint("days", (earlier[1].text, token.text, subject.text)))

    # "closed on sunday" and "come on sunday": both cannot hold, and nothing says which was meant.
    closed, come = {}, {}
    for i, token in enumerate(tokens):
        if token.key not in _WEEKDAYS:
            continue
        near = range(max(0, i - 4), i)
        # Only inside the day's own sentence, and not where the statement is denied ("not closed", "do not come").
        inside = [k for k in near if not any(_BREAK.search(source[tokens[m].end:tokens[m + 1].start]) for m in range(k, i))]
        if any(tokens[k].key in NEGATIONS for k in inside):
            continue
        if any(tokens[k].key in _CLOSED for k in inside):
            closed.setdefault(token.key, token.text)
        if any(tokens[k].key in _COME for k in inside):
            come.setdefault(token.key, token.text)
    for day in closed:
        if day in come:
            points.append(ReviewPoint("conflict", (closed[day],)))

    units = _figure_units(tokens)
    for (first, end, one), (start, last, other) in zip(units, units[1:]):
        between = [t.key for t in tokens[end:start]]
        alike = _SOUND_ALIKE_FIGURES.get(one) == other or _SOUND_ALIKE_FIGURES.get(other) == one
        if alike and between[:1] == ["or"] and all(key in UNCERTAINTY or key in ("was", "is", "it") for key in between[1:]):
            points.append(ReviewPoint("figures", (source[tokens[first].start:tokens[end - 1].end], source[tokens[start].start:tokens[last - 1].end])))
    return points
