"""What the user's instructions mean for the context ledger: lasting preferences, withdrawals, length.

Pure text functions with no AI call and no state, used by conversation_studio.py. They recognise a
small set of clear English instructions ("make it shorter", "use a formal tone", "do not mention
X", "you can mention X now") so that those do not depend on the model remembering to record them.

Everything else returns nothing and is left to the model, on purpose: an instruction that cannot be
read safely here must not be guessed at. An edit to one part of the reply ("shorten the second
paragraph") is not a lasting preference and is not recorded either.
"""
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

# ---------- Text helpers (shared with the commitment checks) ----------

_STOPWORDS = frozenset("""
a about above after again all also am an and any are as at be because been before being below between both but by
can could did do does doing down during each few for from further had has have having he her here hers him his how
i if in into is it its just me more most my no nor not of off on once only or other our ours out over own same she
should so some such than that the their theirs them then there these they this those through to too under until up
us very was we were what when where which while who whom why will with would you your yours please kindly thank
thanks regards dear hello hi best sincerely add say tell make mention write include that we'll i'll
""".split())

_WORD = re.compile(r"[a-z0-9]+(?:['’][a-z]+)?")
NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*%?")
NEGATION = re.compile(
    r"\b(?:not|no|never|don['’]t|do not|won['’]t|can['’]t|cannot|avoid|refuse|without committing)\b", re.IGNORECASE
)
_MONTHS = {name[:3]: name for name in (
    "january february march april may june july august september october november december").split()}
_MONTH = r"(?:" + "|".join(f"{short}(?:{name[3:]})?" if name[3:] else short for short, name in _MONTHS.items()) + r"|sept)"
_WEEKDAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_SOME = r"(?:\d{1,3}|an?|one|two|three|four|five|six|seven|eight|nine|ten|a few|a couple of)"
_DAY = r"(?:[12]\d|3[01]|0?[1-9])"
# A day and its month are one date: "14 March" and "21 March" share a month, not a deadline.
_DATE = re.compile(rf"(?P<day>{_DAY})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<month>{_MONTH})|(?P<month2>{_MONTH})\s+(?P<day2>{_DAY})(?:st|nd|rd|th)?",
                   re.IGNORECASE)
_TIME = re.compile(
    rf"\b(?:{_DAY}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}|{_MONTH}\s+{_DAY}(?:st|nd|rd|th)?"
    rf"|(?:next|after)\s+{_WEEKDAY}"
    rf"|(?:with)?in\s+(?:the\s+next\s+)?{_SOME}\s+(?:(?:working|business)\s+)?(?:minutes?|hours?|days?|weeks?|months?)"
    r"|(?:(?<=\bin )|(?<=\bby )|(?<=\buntil )|(?<=\bbefore ))may"
    r"|monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|today|tonight|eod|eow|noon|midnight"
    r"|january|february|march|april|june|july|august|september|october|november|december"
    r"|(?:next|this) (?:week|month|quarter|year)"
    r"|end of (?:the )?(?:day|week|month|quarter|year)"
    r"|\d{1,2}(?:st|nd|rd|th)"
    r"|\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?"
    r"|\d{1,2}(?::\d{2})?\s?(?:am|pm))\b",
    re.IGNORECASE,
)


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def tokens(text: str) -> set:
    """Lowercased, lightly stemmed content words and numbers."""
    return {
        _stem(word) for word in _WORD.findall(text.lower())
        if word not in _STOPWORDS and (len(word) > 2 or word.isdigit())
    }


def norm(text: str) -> str:
    return " ".join(text.split()).casefold().rstrip(".")


def similar(a: str, b: str) -> bool:
    """True when two ledger items say nearly the same thing (used to spot a quiet rewording)."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= 0.6


def overlaps(a: str, b: str) -> bool:
    """True when most of the shorter text's content words appear in the other (the same point, said twice)."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / min(len(ta), len(tb)) >= 0.6


def sentences(text: str) -> List[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]


def times(text: str) -> set:
    return {_one_date(" ".join(match.lower().split())) for match in _TIME.findall(text)}


def _one_date(text: str) -> str:
    """"March 14th" and "14 March" as the same text."""
    match = _DATE.fullmatch(text)
    if not match:
        return re.sub(r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\b", lambda word: str(_UNITS[word[0]]), text)  # "5 days"
    month = match["month"] or match["month2"]
    return f"{int(match['day'] or match['day2'])} {_MONTHS[month[:3]]}"


def without_times(text: str) -> str:
    return _TIME.sub(" ", text)


def word_count(text: str) -> int:
    return len(text.split())


_UNITS = {word: n for n, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
_TENS = {word: (n + 2) * 10 for n, word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}


_SCALES = {"k": 1e3, "lakh": 1e5, "lakhs": 1e5, "crore": 1e7, "crores": 1e7, "million": 1e6}


def amounts(text: str) -> frozenset:
    """Figures as plain digits, so "1,75,000", "175,000", "1.75 lakh" and "175k" are one amount."""
    def scaled(match):
        return f" {float(match[1].replace(',', '')) * _SCALES[match[2].lower()]:.0f} "
    text = re.sub(r"(?<![\w.])(\d+(?:[.,]\d+)*)\s?(k|lakhs?|crores?|million)\b", scaled, text, flags=re.IGNORECASE)
    return frozenset(re.sub(r"(?<=\d),(?=\d)", "", figure) for figure in figures(text))


SPOKEN_NUMBERS = frozenset([*_UNITS, *_TENS, "hundred"])


def figures(text: str) -> set:
    """Figures in a text, including spoken ones up to 999 ("seventy-five" counts as 75), as strings."""
    found = set(NUMBER.findall(text))
    value, spoken = None, []
    for word in re.findall(r"[a-z]+|[^\sa-z-]", text.lower()) + [""]:
        if word in _UNITS:
            value = (value or 0) + _UNITS[word]
        elif word in _TENS:
            value = (value or 0) + _TENS[word]
        elif word == "hundred" and value:
            value *= 100
        elif word != "and" or value is None:
            if value is not None and spoken != ["one"]:  # "make this one shorter" holds no figure
                found.add(str(value))
            value, spoken = None, []
            continue
        spoken.append(word)
    return found


def _content(text: str) -> set:
    """Content words with every figure in digits, so "eighty" and "80" compare equal."""
    return {t for t in tokens(text) if t not in _UNITS and t not in _TENS} | figures(text)


# ---------- Directives ----------

@dataclass(frozen=True)
class Directive:
    """One thing the user asked for, in a form the ledger can hold.

    kind:  "length", "tone", "format", "prohibition", "request", "commitment", or "lift" (a withdrawal)
    text:  the ledger wording; for a lift, the topic that is allowed again
    value: what makes two directives of a kind the same or opposite
    """
    kind: str
    text: str
    value: str = ""


# An instruction is cut where a new directive starts, so "make it shorter and do not mention X" gives two.
_STARTER = (
    r"(?:please|also|then|actually|keep|make|use|do not|don['’]t|never|avoid|add|remove|leave|include|mention|request"
    r"|ask|confirm|say|tell|give|provide|shorten|expand|be|sound|we|i|you|it|they|there|no longer)\b"
)
_GERUNDS = {
    "mentioning": "mention", "referring": "refer", "discussing": "discuss", "saying": "say", "including": "include",
    "committing": "commit", "promising": "promise", "offering": "offer", "confirming": "confirm",
    "agreeing": "agree", "guaranteeing": "guarantee", "apologising": "apologise", "apologizing": "apologize",
    "blaming": "blame", "sounding": "sound", "using": "use", "revealing": "reveal", "sharing": "share",
    "admitting": "admit", "implying": "imply", "suggesting": "suggest", "naming": "name",
}
_GERUND = "|".join(_GERUNDS)
_SPLIT = re.compile(
    rf"\s*[;,]\s*(?:(?:and|but|then|also)\s+)?(?={_STARTER})|\s+(?:and|but|then)\s+(?={_STARTER})"
    rf"|,?\s+(?=without\s+(?:{_GERUND})\b)",
    re.IGNORECASE,
)
_LEAD_IN = re.compile(
    r"^(?:(?:(?:actually|ok|okay|now|please|also|then|but|and|so|just|sorry|finally|instead|hmm|no(?=,))[,\s]+)"
    r"|(?:can|could|would|will) you (?=\w))+",
    re.IGNORECASE,
)


def segments(text: str) -> List[str]:
    parts = []
    for sentence in sentences(text):
        for part in _SPLIT.split(sentence):
            part = _LEAD_IN.sub("", (part or "").strip()).strip(" \t.!,;:")
            if part:
                parts.append(part)
    return parts


# An edit to one place, or to this version only, is not a lasting preference.
_PARTIAL = re.compile(
    r"\b(?:first|second|third|fourth|last|final|next|opening|closing|introductory|middle|previous)\s+"
    r"(?:sentence|paragraph|line|part|section|bit|point|word|phrase)s?\b"
    r"|\b(?:sentence|paragraph|line|part|section|point|bit)\s+(?:about|on|where|that|with)\b"
    r"|\b(?:the|this|that|your|my)\s+(?:opening|intro|introduction|ending|subject|paragraph|sentence|phrase)\b"
    r"|\bjust (?:this once|for now)\b|\bonly this (?:time|once)\b|\b(?:for|in) this (?:version|draft) only\b",
    re.IGNORECASE,
)

_IT = (r"(?:it|this|that|(?:the|my|your|this|our)\s+(?:whole\s+|entire\s+|overall\s+)?"
       r"(?:reply|response|message|e-?mail|draft|text|answer|note))")
_DEGREE = r"(?:(?:a\s+(?:bit|little)|much|even|slightly|way|far|really|very|fairly|quite|nice\s+and|as|reasonably|still)\s+)*"
_SHORT = r"(?:short(?:er)?|brief(?:er)?|concise|succinct|compact|tight(?:er)?|to the point)"
_LONG = r"(?:long(?:er)?|detailed|thorough|comprehensive|elaborate|in[- ]depth|full(?:er)?)"
_REPLY_NOUN = r"(?:reply|response|message|e-?mail|version|answer|draft|note)"
_FILLER = r"(?:\s+(?:please|overall|throughout|now|instead|again|in tone|than before|this time|way|to them))*"

# Axis and pole for tones that exclude each other; a tone without an axis never replaces another one.
_TONES = {
    "formal": ("formality", 1), "professional": ("formality", 1), "businesslike": ("formality", 1),
    "informal": ("formality", -1), "casual": ("formality", -1), "conversational": ("formality", -1),
    "relaxed": ("formality", -1), "chatty": ("formality", -1),
    "direct": ("directness", 1), "firm": ("directness", 1), "assertive": ("directness", 1), "blunt": ("directness", 1),
    "diplomatic": ("directness", -1), "soft": ("directness", -1), "gentle": ("directness", -1),
    "tactful": ("directness", -1),
    "warm": ("warmth", 1), "friendly": ("warmth", 1), "kind": ("warmth", 1), "empathetic": ("warmth", 1),
    "neutral": ("warmth", -1), "matter-of-fact": ("warmth", -1),
    "polite": None, "respectful": None, "courteous": None, "confident": None, "positive": None, "calm": None,
    "natural": None, "human": None, "simple": None, "plain": None, "apologetic": None,
}
_TONE_FORMS = {
    "firmer": "firm", "softer": "soft", "gentler": "gentle", "warmer": "warm", "friendlier": "friendly",
    "kinder": "kind", "politer": "polite", "calmer": "calm", "simpler": "simple", "plainer": "plain",
    "blunter": "blunt", "matter of fact": "matter-of-fact",
}
# Only ever asked for as "less X" or "not X".
_UNWANTED = ("defensive", "aggressive", "pushy", "harsh", "rude", "robotic", "stiff", "desperate", "negative",
             "cold", "abrupt", "salesy", "emotional")
_TONE_WORD = "|".join(sorted([*_TONES, *_TONE_FORMS], key=len, reverse=True))
_UNWANTED_WORD = "|".join(_UNWANTED)

# "make it ...", "be ...", "use a ... tone": what follows is a list of descriptions.
_DESCRIBE = re.compile(
    rf"^(?:(?:make|keep|get)\s+{_IT}(?:\s+(?:sound|read|feel|be|look))?"
    rf"|(?:be|stay|sound)"
    rf"|(?:the\s+)?{_REPLY_NOUN}\s+(?:should|must|needs to|has to)\s+(?:be|stay|remain|sound)"
    rf"|(?:use|adopt|maintain|keep|keep to|write(?:\s+it)?(?:\s+in)?|switch to|change to|go for|take|give me|send|in)"
    rf"(?:\s+(?:a|an|the|your))?(?:\s+tone\s+to)?)\s+",
    re.IGNORECASE,
)
_SHORT_PART = re.compile(rf"^(?:an?\s+(?!bit\b|little\b))?{_DEGREE}(?:more\s+)?{_SHORT}\b", re.IGNORECASE)
_LONG_PART = re.compile(rf"^(?:an?\s+(?!bit\b|little\b))?{_DEGREE}(?:more\s+)?{_LONG}\b", re.IGNORECASE)
# "use a short greeting" or "write a longer list" describes something other than the reply.
_WHOLE_REPLY = re.compile(rf"^(?:(?:make|keep|get)\s+{_IT}|be\b|stay\b|(?:the\s+)?{_REPLY_NOUN}\s)", re.IGNORECASE)
_LENGTH_PART_ALONE = re.compile(
    rf"^(?:an?\s+)?{_DEGREE}(?:more\s+)?(?:{_SHORT}|{_LONG})(?:\s+{_REPLY_NOUN})?{_FILLER}$", re.IGNORECASE)
_TONE_PART = re.compile(
    rf"^{_DEGREE}(?P<less>less\s+|not\s+(?:so\s+|too\s+)?)?(?:more\s+)?(?P<word>{_TONE_WORD}|{_UNWANTED_WORD})"
    rf"(?:\s+(?:tone|style|language|voice|wording|register|{_REPLY_NOUN}))?{_FILLER}"
    r"(?:\s+(?:but|yet|while|without|so)\b.*)?$",
    re.IGNORECASE,
)

KEEP_SHORT = "Keep the reply short"
KEEP_DETAILED = "Give a detailed reply"

_SHORTEN = re.compile(
    rf"^(?:shorten|condense|trim|tighten)(?:\s+{_IT})?(?:\s+(?:down|up|a bit|a little|further|more|please|slightly))*$"
    rf"|^cut\s+{_IT}\s+(?:down|back)\b"
    rf"|^{_IT}(?:\s+(?:is|feels|reads|seems)|['’]s)\s+{_DEGREE}too\s+(?:long|wordy|detailed|verbose|lengthy)\b"
    rf"|^(?:do not|don['’]t|never)\s+make\s+{_IT}\s+(?:too\s+|any\s+|so\s+)?(?:long|longer|detailed|wordy)\b",
    re.IGNORECASE,
)
_LENGTHEN = re.compile(
    rf"^(?:expand|elaborate|lengthen)(?:\s+(?:on|upon)\s+{_IT}|\s+{_IT})?(?:\s+(?:a bit|a little|further|more|please))*$"
    r"|^(?:provide|give|write|include|add|use|send)\b(?:\s+(?:me|them|him|her|a|an|some|the|much|more))*\s+"
    r"(?:detailed|longer|fuller|full|thorough|comprehensive|in[- ]depth)\s+"
    rf"(?:explanation|account|picture|story|context|{_REPLY_NOUN})\b"
    r"|^(?:provide|give|include|add|go into)\b(?:\s+(?:me|them|him|her|some|much|a lot|a bit|a little))*\s+more\s+"
    rf"(?:detail|details|context|explanation|background|information|depth){_FILLER}$"
    r"|^(?:explain|describe)\b.*\bin\s+(?:more\s+|full\s+|greater\s+)?(?:detail|depth|full)\b"
    rf"|^{_IT}(?:\s+(?:is|feels|reads|seems)|['’]s)\s+{_DEGREE}too\s+(?:short|brief|terse)\b",
    re.IGNORECASE,
)
_ANY_LENGTH = re.compile(
    rf"^{_IT}\s+(?:does not|doesn['’]t|no longer|need not|needn['’]t)\s+(?:have to\s+|needs?\s+to\s+)?(?:be\s+)?{_DEGREE}{_SHORT}\b"
    rf"|^(?:no need to|you (?:do not|don['’]t) (?:have|need) to|stop trying to)\s+(?:keep|make)\s+{_IT}\s+{_DEGREE}{_SHORT}\b"
    r"|^(?:the\s+)?length\s+(?:does not|doesn['’]t)\s+matter\b"
    r"|^(?:do not|don['’]t)\s+worry\s+about\s+(?:the\s+)?length\b",
    re.IGNORECASE,
)
_COUNT = r"(?P<n>\d{1,4}|" + "|".join(_UNITS) + "|" + "|".join(_TENS) + ")"
_LENGTH_LIMIT = re.compile(
    rf"^(?:(?:make|keep|cut|limit|shorten|trim|get|write)\b(?:\s+{_IT})?(?:\s+(?:down|short|shorter))*[,\s]+)?"
    r"(?:to\s+|in\s+)?(?:under|below|at most|no more than|no longer than|not more than|max(?:imum)?(?:\s+of)?|up to|within"
    rf"|less than|fewer than)\s+{_COUNT}[\s-]+(?P<unit>word|sentence)s?\b",
    re.IGNORECASE,
)
# "cut it to two sentences". Without "cut it", "in one sentence, say..." describes an addition.
_LENGTH_EXACT = re.compile(
    rf"^(?:make|keep|cut|limit|shorten|trim|get|write)\s+{_IT}\s+(?:(?:down\s+)?(?:in|to)\s+)?(?:about\s+|just\s+|only\s+)?"
    rf"{_COUNT}[\s-]+(?P<unit>word|sentence)s?\b", re.IGNORECASE)

_FORMAT_ITEMS = (
    ("greeting", r"greetings?|salutations?", "Include a greeting", "Do not include a greeting"),
    ("sign-off", r"sign[- ]?offs?|signatures?|valedictions?", "Include a sign-off", "Do not include a sign-off"),
    ("em dashes", r"em[- ]?dash(?:es)?", "Use em dashes", "Do not use em dashes"),
    ("bullet points", r"bullet(?:ed)?(?:\s+(?:points?|lists?))?|bullets", "Use bullet points", "Do not use bullet points"),
    ("emojis", r"emojis?|emoticons?", "Use emojis", "Do not use emojis"),
    ("exclamation marks", r"exclamation\s+(?:marks?|points?)", "Use exclamation marks", "Do not use exclamation marks"),
)
_ANY_ITEM = "|".join(pattern for _, pattern, _, _ in _FORMAT_ITEMS)
_ARTICLES = r"(?:(?:any|the|a|an|my|your|all|back|proper|suitable|appropriate|polite|short|formal|friendly|simple)\s+)*"
_ITEM_LIST = rf"{_ARTICLES}(?:{_ANY_ITEM})(?:\s*(?:,|and|or|nor)\s*(?:and\s+|or\s+)?{_ARTICLES}(?:{_ANY_ITEM}))*{_FILLER}$"
_NO_FORMAT = re.compile(
    r"^(?:(?:do not|don['’]t|never)\s+(?:use|include|add|have|put|write|start with|open with|end with|close with)"
    r"|avoid(?:\s+(?:using|including|adding))?|no|without(?:\s+(?:using|including|adding))?|remove|drop|skip|omit"
    rf"|leave (?:out|off)|lose|delete|cut|get rid of)\s+{_ITEM_LIST}",
    re.IGNORECASE,
)
_WITH_FORMAT = re.compile(
    r"^(?:(?:add|include|use|start with|open with|begin with|end with|close with|finish with|put|bring back|keep|restore"
    rf"|there should be)\s+{_ITEM_LIST}"
    rf"|(?:format|write|put|turn|make|give)\b.{{0,40}}\b(?:as|in|into|with|using)\s+{_ITEM_LIST})",
    re.IGNORECASE,
)

_MENTION = ("mention", "refer", "discuss", "bring up", "include", "reference", "say", "name", "share", "state", "use",
            "talk", "cite", "reveal", "disclose", "imply", "suggest", "admit")
_COMMIT = ("commit", "promise", "confirm", "guarantee", "agree", "accept")
_OTHER_VERBS = ("offer", "apologise", "apologize", "blame", "sound", "ask", "volunteer")
_VERB = "|".join(sorted((*_MENTION, *_COMMIT, *_OTHER_VERBS), key=len, reverse=True))
_PROHIBITION = re.compile(rf"^(?:do not|don['’]t|never)\s+(?:ever\s+|even\s+)?(?P<verb>{_VERB})\b(?P<rest>.*)$",
                          re.IGNORECASE | re.DOTALL)
_PROHIBITION_GERUND = re.compile(rf"^(?:avoid|without)\s+(?P<verb>{_GERUND})\b(?P<rest>.*)$", re.IGNORECASE | re.DOTALL)
_OMIT = re.compile(
    r"^(?:(?:avoid|remove|drop|delete|cut|omit|leave out)\s+(?:(?:any|all|the|every)\s+)*(?:mentions?|references?)\s+(?:of|to)"
    r"|leave out|omit)\s+(?P<rest>.+)$|^leave\s+(?P<middle>.+?)\s+out(?:\s+of\s+(?:it|(?:the|this|my|your)\s+\w+))?$"
    r"|^skip\s+(?P<skipped>.+?)\s+in\s+(?:the|this|my|your)\s+(?:reply|response|message|e-?mail|draft|answer|text)$",
    re.IGNORECASE | re.DOTALL,
)
# "do not mention it": what "it" is, only the conversation can tell. Left to the model.
_PRONOUN_ONLY = re.compile(
    r"^\s*(?:to |about |on |with )?(?:it|this|that|these|those|them|so)\b"
    r"(?:\s+(?:like|again|way|here|there|else|yet|now)\b.*)?$", re.IGNORECASE)

_REQUEST_START = re.compile(r"^(?:request|propose|ask (?:(?:them|him|her) )?for)\s+\S", re.IGNORECASE)
# "confirm we will finish by Monday". "Reassure them" is not on the list: it says how the reply should feel,
# not what the user promises.
_COMMITS = re.compile(
    r"^(?:confirm|promise|guarantee|commit|say|state|add|mention|assure them|tell (?:them|him|her)"
    r"|let (?:them|him|her) know)\s+(?:to (?:them|him|her)\s+)?(?:that\s+)?"
    r"(?:we|i)(?:\s+(?:will|shall|can)|['’]ll)\s+\w"
    # The same without "we will": "commit to sharing an update". Not "commit to Friday", which may only lift a limit.
    r"|^commit\s+to\s+\w+ing\b|^(?:promise|pledge|undertake)\s+to\s+(?!them\b|him\b|her\b)\w+", re.IGNORECASE)
# The same in the third person, with a date: "confirm the report will be delivered on Monday", "tell them they will
# receive it on Monday". Not what someone else will do ("confirm that the client will pay on Friday").
_COMMITS_INDIRECTLY = re.compile(
    r"^(?:confirm|promise|guarantee|say|state|add|mention|tell (?:them|him|her)|let (?:them|him|her) know)\s+(?:that\s+)?"
    r"(?:(?:they|he|she)(?:\s+will|['’]ll)\s+(?:receive|have|get|hear from)\b"
    r"|(?!(?:they|he|she|you|the (?:client|customer|sender|supplier|vendor|manager))\b)[^,;]{2,120}?\s(?:will|shall)\s+(?:be|reach|arrive)\b)",
    re.IGNORECASE)
# The user's bare statement counts only with a date: "we will finish by Monday", but not "I will check that myself".
_STATES_PROMISE = re.compile(r"^we(?:\s+(?:will|shall|can)|['’]ll)\s+\w", re.IGNORECASE)
_UNCERTAIN = re.compile(r"\b(?:whether|if|might|may|maybe|perhaps|hope|try|see)\b", re.IGNORECASE)
_DECLINES = re.compile(r"\b(?:not|never|cannot|can['’]t|won['’]t|unable|don['’]t)\b", re.IGNORECASE)

_PERMISSION = re.compile(
    r"^(?:(?:you|we|i|it|the reply)\s+(?:can|may|could)"
    r"|(?:it\s+is|it['’]s|that['’]s)\s+(?:now\s+)?(?:fine|ok|okay|alright|all right|safe)\s+to"
    r"|feel free to|go ahead and|(?:i\s+am|i['’]m)\s+(?:happy|fine|ok|okay)\s+to|do)\s+"
    rf"(?:(?:now|also|again|actually|still)\s+)*(?P<verb>{_VERB})\b(?P<rest>.*)$", re.IGNORECASE | re.DOTALL)
_AFFIRMATIVE = re.compile(rf"^(?P<verb>{_VERB})\b(?P<rest>.*)$", re.IGNORECASE | re.DOTALL)
_REVOKE = re.compile(
    r"^(?:remove|drop|lift|forget|ignore|cancel|undo|scrap)\s+(?:(?:the|my|that|your|earlier|previous|last)\s+)*"
    r"(?:restriction|constraint|limit|rule|instruction|preference|condition)s?\b\s*(?:on|about|for|against|regarding|to|not to)?"
    r"\s*(?P<rest>.*)$", re.IGNORECASE | re.DOTALL)


def _sentence_case(text: str) -> str:
    text = re.sub(r"\s+(?:instead|please|now)$", "", " ".join(text.split()).strip(" ,;:.!"), flags=re.IGNORECASE)
    return text[:1].upper() + text[1:]


def _family(verb: str) -> str:
    verb = verb.lower()
    return "mention" if verb in _MENTION else "commit" if verb in _COMMIT else verb.replace("ize", "ise")


def _descriptions(segment: str) -> List[Directive]:
    """"make it shorter and more formal", "use a diplomatic tone", "warmer please"."""
    lead = _DESCRIBE.match(segment)
    rest = segment[lead.end():] if lead else segment
    found: List[Directive] = []
    for part in re.split(r"\s*,\s*(?:and\s+|but\s+)?|\s+(?:and|but|yet)\s+", rest):
        tone = _TONE_PART.match(part)
        about_length = _WHOLE_REPLY.match(segment) or _LENGTH_PART_ALONE.match(part)
        if about_length and _SHORT_PART.match(part):
            found.append(Directive("length", KEEP_SHORT, "short"))
        elif about_length and _LONG_PART.match(part):
            found.append(Directive("length", KEEP_DETAILED, "long"))
        elif tone:
            word = _TONE_FORMS.get(tone["word"].lower(), tone["word"].lower())
            if word in _UNWANTED:
                if not tone["less"]:
                    break  # "make it more aggressive" is unusual enough to leave to the model.
                found.append(Directive("tone", f"Do not sound {word}", f"-{word}"))
            elif tone["less"]:
                found.append(Directive("tone", f"Use a less {word} tone", f"-{word}"))
            else:
                article = "an" if word[0] in "aeiou" else "a"
                found.append(Directive("tone", f"Use {article} {word} tone", f"+{word}"))
        else:
            break
    return found


def _format_items(segment: str, wanted: bool) -> List[Directive]:
    found = []
    for name, pattern, with_text, without_text in _FORMAT_ITEMS:
        if re.search(rf"\b(?:{pattern})\b", segment, re.IGNORECASE):
            found.append(Directive("format", with_text if wanted else without_text, ("+" if wanted else "-") + name))
    return found


def _prohibition(verb: str, rest: str) -> List[Directive]:
    rest = rest.strip()
    if _PRONOUN_ONLY.match(rest) or len(rest) > 300:
        return []
    if verb == "sound":
        word = rest.lower().removeprefix("too ").strip()
        return [Directive("tone", _sentence_case(f"Do not sound {rest}"), f"-{word}")] if word else []
    if not rest and _family(verb) in ("mention", "commit"):
        return []
    return [Directive("prohibition", _sentence_case(f"Do not {verb} {rest}"), _family(verb) + "|" + rest)]


def _parse_segment(segment: str) -> List[Directive]:
    if _PARTIAL.search(segment):
        return []
    if _ANY_LENGTH.match(segment):
        return [Directive("lift", "", "length")]
    limit = _LENGTH_LIMIT.match(segment) or _LENGTH_EXACT.match(segment)
    if limit:
        n = limit["n"].lower()
        n = int(n) if n.isdigit() else _UNITS.get(n, _TENS.get(n, 0))
        unit = limit["unit"].lower()
        if n:
            return [Directive("length", f"Keep the reply to at most {n} {unit}{'s' if n != 1 else ''}", f"limit:{n}:{unit}")]
        return []
    if _LENGTHEN.match(segment):
        return [Directive("length", KEEP_DETAILED, "long")]
    if _SHORTEN.match(segment):
        return [Directive("length", KEEP_SHORT, "short")]
    if _NO_FORMAT.match(segment):
        return _format_items(segment, wanted=False)
    if _WITH_FORMAT.match(segment):
        return _format_items(segment, wanted=True)

    too = re.match(rf"^{_IT}(?:\s+(?:is|feels|reads|sounds|seems)|['’]s)\s+{_DEGREE}too\s+(.+)$", segment, re.IGNORECASE)
    described = _descriptions(f"less {too[1]}" if too else segment)
    if described:
        return described

    match = _PROHIBITION.match(segment)
    if match:
        return _prohibition(match["verb"].lower(), match["rest"])
    match = _PROHIBITION_GERUND.match(segment)
    if match:
        return _prohibition(_GERUNDS[match["verb"].lower()], match["rest"])
    match = _OMIT.match(segment)
    if match:
        return _prohibition("mention", match["rest"] or match["middle"] or match["skipped"])

    match = _REVOKE.match(segment)
    if match:
        return [Directive("lift", match["rest"].strip(), "any")] if tokens(match["rest"]) else []
    if _REQUEST_START.match(segment):
        return [Directive("request", _sentence_case(segment))]

    found: List[Directive] = []
    match = _PERMISSION.match(segment)
    said = f"{match['verb']} {match['rest'].strip()}" if match else segment
    indirectly = bool(_COMMITS_INDIRECTLY.match(said) and times(said))
    if (_COMMITS.match(said) or indirectly or _STATES_PROMISE.match(segment) and times(segment)) \
            and not _UNCERTAIN.search(said) and not _DECLINES.search(said):
        found.append(Directive("commitment", _sentence_case(said if _COMMITS.match(said) or indirectly else segment)))
    match = match or _AFFIRMATIVE.match(segment)
    if match and not _DECLINES.search(match["rest"]) and not _UNCERTAIN.search(match["rest"]):
        found.append(Directive("lift", match["rest"].strip(), _family(match["verb"])))
    return found


def parse(text: str) -> Tuple[List[Directive], bool]:
    """(directives found, whether every part of the text was understood)."""
    found: List[Directive] = []
    complete = True
    for segment in segments(text):
        directives = _parse_segment(segment)
        complete = complete and bool(directives)
        found.extend(d for d in directives if d not in found)
    return found, complete


def directives(text: str) -> List[Directive]:
    return parse(text)[0]


def _held(item: str) -> List[Directive]:
    """What a ledger constraint asks for. A constraint never lifts anything."""
    return [d for d in directives(item) if d.kind != "lift"]


# A style entry whose adjective is not one of _TONES ("use a reassuring tone"). For display only: such words are
# left out of _TONES on purpose, because "reassure them" must not be acted on as a clear instruction.
_NAMES_A_TONE = re.compile(
    r"^(?:use|keep|adopt|maintain|write in|strike)\s+(?:an?|the)?\s*(?:[\w-]+(?:,|\s+and|\s+but)?\s+){1,5}"
    r"(?:tone|style|voice|register|wording|language)\b[^,;]*$", re.IGNORECASE)


def constraint_kind(item: str) -> str:
    """Display group for a constraint: "content", "commitment", "tone", "length" or "format"."""
    kinds = [d.kind for d in _held(item)]
    if any(kind in ("prohibition", "request") for kind in kinds):
        return "content"
    if "commitment" in kinds:
        return "commitment"
    if re.match(r"^(?:(?:confirm|promise|guarantee)\b.*\bby|commit to)\b", item.strip(), re.IGNORECASE) and times(item):
        return "commitment"
    if not kinds and _NAMES_A_TONE.match(item.strip()):
        return "tone"
    return kinds[0] if kinds else "content"


# ---------- Comparing directives ----------

# "do not commit to anything", "do not promise any date": every commitment, not one topic.
_ANY_COMMITMENT = frozenset(tokens("anything any deadline date timeline time specific firm yet"))


def _topic(directive: Directive) -> set:
    rest = directive.text if directive.kind == "lift" else directive.value.partition("|")[2]
    return tokens(rest)


def _same_topic(a: set, b: set) -> bool:
    return bool(a & b) and len(a & b) / min(len(a), len(b)) >= 0.6


_ASKING = {"request", "ask", "propose", "confirm", "promise", "guarantee", "state"}


def _same_request(a: str, b: str) -> bool:
    """Two requests for the same thing, whatever the date ("an extension until Monday" / "until Friday").
    One that names only a date ("ask for Friday") is taken as the same request."""
    ta = tokens(_TIME.sub(" ", a)) - _ASKING
    tb = tokens(_TIME.sub(" ", b)) - _ASKING
    return not ta or not tb or _same_topic(ta, tb)


def _within(part: set, whole: set) -> bool:
    """Every telling word of `part` is in `whole` ("incidence" is within "the incidence rate")."""
    return (part - _GENERIC or part) <= whole


def same(a: Directive, b: Directive) -> bool:
    """True when `b` already says what `a` asks for."""
    if a.kind != b.kind:
        return False
    if a.kind in ("length", "tone", "format"):
        return a.value == b.value
    if a.kind == "prohibition":
        family_a, family_b = a.value.partition("|")[0], b.value.partition("|")[0]
        topic_a, topic_b = _topic(a), _topic(b)
        return family_a == family_b and (bool(topic_a) == bool(topic_b)) and _within(topic_a, topic_b)
    if a.kind == "request":
        return _same_request(a.text, b.text) and times(a.text) == times(b.text)
    return overlaps(a.text, b.text) and times(a.text) == times(b.text)


def conflicts(held: Directive, new: Directive) -> bool:
    """True when the user's new directive replaces or withdraws one the ledger holds."""
    if new.kind == "lift":
        if new.value == "length":
            return held.kind == "length" and held.value != "long"
        if held.kind != "prohibition":
            return new.value == "any" and overlaps(held.text, new.text)
        family = held.value.partition("|")[0]
        if new.value not in ("any", family):
            return False
        topic, held_topic = _topic(new), _topic(held)
        if family == "commit" and new.value == "commit":
            # "confirm receipt of Friday's note" does not withdraw "do not commit to Friday".
            return bool(held_topic) and held_topic == topic
        if not held_topic:
            return not topic
        # All of it must be lifted: "mention the delay" leaves "do not mention the delay or the budget" alone.
        return _within(held_topic, topic)
    if new.kind == "length" and held.kind == "length":
        if held.value == new.value:
            return False
        if new.value == "long":
            return True
        if new.value.startswith("limit"):
            return held.value.startswith("limit")
        return held.value == "long"
    if new.kind == "tone" and held.kind == "tone":
        sign_h, word_h, sign_n, word_n = held.value[0], held.value[1:], new.value[0], new.value[1:]
        if word_h == word_n:
            return sign_h != sign_n
        place_h, place_n = _TONES.get(word_h), _TONES.get(word_n)
        if not place_h or not place_n or place_h[0] != place_n[0]:
            return False
        return place_h[1] * (1 if sign_h == "+" else -1) != place_n[1] * (1 if sign_n == "+" else -1)
    if new.kind == "format" and held.kind == "format":
        return held.value[1:] == new.value[1:] and held.value[0] != new.value[0]
    if new.kind == "prohibition" and held.kind == "commitment":
        if not new.value.startswith("commit|"):
            return False
        return times(new.text) <= times(held.text) if times(new.text) else not (_topic(new) - _ANY_COMMITMENT)
    if new.kind == "commitment" and held.kind == "commitment":
        return bool(times(new.text)) and bool(times(held.text)) and times(new.text) != times(held.text) \
            and _same_request(held.text, new.text)
    if new.kind == "commitment":
        when = times(new.text)
        if held.kind == "prohibition" and held.value.startswith("commit|"):
            return bool(when) and times(held.text) == when
        return held.kind == "request" and bool(when) and times(held.text) == when
    if new.kind == "request":
        if held.kind == "request":
            return bool(times(new.text)) and times(held.text) != times(new.text) and _same_request(held.text, new.text)
        return held.kind == "commitment" and bool(times(new.text)) and times(held.text) == times(new.text)
    return False


def equivalent(a: str, b: str) -> bool:
    """Two ledger items that say the same thing, with the same figures, dates and polarity."""
    if norm(a) == norm(b):
        return True
    da, db = _held(a), _held(b)
    if len(da) == len(db) == 1:
        return same(da[0], db[0]) and same(db[0], da[0])
    return (similar(a, b) and figures(a) == figures(b) and times(a) == times(b)
            and bool(NEGATION.search(a)) == bool(NEGATION.search(b)))


def replaces(instruction: str, item: str) -> bool:
    """True when the instruction clearly replaces or withdraws this ledger constraint."""
    wanted = directives(instruction)
    return any(conflicts(held, new) for held in _held(item) for new in wanted)


_PERMITS = ("length", "tone", "format", "prohibition")


def style_part(instruction: str, constraints: List[str]) -> str:
    """The parts of an instruction that only concern how the reply reads or what it leaves out.

    Used for text that came from an AI suggestion. It may set a style, but it may not commit the user, lift or
    replace a "do not", or decide about commitments either way.
    """
    bans = [held for item in constraints for held in _held(item)
            if held.kind == "prohibition" or held.value.startswith("-")]
    kept = []
    for segment in segments(instruction):
        found = _parse_segment(segment)
        if found and all(d.kind in _PERMITS and not d.value.startswith("commit|")
                         and not any(conflicts(ban, d) for ban in bans) for d in found):
            kept.append(segment)
    return ". ".join(kept)


def covers(item: str, directive: Directive) -> bool:
    """True when a ledger item already says what the directive asks for, in whatever words."""
    if any(same(directive, held) for held in _held(item)):
        return True
    if directive.kind in ("length", "tone", "format"):
        return False
    if directive.kind == "prohibition":
        return (bool(NEGATION.search(item)) and not any(h.kind == "prohibition" for h in _held(item))
                and bool(_topic(directive)) and _within(_topic(directive), tokens(item)))
    return (overlaps(item, directive.text) and times(item) == times(directive.text)
            and bool(NEGATION.search(item)) == bool(NEGATION.search(directive.text)))


# ---------- Did the user ask for this ledger change? ----------

_LIFT_CUE = re.compile(
    r"\b(?:fine|ok|okay|can|may|allow(?:ed)?|actually|instead|no longer|after all|any ?more|forget|drop|remove|ignore|lift"
    r"|cancel|confirm|commit|promise|mention|include|add|say|tell|use|now|change|replace|rather)\b", re.IGNORECASE)
_WRONG_CUE = re.compile(
    r"\b(?:actually|correct(?:ion|ed)?|instead|rather than|should (?:be|say|read)|wrong|incorrect|mistake|typo|sorry"
    r"|not|isn['’]t|wasn['’]t|meant|change|remove|forget|drop|no longer|never"
    # Stage 7: "make that 14 August", "no wait, 15", "scratch that".
    r"|make (?:that|it)|no,? wait|wait,? no|scratch that)\b", re.IGNORECASE)
_REVOKE_ANY = re.compile(
    r"\b(?:ignore|forget|drop|remove|cancel|lift|scrap|undo)\s+(?:(?:all|my|the|that|those|these|previous|earlier|last|other|of)\s+)*"
    r"(?:restriction|constraint|instruction|limit|rule|preference|fact|condition)s?\b"
    r"|\b(?:restriction|constraint|limit|rule|preference|condition)s?\b.*\b(?:no longer|ignore|forget|not needed"
    r"|(?:does not|doesn['’]t|do not|don['’]t) (?:matter|apply))\b", re.IGNORECASE)
_NON_LATIN = re.compile(r"[^\W\d_a-zA-ZÀ-ɏ]")


def supports_change(section: str, before: str, after: str, instruction: str) -> Optional[bool]:
    """Whether the user's instruction asks for changing (or, with an empty `after`, removing) a ledger item.

    None means it cannot be judged here: the instruction is in a script these English patterns cannot read.
    """
    if section == "constraint" and replaces(instruction, before):
        return True
    if _REVOKE_ANY.search(instruction):
        return True

    # A recognised style or "do not mention" request is complete in itself: it cannot also mean
    # "drop this fact". A segment with a figure in it is still looked at, since it may be a correction.
    relevant = []
    for segment in segments(instruction):
        found = _parse_segment(segment)
        settled = found and all(d.kind in ("length", "tone", "format", "prohibition") for d in found)
        if not settled or (figures(segment) and found[0].kind != "length"):
            relevant.append(segment)
    text = ". ".join(relevant)
    said = _content(text)
    if not said:
        return None if _NON_LATIN.search(instruction) else False

    old, new = _content(before), _content(after)
    touched = bool(old & said)
    if section == "fact":
        # Words the reply is to pass on are no correction of a fact: "tell them not to ignore the reminders".
        # Neither is a judgement about somebody else: "it is wrong of them to ignore three reminders".
        cue = any(_WRONG_CUE.search(segment) for segment in relevant if not _CONVEYS.match(segment) and not _NOT_AN_ERROR.search(segment))
    else:
        cue = bool(_LIFT_CUE.search(text))
    if not after.strip():
        supported = touched and cue
    else:
        added, lost = new - old, old - new
        grounded = bool(added) and len(added & said) / len(added) >= 0.5
        # Only a date or a figure is swapped ("ask for Wednesday instead"): the rest of the item is intact.
        lost = lost - figures(before) - tokens(" ".join(times(before)))
        if section == "constraint" and NEGATION.search(before) and not NEGATION.search(after):
            supported = touched and cue
        elif section == "constraint":
            supported = grounded and (touched or not lost) or touched and cue
        else:
            supported = grounded and bool(new & old or touched) or touched and cue
    if not supported and _NON_LATIN.search(instruction):
        return None
    return supported


# ---------- Taking a fact back, or only leaving it out of the reply ----------
#
# Five things look alike and are not the same (owner's policy, 20 Dec 2026): taking a fact back because it is wrong;
# leaving it out of the reply, which does not make it untrue; taking back permission for a promise
# (conversation_authority.py); pointing at "that" when several things were said; and an ordinary sentence that
# happens to hold "ignore" or "drop". Only what the sentence itself says is read here. Whose fact is meant, and what
# follows for the ledger, is decided in conversation_facts.py and conversation_studio.py.

WITHDRAW, OMIT, UNCLEAR, MEANT, KEEP = "withdraw", "omit", "unclear", "meant", "keep"


@dataclass(frozen=True)
class TakeBack:
    """What one sentence of the user does to something they said before.

    kind:        WITHDRAW (it is wrong), OMIT (leave it out of the reply; nothing says it is wrong), UNCLEAR (one of
                 the two, and the words do not tell which) or MEANT ("I meant the fire inspection": an answer to the
                 question which of several things was taken back, and nothing by itself)
    topic:       the words naming what is meant, or "" when the sentence points back
    points_back: "ignore that", "I mixed it up": about what was said just before
    """
    kind: str
    topic: str = ""
    points_back: bool = False


_TB_LEAD = re.compile(
    r"^\W*(?:(?:actually|ok|okay|oh|oops|hmm|sorry|please|also|then|so|no|wait|well|right|correction|update|and|but)\b[\s,:;.!-]*)+",
    re.IGNORECASE)
# What the reply is to pass on, or a reminder to the assistant. Not a statement about the user's own facts.
_CONVEYS = re.compile(
    r"^(?:tell|ask|say|add|mention|remind|thank|write|include|explain|note that|point out|stress|emphasi[sz]e|make (?:it )?clear"
    r"|let (?:them|him|her) know|inform|warn|reassure|apologi[sz]e|don['’]?t forget|do not forget|remember to|make sure)\b", re.IGNORECASE)
_TB_VERB = r"(?:ignore|disregard|forget|scratch|strike|scrap|drop|remove|delete|skip|omit|cut|never ?mind|leave out|take out|take back|retract|withdraw)"
_DISMISS = re.compile(
    rf"^(?P<verb>{_TB_VERB})\s+(?P<object>.+)$|^(?P<verb2>leave)\s+(?P<object2>.+?)\s+out\b(?P<tail2>.*)$"
    r"|^(?P<verb3>take)\s+(?P<object3>.+?)\s+(?P<way3>out|back)\b(?P<tail3>.*)$", re.IGNORECASE | re.DOTALL)
_TB_OBJECT_END = re.compile(r"\s*[,;:.!\u2013\u2014]\s*|\s+-\s+|\s+(?=(?:because|since|as|it was|it is|it['’]s|that was|that['’]s|i mixed|i was|i got|wrong)\b)", re.IGNORECASE)
_POINTS_BACK = re.compile(
    r"^(?:(?:all (?:of )?)?(?:that|it|this|those|these|them)|what i (?:just )?(?:said|wrote|told you)|the last (?:bit|part|point|thing|one)"
    r"|my last (?:point|message|note|instruction))(?:\s+(?:please|now|again|for now))?$", re.IGNORECASE)
_SAID_ABOUT = re.compile(r"\bwhat i (?:just )?(?:said|wrote|told you|mentioned) (?:about|on|regarding) (?P<topic>.+)$", re.IGNORECASE)
# "The bit about ...": a part of the reply, so what is asked for is an omission.
_REPLY_PART = re.compile(
    r"^(?:(?:the|that|any|this|my)\s+)?(?:bit|part|line|sentence|paragraph|mention|reference|section|point|detail|stuff)s?\s+"
    r"(?:about|on|regarding|concerning|where|with|of|to)\s+(?P<topic>.+)$", re.IGNORECASE)
_IN_REPLY = re.compile(
    r"\b(?:out of|from|in|of)\s+(?:the|my|this|your|our)\s+(?:reply|response|message|e-?mail|draft|text|answer|note|letter)\b", re.IGNORECASE)
_STRONG_VERBS = ("take back", "retract", "withdraw")
_OMIT_VERBS = ("skip", "omit", "cut", "leave out", "take out")
_SCRATCH_VERBS = ("scratch", "strike", "scrap")
# Says that what was said was a mistake, whatever it was about.
_ERROR = re.compile(
    r"\b(?:that|it|this|which)(?:['’]s| is| was) (?:(?:all|just|simply|completely|totally) )?(?:wrong|incorrect|not right|not true|untrue"
    r"|a mistake|inaccurate|mistaken|not correct)\b"
    r"|\b(?:i|we) (?:was|were|am|are) (?:wrong|mistaken)\b|\b(?:i|we) got (?:that|it|this|them) (?:wrong|mixed up|confused)\b"
    r"|\bmy (?:mistake|error|bad)\b|\bmixed (?:(?:it|that|them|this|things|the \w+) )?up\b|\bconfused (?:it|that|them) with\b"
    # Stage 7: the user's own slip in a few more words. Only in the first person: "they mixed the orders up" is about them.
    r"|\b(?:i|we)(?:['’]ve| have| had)? (?:just )?(?:mixed|muddled|got) (?:\w+ ){1,3}(?:up|wrong|confused)\b|\b(?:i|we) (?:made|have made|['’]ve made) a mistake\b"
    r"|\b(?:i|we) mis(?:spoke|remembered|read|typed|heard)\b"
    r"|\b(?:not|n['’]t) (?:ours|mine|for us)\b|\b(?:is|was|are|were) (?:incorrect|wrong|untrue|not true|not correct|inaccurate|not right)\b"
    r"|\b(?:never|did not|didn['’]t) happen(?:ed)?\b|\bno longer (?:true|correct|the case)\b", re.IGNORECASE)
# "It was the other building": a mistake when it stands as the reason of a dismissal or after "sorry", and an ordinary
# statement otherwise ("the meeting was in the other building").
_ELSEWHERE = re.compile(
    r"\b(?:was|is|were|are)(?: for| about)? (?:(?:the|a|an|some) )?(?:other|another|different|wrong) \w+"
    r"|\bwrong (?:building|site|project|one|person|client|customer|order|account|file|date|day|number|figure|address|place|job|room|unit)\b",
    re.IGNORECASE)
_SORRY = re.compile(r"^\W*(?:sorry|oops|my (?:mistake|bad|error)|correction|apologies|whoops)\b", re.IGNORECASE)
# A judgement about somebody else is no correction of the user's own fact: "it is wrong of them to ignore three reminders".
_NOT_AN_ERROR = re.compile(
    r"\bwrong (?:of|for) (?:them|him|her|you|us|me)\b|\bwrong (?:of|for) \w+ to\b"
    r"|\b(?:they|he|she|you|the (?:sender|client|customer|landlord|tenant|supplier|manager))(?:['’]re| is| are| was| were| got it| got that) "
    r"(?:wrong|mistaken|incorrect)\b", re.IGNORECASE)
_RETRACTS = re.compile(
    r"\bi (?:take|took) (?:back|(?:that|it|this) back)(?: what i (?:said|wrote))?(?: about (?P<a>.+))?$"
    r"|\bi (?:was|am) (?:wrong|mistaken) about (?P<b>.+)$"
    r"|\bwhat i (?:said|wrote) about (?P<c>.+?) (?:was|is) (?:wrong|incorrect|not right|a mistake|not true|untrue)\b", re.IGNORECASE)
# "The inspection was not ours." Not "not ours to decide", which is about who decides.
_NOT_OURS = re.compile(r"\b(?:not|n['’]t) (?:ours|mine|for us)\b(?=\W*$|\s*[,.;!])", re.IGNORECASE)
_POINTING_ERROR = re.compile(
    r"\b(?:that|it|this)(?:['’]s| is| was) (?:(?:all|just|simply|completely|totally) )?(?:wrong|incorrect|not right|not true|untrue|a mistake"
    r"|inaccurate|mistaken|not correct)\b|\bi got (?:that|it|this) wrong\b|\bmixed (?:it|that|them|this|things) up\b|\bmixed up\b"
    r"|\b(?:i|we)(?:['’]ve| have| had)? (?:just )?(?:mixed|muddled|got) (?:something|things|some things|a few things|it all) (?:up|wrong|confused)\b"
    r"|\b(?:i|we) (?:made|have made|['’]ve made) a mistake\b|\b(?:i|we) mis(?:spoke|remembered)\b", re.IGNORECASE)
# The answer that nothing was meant to be taken back. It only ever releases facts that wait for the user's word.
# It is the whole sentence or nothing: "keep everything short", "they are fine with Friday", "they are not true" and
# "those are not the facts" say something else, and a fact the user may have taken back is not confirmed by them.
_THE_FACTS = (r"(?:(?:both(?: of them| facts| of the facts)?|all(?: of (?:it|them|that))?|they|these|those|the (?:two |other )?facts?|the details?"
              r"|everything|it all|what i (?:said|wrote))(?:\s+(?:that\s+)?i\s+(?:said|wrote))?)")
_KEEPS = re.compile(
    r"^\W*(?:(?:no|yes|ok|okay|sorry|actually)\W+)*(?:"
    rf"(?:{_THE_FACTS}\s+(?:is|are|was|were)|they['’]re)\s+(?:(?:all|both|still|completely)\s+)?(?:right|correct|true|accurate)"
    rf"|{_THE_FACTS}\s+(?:still\s+)?(?:stays?|stands?|holds?)(?:\s+(?:true|in|as (?:it is|they are)))?"
    r"|(?:keep|use)\s+(?:everything|both|them|all|it all|all of (?:it|them)|the facts?|the details?|both facts)(?:\s+(?:in|as (?:it is|they are)|(?:that\s+)?(?:i|we)\s+(?:said|wrote)))?"
    r"|(?:all|both|everything)\s+(?:is\s+|are\s+)?correct(?:\W+(?:send it|go ahead))?"
    r"|(?:nothing|neither|none of (?:it|them|that))\s+(?:is|was|are|were)\s+wrong(?:\s+with\s+(?:it|them|that|the facts?|the details?))?"
    r"|(?:don['’]t|do not)\s+(?:remove|delete|drop|withdraw|take back)\s+(?:anything|any of (?:it|them)|either(?: of them)?|them|the facts?)"
    r")(?:\s+as (?:i|we) said)?(?:\W+(?:(?:so|and|please)\s+)*(?:keep|use)\s+(?:them|both|it|it all|everything|all of (?:it|them))(?:\s+(?:in|as (?:it is|they are)))?)?\W*$"
    r"|\bi (?:meant|mean|was talking about) (?:the |my |your )?(?:draft|reply|wording|message|sentence|text|e-?mail|instruction|tone|last (?:instruction|change))\b"
    r"|\b(?:meant|mean|talking about|referring to|change|fix|shorten|rewrite)\b[^.?!]*,?\s+not the facts?\W*$", re.IGNORECASE)
_MEANT = re.compile(r"^(?:i (?:meant|mean|was talking about|was referring to)|meaning|namely)\s+(?P<topic>.+?)\s*(?:[,;:.!]|$)", re.IGNORECASE)
_IT_ONLY = re.compile(r"^(?:that|it|this|those|them|all (?:of )?that)$", re.IGNORECASE)
# Where one sentence gives two instructions: "the inspection part is right, but ignore what I said about the railings".
# Stage 7: also at a comma in front of the verb ("Tuesday no longer works, forget Tuesday"), unless what stands before the
# comma is a condition ("if they call, ignore it").
_TB_CHUNKS = re.compile(rf"\s*;\s*|,?\s+but\s+|,?\s+and\s+(?=(?:please\s+)?(?:{_TB_VERB}|leave|take)\b)", re.IGNORECASE)
_TB_AFTER_COMMA = re.compile(rf",\s+(?=(?:please\s+)?(?:so\s+)?{_TB_VERB}\b)", re.IGNORECASE)
_TB_CONDITION = re.compile(r"^\W*(?:if|unless|in case|when|whenever|once|should)\b", re.IGNORECASE)


def is_error_statement(text: str) -> bool:
    """Whether the words say that something said before was a mistake (and not that somebody else is in the wrong)."""
    return bool(_ERROR.search(text)) and not _NOT_AN_ERROR.search(text)


_TAKE_BACKS: dict = {}  # sentence -> what it asks for. One sentence is asked about once per fact, so the answer is kept.


def take_backs(sentence: str) -> Tuple[TakeBack, ...]:
    """Every withdrawal or omission one sentence asks for. Empty for anything else, however many "ignore" it holds."""
    if len(sentence) > 600:
        return ()  # Nobody takes something back in a sentence this long; dictated text without full stops is read elsewhere.
    if sentence in _TAKE_BACKS:
        return _TAKE_BACKS[sentence]
    found, parts = [], [(chunk or "").strip() for chunk in _TB_CHUNKS.split(sentence)]
    parts = [piece.strip() for part in parts if part
             for piece in ([part] if _TB_CONDITION.match(part) else _TB_AFTER_COMMA.split(part)) if piece.strip()]
    for part in parts:
        one = _take_back(part)
        # "Nothing was taken back" is said by a whole sentence: "what I said is right but not about the railings" and
        # "... was true but no longer is" say something else.
        if one and one.kind == KEEP and len(parts) > 1:
            continue
        if one and one not in found:
            found.append(one)
    if len(_TAKE_BACKS) >= 2048:
        _TAKE_BACKS.clear()
    _TAKE_BACKS[sentence] = tuple(found)
    return _TAKE_BACKS[sentence]


def _take_back(sentence: str) -> Optional[TakeBack]:
    text = _TB_LEAD.sub("", sentence).strip(" \t.!,;:")
    if not text or sentence.rstrip().endswith("?") or _CONVEYS.match(text):
        return None
    mistake = is_error_statement(sentence)
    dismiss = _DISMISS.match(text)
    if dismiss:
        verb = " ".join((dismiss["verb"] or f"{dismiss['verb2'] or dismiss['verb3']} {dismiss['way3'] or 'out'}").lower().split())
        verb = "never mind" if verb == "nevermind" else verb
        named = _TB_OBJECT_END.split(dismiss["object"] or dismiss["object2"] or dismiss["object3"] or "", maxsplit=1)[0]
        named = _IN_REPLY.sub(" ", named).strip()
        about, part = _SAID_ABOUT.search(named), _REPLY_PART.match(named)
        back = bool(_POINTS_BACK.match(named))
        topic = "" if back else about["topic"] if about else part["topic"] if part else named
        if not back and not tokens(topic):
            return None
        # "Drop the greeting", "never mind the tone": about how the reply reads, not about a fact.
        style = _parse_segment(text)
        if style and all(d.kind in ("length", "tone", "format") for d in style) or not back and not about and _PARTIAL.search(named) and not part:
            return None
        if mistake or _ELSEWHERE.search(sentence) and not _NOT_AN_ERROR.search(sentence):
            kind = WITHDRAW
        elif about or back and verb in _STRONG_VERBS:
            kind = WITHDRAW   # "I take that back", "ignore what I said about X". "Withdraw the offer" is an act, not a correction
        elif part or _IN_REPLY.search(sentence) or verb in _OMIT_VERBS:
            kind = OMIT
        elif back and verb in _SCRATCH_VERBS:
            kind = WITHDRAW
        else:
            kind = UNCLEAR
        if back and (kind == UNCLEAR or kind == OMIT and not _IN_REPLY.search(sentence) and verb not in ("leave out", "take out")
                     or not mistake and directives(sentence)):
            # "Forget it", "never mind", "scratch that, make it shorter": about the draft or the instruction before, as far
            # as anybody can tell. Without a reason it is not read as taking a fact back.
            return None
        return TakeBack(kind, topic, back)

    if _KEEPS.search(text):
        return TakeBack(KEEP, "", True)   # "both are right", "I meant the draft, not the facts": nothing is taken back
    meant = _MEANT.match(text)
    if meant and tokens(meant["topic"]):
        return TakeBack(MEANT, meant["topic"], False)
    retracts = _RETRACTS.search(text)
    if retracts:
        topic = (retracts["a"] or retracts["b"] or retracts["c"] or "").strip(" .!,;:")
        if _IT_ONLY.match(topic) or not topic:
            # "I was wrong about that" after a clause of its own: the clause says what is wrong, and is read as such.
            return None if tokens(text[:retracts.start()]) else TakeBack(WITHDRAW, "", True)
        return TakeBack(WITHDRAW, topic, False)
    if _NOT_AN_ERROR.search(sentence):
        return None
    # "The inspection was not ours", "sorry, it was the other building": the thing belongs elsewhere, so what was said
    # about it here does not hold. What stands in front names the thing.
    not_ours = _NOT_OURS.search(text)
    elsewhere = _ELSEWHERE.search(text) if not_ours or _SORRY.match(sentence) else None
    if not_ours or elsewhere:
        first = min(m.start() for m in (not_ours, elsewhere) if m)
        topic = re.sub(r"\b(?:was|were|is|are|being|been|has|have|had|not)\b|n['’]t\b", " ", text[:first], flags=re.IGNORECASE).strip(" ,;:")
        if _IT_ONLY.match(topic):
            return TakeBack(WITHDRAW, "", True)   # "it was the other building": about what was said just before
        if not tokens(topic) or NEGATION.search(topic):
            return None                           # "sorry, wrong file" names nothing the user said
        return TakeBack(WITHDRAW, topic, False)
    # "That was wrong", "I mixed it up": about what was said just before. A sentence that also says what is wrong
    # ("the fire inspection is not done, that was wrong") is read where facts are compared, word for word.
    pointing = _POINTING_ERROR.search(text)
    if mistake and pointing and not tokens(_ERROR.sub(" ", text)) - {"mix", "mixed", "wrong", "mistake"}:
        return TakeBack(WITHDRAW, "", True)
    return None


def corrects_fact(old: str, new: str, instruction: str) -> bool:
    """True when the user's own words replace `old` with `new`, even if the model did not declare it."""
    added = _content(new) - _content(old)
    return bool(added) and added <= _content(instruction) and overlaps(old, new) and bool(_WRONG_CUE.search(instruction))


# ---------- Length ----------

# A reply that grew by more than this after a style-only change gets a review note. It is a prompt to
# look, not a limit: nothing is cut or regenerated. Very small differences are never reported.
REVIEW_GROWTH = 0.25
REVIEW_MIN_WORDS = 5
# What the model is asked to aim for. Tighter than the review threshold because models overshoot.
TARGET_GROWTH = 0.10

_RESTYLE = re.compile(
    r"^(?:rephrase|reword|soften|polish|simplify|smooth(?:en)?|tidy|proofread|warm)\b[^.]{0,40}$"
    r"|^(?:fix|correct|check)\s+(?:the\s+|any\s+)?(?:grammar|spelling|punctuation|typos?)\b",
    re.IGNORECASE,
)


def length_preference(constraints: List[str], instructions: List[str]) -> Optional[str]:
    """The length preference in force: "short", "long", "limit:50:word" or None.

    The ledger decides; the instruction history (oldest first) is only read when the ledger holds none.
    """
    held = [d.value for item in constraints for d in _held(item) if d.kind == "length"]
    if held:
        return next((v for v in held if v.startswith("limit")), held[-1])
    current = None
    for instruction in instructions:
        for directive in directives(instruction):
            if directive.kind == "length":
                current = directive.value
            elif directive.kind == "lift" and directive.value == "length":
                current = None
    return current


def is_style_only(instruction: str) -> bool:
    """True when the whole instruction is about how the reply reads or what it leaves out, so that it gives
    no reason to grow. Anything unrecognised counts as content."""
    parts = segments(instruction)
    for part in parts:
        if _PARTIAL.search(part) or figures(part):
            return False
        found = _parse_segment(part)
        if not found and _RESTYLE.match(part):
            continue
        # Adding a greeting or a sign-off makes a reply longer; leaving one out does not.
        if not found or any(d.kind not in ("tone", "prohibition", "format")
                            or (d.kind == "format" and d.value.startswith("+")) for d in found):
            return False
    return bool(parts)


def changes_length(instruction: str) -> Optional[str]:
    return next((d.value for d in directives(instruction) if d.kind == "length"), None)


def length_baseline(history: List[Tuple[str, str]], current_draft: str) -> int:
    """Words the reply had when the user last changed its length or content.

    Measuring from there, not from the previous draft, stops a short reply from creeping back up
    over several style changes.
    """
    base = None
    for instruction, reply in history:
        if reply and (base is None or not is_style_only(instruction)):
            base = word_count(reply)
    return base if base is not None else word_count(current_draft)


def length_guide(preference: Optional[str], instruction: str, history: List[Tuple[str, str]],
                 current_draft: str) -> Optional[dict]:
    """Figures the model gets when a short reply is only being restyled; None when growth may be wanted."""
    if preference != "short" or not is_style_only(instruction):
        return None
    current = word_count(current_draft)
    base = length_baseline(history, current_draft)
    target = max(base + 2, round(base * (1 + TARGET_GROWTH)))
    return {"current_words": current, "aim_for_at_most_words": max(target, current)}


def length_review(preference: Optional[str], instruction: str, history: List[Tuple[str, str]],
                  current_draft: Optional[str], reply: str) -> Optional[str]:
    """A note when the reply does not fit the length the user asked for. The reply is never altered."""
    words = word_count(reply)
    if preference and preference.startswith("limit:"):
        _, number, unit = preference.split(":")
        count = words if unit == "word" else sum(s[-1] in ".!?" for s in sentences(reply))
        if count > int(number):
            plural = "" if number == "1" else "s"
            return f"You asked for at most {number} {unit}{plural}; this reply has {count}."
    if not current_draft:
        return None
    before = word_count(current_draft)
    if changes_length(instruction) == "short":
        if words >= before and before > REVIEW_MIN_WORDS:
            return f"You asked for a shorter reply, but this version is not shorter ({before} words before, {words} now)."
        return None
    if preference == "short" and words > before and is_style_only(instruction):
        base = length_baseline(history, current_draft)
        if words - base >= REVIEW_MIN_WORDS and words > base * (1 + REVIEW_GROWTH):
            return (f"You asked to keep the reply short, and it has grown from {base} to {words} words. "
                    "Nothing was cut. Ask for a shorter version if this is too long.")
    return None


# ---------- Does the reply respect what the user ruled out? ----------

# Too common to show on their own that a topic came up ("the incidence rate" is recognised by "incidence").
_GENERIC = frozenset(tokens(
    "rate date issue problem number amount figure detail details information thing things fact word words topic matter "
    "current recent low high exact specific anything"))
_GREETING = re.compile(r"^\s*(?:hi|hello|hey|dear|good (?:morning|afternoon|evening)|greetings)\b", re.IGNORECASE)
_SIGN_OFF = re.compile(
    r"^\s*(?:(?:best|kind|warm|many)\s+(?:regards|wishes|thanks)|best|regards|sincerely|yours\s+\w+|thanks|thank you|cheers)"
    r"\s*[,.!]?\s*$", re.IGNORECASE)


def restriction_review(reply: str, constraints: List[str]) -> List[str]:
    """Notes for restrictions the reply seems to break. Word matching only, so each says "seems" or shows why."""
    notes = []
    lines = [line for line in reply.splitlines() if line.strip()]
    for item in constraints:
        for directive in _held(item):
            if directive.kind == "prohibition" and directive.value.startswith("mention|"):
                for topic in re.split(r"\s*,\s*(?:(?:and|or)\s+)?|\s+(?:and|or)\s+", directive.value.partition("|")[2]):
                    words = tokens(topic)
                    words = words - _GENERIC or words
                    hit = next((s for s in sentences(reply) if words and words <= tokens(s)), None)
                    if hit:
                        quote = " ".join(hit.split())
                        quote = quote if len(quote) <= 160 else quote[:157].rstrip() + "..."
                        notes.append(f"The reply seems to mention something you ruled out (\"{item.rstrip('.')}\"). "
                                     f"Check: \"{quote}\"")
                        break
            elif directive.value == "-em dashes" and "—" in reply:
                notes.append("The reply contains an em dash, which you asked to avoid.")
            elif directive.value == "-greeting" and lines and _GREETING.match(lines[0]):
                notes.append("The reply opens with a greeting, which you asked to leave out.")
            elif directive.value == "-sign-off" and any(_SIGN_OFF.match(line) for line in lines[-2:]):
                notes.append("The reply ends with a sign-off, which you asked to leave out.")
    return list(dict.fromkeys(notes))
