"""Which parts of a reply commit the user to something.

Direct promises ("we will", "I guarantee") and indirect ones: passive ("the payment will be processed"), in the
third person ("our team will call you") or facing the recipient ("you will receive", "everything will be with you").
Whether the user's own words allow the promise is a separate question, answered by conversation_authority.py.

"Will" alone is not a promise. A statement about the future is left alone when it is refused, asked, hoped or
estimated, when someone else said it, when it hangs on a condition and names no date, or when an outside party does it.
The first-person patterns stay stricter on purpose: "hopefully we will finish by Friday" still shows a warning.

English word patterns, not understanding. They miss promises and they warn needlessly; they never change a reply.
"""
import re
from typing import List, Optional

from conversation_instructions import times

# ---------- Promises in the first person ----------

DIRECT = re.compile(
    r"\b(?:we|i)(?:\s+will|\s+shall|['’]ll)\b"
    r"(?!\s+(?:always\s+|never\s+)?(?:admit|miss|cherish|treasure|remember(?! to))\b)"
    r"|\b(?:we|i)\s+(?:can\s+)?(?:confirm|guarantee|promise|commit|assure|undertake)\b"
    r"|\b(?:we\s+are|i\s+am|we['’]re|i['’]m)\s+(?:committed|going)\s+to\b"
    r"|\b(?:guaranteed?|rest assured|you have (?:my|our) word)\b"
    r"|\bconsider it (?:done|sorted|handled|taken care of)\b|\bcount (?:me|us) in\b"
    # A waiver is a promise too, although it is worded as a refusal.
    r"|\byou\s+(?:won['’]t|will not)\s+(?:be (?:charged|billed)|pay|owe|have to pay)\b|\bthere will be no (?:\w+ )?(?:charge|cost|fee)s?\b",
    re.IGNORECASE,
)
# "Yes, we can complete it by Friday" accepts a deadline. Without a date it only says what is possible.
ABILITY = re.compile(
    r"\b(?:we|i)\s+(?:can|(?:are|am)\s+able\s+to)\s+(?:\w+ly\s+|also\s+|still\s+)*"
    r"(?:complete|finish|deliver|send|share|provide|submit|process|pay|ship|have|get|meet (?:the|your|that|this)"
    r"|(?!see|understand|imagine|tell|appreciate|hear|only|confirm)\w+(?=[^,;]*\bby\b))\b", re.IGNORECASE)

# ---------- Indirect promises ----------

_WILL = r"(?:\bwill|\bshall|['’]ll|(?:\b(?:is|are)|['’](?:s|re))\s+going\s+to)"
# Words that may stand between "will" and the verb. "Will probably" and "will hopefully" are estimates.
_ADV = (r"(?:[\s,]+(?:all|still|now|then|also|soon|shortly|always|of course|"
        r"(?!probably|possibly|hopefully|ideally|presumably|potentially|likely|hardly|only|reply|supply|apply|rely)\w+ly)\b,?)*\s+")
_DONE = (
    r"(?:completed?|delivered|done|finished|ready|resolved|shipped|sent|paid|refunded|credited|processed|shared|provided"
    r"|issued|transferred|dispatched|reimbursed|submitted|finali[sz]ed|sorted|fixed|arranged|replaced|returned|corrected"
    r"|cleared|couriered|posted|mailed|handled|addressed|emailed|forwarded|uploaded|settled|installed|repaired|taken care of|dealt with|wrapped up"
    r"|with (?:you|them)|in your (?:hands|inbox|account|possession)|on (?:its|their) way)\b"
)
# These also describe events, so they count only for something that is the user's side's to deliver.
_DONE_IF_OURS = (r"(?:available|released|published|launched|confirmed|approved|in place|there|updated|reviewed|made|extended"
                 r"|reduced|waived|rescheduled|collected|cancell?ed|reinstated|restored|activated|removed|added)\b")
_DELIVERABLE = (
    r"\b(?:reports?|data|datasets?|files?|documents?|drafts?|versions?|cop(?:y|ies)|invoices?|payments?|refunds?|credits?"
    r"|orders?|parcels?|packages?|shipments?|deliver(?:y|ies)|replacements?|items?|goods|works?|projects?|tasks?|interviews?"
    r"|surveys?|fieldwork|annex|slides|deck|presentation|proposals?|quot(?:e|es|ation)|contracts?|agreement|updates?"
    r"|response|reply|answers?|feedback|details|information|links?|access|everything|all|it|these|those|rest|remainder"
    r"|remaining|balance|amount|funds|money|certificates?|letter|minutes|fix|repairs?|changes|corrections|figures|results"
    r" of|our|my|your)\b"
)
_ACTS = (
    r"(?:deliver|complete|finish|send|share|provide|process|call|contact|email|message|text|ring|phone|reach out|get back"
    r"|get in touch|be in touch|visit|attend|join|review|check|follow up|handle|fix|resolve|prepare|submit|pay|refund"
    r"|reimburse|issue|release|confirm|update|arrange|organi[sz]e|schedule|book|bring|collect|pick|meet|help|assist|support"
    r"|respond|reply|look (?:into|after)|take (?:care|over)|cover|replace|return|make|install|repair|close|sign|ship"
    r"|forward|inform|notify|let|walk you|show you|guide you|come (?:back|over|by|round)|return|be (?:available|there|ready|on site|present))\b"
)
_OWN_PEOPLE = (
    r"\bour\s+(?:[\w'’-]+\s+){1,4}?"
    r"|\bmy\s+(?:[\w'’-]+\s+){0,2}?(?:colleagues?|manager|team|assistant|boss|deputy|office|supervisor|director|partner)\s+"
    r"|\b(?:someone|somebody|(?:one|both|all|two|some) of us|a colleague|a member of (?:our|the|my) \w+)\s+(?:(?:from|in|on|at) (?:our|my|the) \w+\s+)?"
    r"|\bthe\s+(?:[\w-]+\s+){0,2}?(?:team|engineer|technician|driver|workshop|warehouse)\s+(?:(?:who|that)\s+(?:[\w'’-]+\s+){1,8}?)?"
    r"|\b(?:finance|accounts|payroll|hr|it support|support|operations|logistics|dispatch|legal)\s+"
)
# Who is not the user's side. "The client will share their feedback" is not a promise by the user.
_OUTSIDERS = (
    r"(?:bank|clients?|customers?|courier|government|ministry|university|authorit(?:y|ies)|courts?|regulator|organi[sz]ers?"
    r"|suppliers?|vendors?|venue|landlord|school|hospital|embassy|airline|post office|council|board|insurer|agency)\b"
)
_INDIRECT = re.compile(
    # everything will be with you / the payment will be processed
    rf"(?<!\byou){_WILL}{_ADV}(?:be|get)(?:{_ADV}|\s+){_DONE}"
    rf"|(?<!\byou){_WILL}{_ADV}(?:complete|finish)\b"
    rf"|\b(?:is|are)\s+being\s+{_DONE}(?=[^,;]*\b(?:you|your|today|tomorrow|tonight|this week)\b)"
    # the refund will reach your account
    rf"|{_WILL}{_ADV}(?:reach|get to|come to|land in|land with|arrive (?:with|at|in))\s+(?:you|your)\b"
    # you will receive / you will hear from us / you will be contacted
    rf"|\byou\s*{_WILL}{_ADV}(?:receive|hear\s+(?:back\s+)?from"
    rf"|be(?:{_ADV}|\s+)(?:contacted|notified|informed|updated|paid|refunded|reimbursed|compensated|sent|given|credited|told|called))\b"
    r"|\byou\s+(?:can|may|will)\s+(?:\w+ly\s+)?(?:expect|count on|rely on)\b|^\W*(?:please\s+)?expect\s+(?:the|your|it|our|an?)\b"
    # our team will finish / a colleague will call
    rf"|(?:{_OWN_PEOPLE}){_WILL}{_ADV}{_ACTS}",
    re.IGNORECASE,
)
_IF_OURS = re.compile(
    rf"{_DELIVERABLE}[^,;]*?{_WILL}{_ADV}(?:be(?:{_ADV}|\s+){_DONE_IF_OURS}|arrive\b|follow\b|go out\b)", re.IGNORECASE)
# A thing that will reach the recipient or be finished for them, whatever the thing is: "your order will ship on
# Monday", "the lease will follow tomorrow", "the site will be live next week", "the book will be printed by August 20",
# "the road will open by Thursday". Read by its structure, not by a list of things, and narrowly, because the same
# words also describe the world: "the shop will be closed on Monday", "the exam results will be released on Friday"
# and "my flight will land at 6pm" promise nothing. So it takes a date and one of three shapes:
#   it is sent ("ship", "go out", "follow"); it is in working order ("live", "online"); or it is done or opens BY a
#   date, which is how a deadline is worded. A day it merely happens on is not enough.
_THING = r"(?:(?:the|your|our|this|that|these|those|all|both|every|each|a|an)\s+(?:[\w'’-]+\s+){0,5}?[\w'’-]+|everything|it|they)"
_SENT = r"(?:ship|go (?:out|up|live)|follow)\b"
_WORKING = r"be(?:{adv}|\s+)(?:live|online|up and running|back (?:up|online)|in working order)\b"
_BY_A_DATE = (r"(?:be(?:{adv}|\s+)(?!able|unable|happy|glad|pleased|sorry|grateful|delighted|interested|welcome|closed|cancell?ed|delayed)"
              r"[a-z]+(?:ed|en|wn|pt|nt|ilt|ld|de)|open|reopen|launch|resume|start|be(?:{adv}|\s+)(?:open|available|ready|back))\b"
              # "by" has to be followed by a time: "held by Zoom" is no deadline
              r"(?=[^,;]*\bby\s+(?:the\s+|next\s+|this\s+|early\s+|late\s+)?(?:\d|end\b|mon|tue|wed|thu|fri|sat|sun|tomorrow|tonight|today|noon"
              r"|midnight|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|eod|eow|week|month|morning|evening|then\b))")
_SCHEDULED = re.compile(
    rf"^\W*(?:(?:and|but|so|then|also)\s+)?(?P<who>{_THING})\s*{_WILL}{_ADV}(?:{_SENT}|"
    + _WORKING.format(adv=_ADV) + "|" + _BY_A_DATE.format(adv=_ADV) + ")", re.IGNORECASE)
# "The delivery date will stay the same": an assurance that nothing changes, with or without a date.
_STAYS = re.compile(
    rf"^\W*(?:(?:and|but|so|then|also)\s+)?(?P<who>{_THING})\s*{_WILL}{_ADV}(?:stay|remain|be)\s+(?:the same|unchanged|as (?:planned|agreed|quoted|it is|they are)|in place)\b",
    re.IGNORECASE)
# "You'll have the contract by Tuesday", but not "you will have a great time on Saturday" or "you will have to sign".
_YOU_HAVE = re.compile(
    rf"\byou\s*{_WILL}{_ADV}(?:have|get)\s+(?!to\b|used\b|there\b|noticed\b|seen\b|fun\b"
    r"|(?:an?|the|your)?\s*(?:[\w-]+\s+)?(?:time|chance|day|trip|weekend|evening|journey|holiday)\b)", re.IGNORECASE)
# Anyone doing something for the recipient: "Priya will send you the file".
_FOR_YOU = re.compile(
    rf"(?P<who>[\w'’-]+(?:\s+[\w'’-]+)?)\s*{_WILL}{_ADV}(?!help|support|make|update|provide){_ACTS}[^;]*?\byour?\b",
    re.IGNORECASE)
# "Priya will attend". Case matters, so this one is separate.
_NAMED = re.compile(rf"\b(?P<who>[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)(?:\s+will|['’]ll)\s+(?:also\s+|then\s+)?{_ACTS}")
_NOT_A_NAME = re.compile(r"\b(?:I|We|You|He|She|They|It|This|That|These|Those|The|There|What|Who|Which|Everyone|People|Nobody|Rain|Dinner|Lunch)\b")
_NOT_A_PERSON = re.compile(rf"\b(?:it|this|that|which|these|those|you)$|{_DELIVERABLE}$|\b{_OUTSIDERS}", re.IGNORECASE)

# ---------- What turns a statement about the future into something else ----------

# A refusal. These phrases contain one only in form.
_NO_REFUSAL = re.compile(
    r"\b(?:do not|don['’]t|no need to|not to|never)\s+(?:worry|hesitate|be concerned|panic)\b"
    r"|\b(?:cannot|can['’]t|can not)\s+(?:wait|thank)\b|\bnot only\b", re.IGNORECASE)
DECLINED = re.compile(
    r"\b(?:will not|won['’]t|cannot|can['’]t|can not|unable|not able|not in a position|do not|don['’]t|not yet"
    r"|not (?:sure|certain)|no (?:guarantee|promise)|doubt)\b", re.IGNORECASE)
# "The parts we cannot ship today will be delivered by Friday": a refusal only reaches a later promise through a verb
# of saying or knowing ("cannot confirm that..."), or when it is about certainty itself.
_REFUSES_WHAT_FOLLOWS = re.compile(
    r"\b(?:cannot|can['’]t|can not|will not|won['’]t|do not|don['’]t|unable to|not able to|not in a position to|not yet)\s+(?:\w+\s+){0,3}?"
    r"(?:confirm|promise|guarantee|commit|say|assure|think|believe|know|expect|agree|state|tell|offer|want|accept|see|be)\b"
    r"|\bnot (?:sure|certain|guaranteed?)\b|\bno (?:guarantee|promise)\b|(?<!\bno )(?<!\bwithout )(?<!\bwithout a )\bdoubt\b"
    # "It is a long shot that we will have the parts by Thursday" promises nothing.
    r"|\b(?:a long shot|a stretch|unlikely|doubtful)\b", re.IGNORECASE)
# Right after "we will": "we will unfortunately not be able to". A later "not" belongs to something else ("we will deliver
# on Monday, not Friday"), and "we will never charge you for this" is a promise.
_REFUSED_AFTER = re.compile(r"[\s,]*(?:(?:\w+ly|also|now|still|therefore|sadly)\b[\s,]*)*(?:not|be unable|no longer be able)\b", re.IGNORECASE)
# "No data will be shared." The word has to open the statement that "will" belongs to.
_NOBODY = re.compile(
    r"(?:^|[,;])\W*(?:no|nothing|none|neither|nobody|no one)\b(?!\s*,|\s+(?:later|problems?|worr\w+|doubt|matter|need|longer|issues?)\b)"
    r"(?![^,;]*\b(?:is|are|was|were|has|have|can|to)\b)[^,;]*$", re.IGNORECASE)

_HOPED = re.compile(
    r"\b(?:hopefully|ideally|perhaps|maybe|probably|possibly|presumably|with (?:any )?luck|all being well|a long shot|a stretch|doubtful)\b"
    r"|\b(?:we|i)\s+(?:\w+ly\s+|still\s+|also\s+|do\s+)?(?:hope(?!\s+(?:this|that|it)\s+(?:confirms|clarifies|answers|explains|helps|makes)|\s+you\b)|expect|anticipate|estimate|think|believe|aim|intend|plan|imagine|assume|reckon)\b"
    r"|\b(?:am|are|['’]m|['’]re)\s+(?:\w+ly\s+)?(?:hoping|hopeful|expecting|aiming|planning|anticipating|estimating)\b"
    r"|\b(?:target|aim|goal|hope|estimate|plan|intention|expectation|forecast)\s+(?:is|was|remains)\b"
    r"|\bit (?:is|['’]s|seems|looks|appears)\s+(?:\w+\s+)?(?:possible|likely|expected|hoped|planned|estimated|as if|as though|like)\b"
    r"|\bif (?:all|everything|things) goes?\b|\bif possible\b", re.IGNORECASE)
_HOPED_AFTER = re.compile(
    r"\b(?:hopefully|if possible|all being well|if (?:all|everything|things) goes?)\b|\b(?:i|we) (?:hope|think|believe|expect)\W*$", re.IGNORECASE)
_ASKED = re.compile(
    r"\bwhether\b"
    r"|\b(?:please|kindly|could you|can you|would you)\s+(?:also\s+)?(?:confirm|ensure|make sure|check|advise|let (?:me|us) know|tell (?:me|us))\b"
    r"|\b(?:let (?:me|us) know|tell (?:me|us)|wonder\w*|ask\w*|(?:not|n['’]t|like to|want to|need to) know|not (?:yet )?known|unknown|unclear|no idea"
    r"|clear|depends?|check|see)\b[^,]*\b(?:if|when|how|what|where|who)\b",
    re.IGNORECASE)
_SAYS = (r"(?:said|says?|told (?:me|us)|wrote|mentioned|stated?|states|mentions|confirmed|explained|advised|informed (?:me|us)"
         r"|indicated|suggested|promised|assured (?:me|us)|expects?|wants?|thinks?|believes?|hopes?|claims?|claimed|assumes?)")
# Someone else's words: "the sender said the shipment will...", "I understand that...", "according to the courier,...".
# The speaker has to open the clause, so "the report you mentioned will be sent" is still a promise.
_REPORTED = re.compile(
    r"^\W*(?:as\s+|but\s+|and\s+|so\s+)?(?:"
    rf"(?:you|they|he|she|it)\s+(?:have\s+|has\s+|had\s+|also\s+|already\s+)*{_SAYS}\b(?!\s+(?:will|for)\b)"
    # A colleague or a department of the user's speaks for the user's side, so only outsiders are listed here.
    rf"|(?:(?:the|your|their|his|her)\s+)?(?:\w+\s+)?(?:{_OUTSIDERS}|sender|message|e-?mail|letter|notice|website|tracking page|invoice)\s+"
    rf"(?:have\s+|has\s+|had\s+|also\s+)*{_SAYS}\b(?!\s+(?:will|for)\b)"
    r"|(?:i|we)\s+(?:also\s+)?(?:understand|hear|heard|gather|see|note|read)\b(?!\s+(?:from|in|on)\s+(?:our|my)\b)"
    r"|(?:i|we)(?:\s+(?:was|were|am|are|have been|had been)|['’](?:ve been|m|re))\s+(?:told|informed|advised|assured|given to understand)\b(?!\s+by\s+(?:our|my)\b)"
    # "According to our schedule" is the user's side speaking.
    r"|according to\b(?!\s+(?:our|my)\b))", re.IGNORECASE)
# "After the review, ..." says when, not whether.
_CONDITION_FIRST = re.compile(r"^\W*(?:if(?! you(?:['’]re| are| were) (?:wondering|asking))|unless|once|when|provided|assuming|subject to|as soon as|in case|after (?:approval|payment|receipt))\b", re.IGNORECASE)
# "You will hear from me as soon as the results are in" is still a promise; "once approved" may never come.
_CONDITION_AFTER = re.compile(
    r"\b(?:if|unless|provided|assuming|subject to|pending|depending on)\b"
    r"|\b(?:once|as soon as(?! possible))\s+(?:[\w'’]+\s+){0,4}?(?:approv\w*|agree\w*|confirm\w*|sign\w*|paid|accept\w*)\b", re.IGNORECASE)
# A courier or a vendor usually acts for the user's side, so "by the courier" excuses nothing.
_BY_OUTSIDERS = re.compile(
    r"\b(?:by|from)\s+(?:(?:the|your|their|his|her|an?)\s+(?:[\w-]+\s+){0,2}?(?!courier|suppliers?|vendors?|agency)" + _OUTSIDERS + r"|your\s+(?:side|team|end)\b)", re.IGNORECASE)
_BY_SUBJECT_OUTSIDER = re.compile(rf"^\W*(?:the|your|their|his|her|an?)\s+(?:[\w-]+\s+){{0,2}}?{_OUTSIDERS}\s*$", re.IGNORECASE)

# "..., the landlord says": the word of somebody outside the writer's side, put at the end. "Our team says", "they say"
# and "apparently" excuse nothing: the reply still tells the reader that it will happen.
_SAID_SO_AFTER = re.compile(
    rf",\s*(?:the|my|their|your|his|her)\s+(?:[\w-]+\s+){{0,2}}?{_OUTSIDERS}\s+(?:says?|said|tells? (?:me|us)|told (?:me|us)|claims?)\W*$",
    re.IGNORECASE)
_SOMEONES_WORDS = re.compile(
    r"\b(?:says?|said|wrote|writes?|states?|stated|mention\w*|reads?|message|e-?mail|letter|chat|line|quot\w+|asked|told me)\b", re.IGNORECASE)
_QUOTED = re.compile(r"[\"“][^\"“”]{3,}[\"”]")

# ---------- Clauses ----------

_SPLIT = re.compile(
    r"\s*[;:—–]\s*|\s+-\s+|\s+so\s+that\s+|\s*,?\s+(?:but|however|and|so|yet|although|though|while|whereas|because|since)\s+|\s*,\s+"
    r"|(?<!\bsoon)(?<!\blong)(?<!\bwell)(?<!\bfar)(?<!\bmuch)\s+as\s+(?!(?:soon|long|well|far|much|if|though|requested|agreed|discussed)\b)", re.IGNORECASE)
_FINITE = (r"(?:will|shall|can|cannot|could|would|should|may|might|must|is|are|was|were|am|has|have|had|do|does|did|needs?"
           r"|\w+n['’]t)")
# A part that has a subject and a verb of its own starts a new clause. Anything else continues the one before it.
_OWN_CLAUSE = re.compile(
    r"^(?!(?:that|which|who|whom|whose|whether|if|unless|once|when|until|including|will|would|can|is|are|was|has|as soon as|provided)\b)"
    rf"(?:(?:[\w'’%&./₹$€£-]+\s+){{1,9}}?{_FINITE}\b|\w+['’](?:ll|re|m|ve|s|d)\b|consider it\b|rest assured\b|you have\b)", re.IGNORECASE)
# These openings belong to the clause that follows: "by Friday, ...", "if approved, ...", "hopefully, ...".
_OPENS_NEXT = re.compile(
    r"^\W*(?:if|unless|once|when|provided|assuming|subject to|as soon as|after|until|in case|by|on|before|from|within|in|at"
    r"|no later than|with (?:any )?luck|all being well|according to)\b|^\W*(?:hopefully|ideally|perhaps|maybe|probably|possibly)\W*$", re.IGNORECASE)


def clauses(sentence: str) -> List[str]:
    """The sentence cut where a new statement starts, so that one refusal does not excuse the promise beside it."""
    found: List[str] = []
    for part in _SPLIT.split(sentence):
        part = part.strip()
        if not part:
            continue
        if found and (_OPENS_NEXT.match(found[-1]) and not _DIRECT_OR_WILL.search(found[-1]) or not _OWN_CLAUSE.match(part)):
            found[-1] = f"{found[-1]}, {part}"
        else:
            found.append(part)
    return found


_DIRECT_OR_WILL = re.compile(rf"{_WILL}|{DIRECT.pattern}", re.IGNORECASE)


def _refuses_before(clause: str, match: "re.Match") -> bool:
    before = _REFUSES_WHAT_FOLLOWS.search(clause)
    return bool(before and before.start() <= match.start())


def _refused(clause: str, match: "re.Match") -> bool:
    # "I promise not to be late" is a promise all the same.
    modal = re.search(r"(?:will|shall|['’]ll|to|can)$", match[0], re.IGNORECASE)
    return _refuses_before(clause, match) or bool(modal and _REFUSED_AFTER.match(clause[match.end():]))


def _direct(clause: str) -> bool:
    for match in DIRECT.finditer(clause):
        if not _refused(clause, match) and not _confirms_a_fact(clause, match):
            return True
    return False


def _confirms_a_fact(clause: str, match: "re.Match") -> bool:
    """"I can confirm the team has four people" promises nothing. Whether it is true is a question for the other checks."""
    rest = clause[match.end():]
    return match[0].lower().endswith("confirm") and not times(rest) and not re.search(_WILL, rest, re.IGNORECASE) \
        and bool(re.search(r"\b(?:is|are|has|have|was|were)\b", rest, re.IGNORECASE))


def _accepts_a_date(clause: str) -> bool:
    match = ABILITY.search(clause)
    return bool(match and times(clause[match.end():]) and not _HOPED.search(clause) and not _ASKED.search(clause[:match.start()])
                and not _refused(clause, match))


def _indirect(clause: str) -> bool:
    match = _indirect_match(clause)
    if not match:
        return False
    before, after = clause[:match.start()], clause[match.end():]
    if _refuses_before(clause, match) or _NOBODY.search(before):
        return False
    if _HOPED.search(before) or _HOPED_AFTER.search(after) or _ASKED.search(before) or _REPORTED.match(clause):
        return False
    # "The office will be painted by Friday, the landlord says": only for what is read from the date alone. "Your parcel
    # will be delivered tomorrow, my courier says" is the writer's own sentence, as it always was.
    if match.re in (_SCHEDULED, _STAYS) and _SAID_SO_AFTER.search(after):
        return False
    # "The vendors will be paid": there the outsiders receive it.
    if _BY_OUTSIDERS.search(after) or _BY_SUBJECT_OUTSIDER.match(before) and not re.search(r"\b(?:be|get)\b", match[0]):
        return False
    return bool(times(clause)) or not (_CONDITION_FIRST.match(clause) or _CONDITION_AFTER.search(after))


def _indirect_match(clause: str) -> Optional["re.Match"]:
    match = _INDIRECT.search(clause) or _IF_OURS.search(clause)
    if match:
        return match
    match = _YOU_HAVE.search(clause)
    if match and (times(clause) or re.search(_DELIVERABLE, clause[match.end():], re.IGNORECASE)):
        return match
    match = _NAMED.search(clause)
    if match and not _NOT_A_NAME.search(match["who"]) and not _NOT_A_PERSON.search(match["who"]):
        return match
    match = _FOR_YOU.search(clause)
    if match and not _NOT_A_PERSON.search(match["who"]):
        return match
    match = _STAYS.search(clause) or (_SCHEDULED.search(clause) if times(clause) else None)
    return match if match and not re.search(rf"\b{_OUTSIDERS}|\b(?:you|weather|traffic|market|prices?)\b", match["who"], re.IGNORECASE) else None


def mentions_promise(text: str) -> bool:
    """Any promise wording at all, whatever surrounds it. For text that should not contain one in the first place."""
    return bool(DIRECT.search(text) or ABILITY.search(text) and times(text) or _indirect_match(text))


def only_says_possible(text: str) -> bool:
    """True for "we can deliver by Friday", which the user's own "we can" covers; "we will" needs more."""
    return not any(_direct(clause) or _indirect(clause) for clause in clauses(_readable(text)))


def _readable(sentence: str) -> str:
    """Without quoted speech and without phrases that only look like a refusal."""
    # 'Your message says "..."' holds somebody else's words. A reply that merely stands in quotation marks is still the reply.
    around = _QUOTED.sub(" ", sentence)
    return _NO_REFUSAL.sub(" ", around if _SOMEONES_WORDS.search(around) else re.sub(r"[\"“”]", "", sentence)).strip()


def promising(sentence: str) -> str:
    """Only the clauses that promise, with the conditions that belong to them."""
    return ". ".join(clause for clause in clauses(_readable(sentence))
                     if _direct(clause) or _accepts_a_date(clause) or _indirect(clause)) or sentence


def promises(sentence: str) -> List[str]:
    """The parts of one sentence of a reply that commit the user, as they should be checked. Empty when none does.

    One promise and no refusal: the whole sentence, with every date in it. Otherwise each promising clause by
    itself, so that "we cannot do Friday, but we will finish by Monday" is checked for Monday.
    """
    if sentence.endswith("?"):
        return []  # A question asks; it does not promise.
    # Quoted words are someone else's, unless the whole promise is direct ("We will write "paid" on it").
    found = [clause for clause in clauses(_readable(sentence))
             if _direct(clause) or _accepts_a_date(clause) or _indirect(clause)]
    if len(found) == 1 and not DECLINED.search(_NO_REFUSAL.sub(" ", sentence)):
        return [sentence]
    return found
