"""Whether the user's own words authorise a commitment in the reply.

The only evidence is what the user typed or dictated and reviewed: the intention and the instructions,
oldest first. The context ledger, the drafts, the AI's notes and the sender's message are never
evidence, because the AI or a third party wrote them. The browser returns the ledger every turn, so a
"user" label on an entry proves nothing.

Not every sentence the user writes is permission either. Requests, refusals, conditions, guesses,
reassurance, quotations and what other people said or want are read as such. Statements are taken in
order and the latest clear one wins, so a commitment can be withdrawn or replaced.

A reply is covered when the user promised the same act, on the same thing, for the same time, by the same side, under
the same condition, and no more of it. A later refusal that is not understood withdraws the permission. It never gives one.

English word patterns, not understanding. When in doubt the answer is "not authorised", which shows the
user a warning; it never blocks or changes a reply.
"""
import re
from dataclasses import dataclass, replace
from typing import List, Optional, Set, Tuple

from conversation_commitments import only_says_possible, promising
from conversation_instructions import NEGATION, _stem, amounts, directives, sentences, times, tokens, without_times

# Any statement about what will happen, in the first person or not. Used for ledger entries, where a
# reworded promise ("to be completed by Monday") must not be shown as something the user said.
FUTURE = re.compile(
    r"\b(?:will|shall|going to|on track|the plan is to|(?:is|are) to be|(?:is|are) expected to)\b|['’]ll\b"
    r"|^\s*(?:confirm|promise|guarantee|commit to)\b(?!.*\b(?:whether|if|receipt)\b)"
    r".*\b(?:complet\w*|finish\w*|deliver\w*|refund\w*|payment)\b", re.IGNORECASE)

# The user asking for something is not the user promising it.
_REQUEST = re.compile(r"\b(?:request|ask(?:ing)?|extension|(?<!will )(?<!['’]ll )extend|propose|whether|see if|more time)\b", re.IGNORECASE)
# "Reassure them it will all be done on time" says how the reply should feel.
_REASSURE = re.compile(
    r"\b(?:re-?assur\w*|(?:not to|don['’]t|do not|no need to) worry|put (?:them|him|her) at ease"
    r"|calm (?:them|him|her)|set (?:their|his|her) mind)", re.IGNORECASE)
# What someone else said, wants or will do.
OTHERS = re.compile(
    r"\b(?:says|saying|states|stipulates|wants|expects|thinks|believes|assumes|insists|demands|claims|requires|hopes|according to)\b"
    r"|\b(?:they|he|she|you|clients|customers)\s+(?:(?:all|also|still|now|just|really)\s+)?"
    r"(?:want|expect|say|think|believe|assume|insist|demand|claim|require|hope|need|know|will|shall|must|should|would|said|mentioned"
    r"|told|wrote|asked|promised|wanted|expected|are|is|were|was|have|has|had)\b"
    r"|\b(?:they|he|she|you)['’](?:ll|re|ve|d|s)\b"
    r"|\b(?!(?:we|i|and|have|has|already)\b)\w+\s+(?:has\s+|have\s+)?(?:already\s+)?(?:promised|told|assured|informed|guaranteed)\s+(?:them|him|her|me|us|the \w+)\b"
    r"|\bthe (?:client|customer|sender|manager|supplier|vendor|agency|team lead)\s+"
    r"(?:will|shall|can|must|should|would|said|told|wrote|asked|promised|wanted|expected|is|was|has)\b"
    r"|(?<!\bi )(?<!\bwe )\b(?:said|wrote|told (?:me|us)|asked (?:me|us))\b", re.IGNORECASE)
# The narrower case of reported speech. "The client will pay on Friday" is the user's own statement about someone
# else; "the client says they will pay" is not the user's statement at all.
REPORTED = re.compile(
    r"\b(?:says|claims|thinks|believes|assumes|insists|wants|expects|asks|demands|hopes|according to)\b"
    r"|\b(?:they|he|she|you|(?:the )?(?:clients?|customers?|sender|manager|supplier))\s+(?:(?:all|also|still|just)\s+)?"
    r"(?:say|said|think|thought|believe|claim|claimed|assume|assumed|want|wanted|expect|expected|ask|asked|told|wrote|insist"
    r"|demand|mentioned)\b|(?<!\bi )(?<!\bwe )\b(?:said|wrote|told (?:me|us)|asked (?:me|us))\b"
    r"|\b(?:i|we)(?:\s+(?:was|were|have been)|['’]ve been)\s+(?:told|informed|advised)\b|\bapparently\b", re.IGNORECASE)
# Bringing a topic up without saying whether it is so: "about the call", "acknowledge the delay", "ask whether...".
_ONLY_MENTIONS = re.compile(
    r"^\W*(?:about|regarding|re|as for|concerning|acknowledge|address|respond|reply|answer|react)\b"
    r"|\b(?:whether|question|asking)\b|^\W*(?:ask|request)\b", re.IGNORECASE)
_NEGATED = re.compile(r"\b(?:not|no|never|none|without|cannot)\b|n['’]t\b", re.IGNORECASE)
# "Ravi will finish it" or "our supplier will deliver" lets the reply say that, and not "we will".
_OTHER_DOER = re.compile(
    r"(?:^\W*|\b(?:that|[Tt]ell (?:them|him|her)|[Ss]ay|[Cc]onfirm|[Aa]dd|[Ll]et (?:them|him|her) know)\s+)"
    r"(?:(?!(?:We|It|I|They|He|She|You|That|This|There|Everything|All|Nobody)\b)(?P<name>[A-Z][a-z]+)"
    r"|(?:[Tt]he|[Yy]our|[Tt]heir|[Oo]ur|[Mm]y)\s+(?:\w+\s+)?(?!team|office|staff|company|side)(?P<role>\w+))(?:\s+(?:will|shall|is going to)|['’]ll)\s+(?!be\b|reach\b|arrive\b|come\b|follow\b|go\b)")
_OUTSIDE_DOER = re.compile(
    r"\bour\s+(?:\w+\s+)?(?P<who>supplier|vendor|contractor|subcontractor|courier|bank|landlord|agency)s?(?:\s+(?:will|shall|can|is|are)\b|['’]ll\b)",
    re.IGNORECASE)
# "The insurance company will cover it", "head office will decide": not the user's side doing it.
_NAMED_OUTSIDER = re.compile(
    r"\b(?:(?:the|their|your|his|her|my)\s+)?(?P<who>insurance company|insurer|bank|landlord|council|court|ministry|government|airline|embassy"
    r"|head office|headquarters|tax office|notary|authorit(?:y|ies))(?:\s+(?:will|shall|is going to)\b|['’]ll\b)", re.IGNORECASE)
_REPORTS_AT_END = re.compile(r"\b(?:say|says|said|wrote|told (?:me|us)|asked|claims?|quote)\s*$", re.IGNORECASE)
# Conditions and guesses. They support a reply that carries a condition or a hedge of its own, and nothing firmer.
_WHEN_SOMETHING = r"(?:(?<!\bis )(?<!\bwas )(?<!['’]s )when|after|as soon as|once)\s+(?:they|he|she|you|we|i|it|the|their|your|his|her)\b"
_CONDITION = re.compile(
    rf"\b(?:if|unless|provided|assuming|depend(?:ing|s)|subject to|as long as|once|in case|pending|only (?:if|with|after|when|once)|on (?:the )?condition|weather permitting"
    rf"|after (?:payment|approval|receipt|delivery|signature)|{_WHEN_SOMETHING})", re.IGNORECASE)
# "They have to pay first.", right after the promise.
_THEY_FIRST = re.compile(r"\b(?:they|he|she|you|the (?:client|customer|sender))\b.*\b(?:first|before (?:that|then))\b"
    r"|\bbut\s+(?:they|he|she|you|the (?:client|customer|sender))\s+(?:have|has|must|needs?)\b", re.IGNORECASE)
QUALIFIED = re.compile(
    rf"{_CONDITION.pattern}|"
    r"\b(?:maybe|perhaps|possibly|probably|might"
    r"|could|hopefully|hope|hoping|think|believe|expect|try|trying|aim|aiming|ideally|for example|for instance|suppose"
    r"|what if|estimate)\b|\be\.g\.|(?<!\bby )(?<!\bin )(?<!\buntil )(?<!\bon )(?<!\d )\bmay\b(?!\s+\d)", re.IGNORECASE)
# What turns a statement into permission: a promise in the user's voice, or telling the reply to make one.
_GRANTS = re.compile(
    r"\b(?:will|shall|going to)\b|['’]ll\b|\b(?:confirm|commit|promise|guarantee|agree|undertake)\b"
    r"|\b(?:we|i)(?:\s+(?:are|am)|['’](?:re|m))\s+\w+ing\b|\b(?:is|are)\s+(?:coming|arriving|on (?:its|the|their) way)\b|\b(?:happy|glad|willing|ready|prepared)\s+to\b"
    r"|^\W*(?:(?:please|also|then|just|and|actually|now|instead)\s+)*(?:offer|accept|approve|refund|reimburse|send|share|schedule"
    r"|book|bring|give|provide|pay|deliver|arrange|waive|credit)\b", re.IGNORECASE)
# The same in the present tense, as people write it: "floor plan goes out tonight", "we pay on the 28th", "if they send a
# photo we refund half". It is a plan for this case only with a day or an hour of its own, or under a condition about
# the people concerned. "Normally we refund within 5 days" and "we refund within 5 days" describe what is usual: a
# reply may repeat them, and may not turn them into "we will refund you within 5 days".
_PLAN_VERB = (r"(?:pay|deliver|refund|send|ship|upload|post|mail|email|call|reply|respond|meet|sign|collect|return|finish|complete|release"
              r"|publish|launch|start|begin|fix|repair|replace|install|share|provide|submit|transfer|reimburse|credit|give|bring|visit|cover"
              r"|book|close|open|leave|arrive|come|go|cancel|hold|translate|print|test|review|prepare|deploy|order|issue|attend|join|present"
              r"|check|update|move|deliver|dispatch|forward|pick up|drop off)")
_WEEKDAY = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?"
_PRESENT_PLAN = re.compile(
    rf"\b(?:we|i)\s+(?:(?:also|then|still|now|both)\s+)?(?P<verb>{_PLAN_VERB})\b(?!\s+(?:to|that|whether)\b)"
    r"|\b(?P<verb2>go(?:es)?(?=\s+(?:out|up|live)\b)|ships|arrives|follows|leaves|lands|launches|reopens|(?<=\bit )ship|(?<=\bthey )ship)\b"
    r"|\b(?:is|are)\s+(?:(?:still|now|also)\s+)?(?P<verb3>on|at|due|scheduled|planned|set|booked|fixed)\b", re.IGNORECASE)
_HABIT = re.compile(
    r"\b(?:normally|usually|typically|generally|always|often|sometimes|mostly|as a rule|in general|by default|policy|standard practice|tend to"
    r"|every|each|whenever|customers|clients|people|anyone|everyone|guests|members|users|(?:mon|tues|wednes|thurs|fri|satur|sun)days)\b"
    # "we review applications on the 5th", "we pay suppliers on the 28th": what is done with such things in general
    rf"|\b(?:we|i)\s+{_PLAN_VERB}\s+(?!us\b|this\b|its\b)[a-z]+s\b(?!\s+(?:of|for|to)\s+(?:the|this|that|your|their)\b)"
    # "we ship Monday to Friday", "we deliver on Monday and Thursday", "we pay all invoices on the 28th": a timetable
    rf"|\b{_WEEKDAY}\b\s*(?:to|through|thru|till|until|[-–—]|and|or|,)\s*(?:on\s+)?{_WEEKDAY}\b"
    r"|\ball\s+(?!the\b|of\b|our\b|your\b|these\b|those\b|\d|two\b|three\b|four\b|five\b)[a-z]+s\b", re.IGNORECASE)
# A guess or something past is no plan: "we ship on Friday, I think", "the launch was planned for March 3".
_NO_PLAN = re.compile(
    r"\b(?:maybe|perhaps|possibly|probably|might|hopefully|hope|hoping|think|believe|expect|guess|suppose|should|ideally|try|trying|aim"
    r"|not sure|unsure|likely|was|were|had|used to|yesterday|last (?:week|month|year|time)"
    # a reservation ("tentatively", "in principle", "depending on cash flow"), a choice ("tonight or tomorrow"), and the
    # user's own "no it doesn't" in the same breath
    r"|tentative(?:ly)?|provisional(?:ly)?|in principle|in theory|supposedly|reportedly|apparently|presumably|roughly|approximately"
    r"|more or less|give or take|depending|depends|fingers crossed|touch wood|with luck|as far as (?:i|we) know|at the earliest|if all goes well"
    r"|or|either|no,? (?:it|we|they|that|he|she) (?:does|do|is|are|will|did|wo)(?:n['’]?t| not))\b", re.IGNORECASE)
_A_CHOICE = re.compile(r"\b(?:or|either)\b", re.IGNORECASE)
_ONE_OFF = re.compile(r"\b(?:they|he|she|you|them|him|her|this|that|the)\b", re.IGNORECASE)


def _own_day(found) -> set:
    """Dates that name a day or an hour. "Within 5 days" is how long something usually takes."""
    return {when for when in found if not re.match(r"(?:with)?in\b", when)}


# Whose plan it is. "The supplier ships on Monday" and "their invoice goes out on Monday" are about somebody else.
_SOMEONE_ELSES = re.compile(
    r"\b(?:their|his|her|your)\s+\w+|\b(?:supplier|vendor|courier|client|customer|bank|landlord|agency|contractor|carrier|manufacturer|printer"
    r"|notary|insurer|sender|tenant|buyer|seller|competitor|partner|they|he|she)s?\b", re.IGNORECASE)


# "Refunds go out on Friday": a kind of thing, not this one. "The refunds go out on Friday" is this case.
_THIS_ONE = re.compile(r"\b(?:the|this|that|these|those|both|it|they|\d+)\b", re.IGNORECASE)
# A "no" of the user in another sentence than the plan: "do not commit to a date", "don't put a day on it", "they must
# not know when it leaves". Which of these is about the plan is not for word rules to decide, so each of them switches
# the reading of the present tense off, and the reply gets the warning it got before this rule existed. (One search per
# sentence, without a wildcard: the first version of this rule took 17 s on 8,000 characters without a full stop.)
_NO_COMMITMENT = re.compile(
    r"\b(?:not|never|nothing|nobody|avoid\w*|refrain\w*|without|hold off|stop|no(?!\s+(?:problem|worries|need|idea|doubt|rush|later))\b)\b|n['’]t\b",
    re.IGNORECASE)
# A label or a quotation mark in front: "John: the order ships on Monday", "Their email: ...", "> The order ships ...".
_LABELLED = re.compile(r":(?!\d)|^\W*[>|#*]")
# Words of the user after the plan that may be about it, and that nothing here understands: "ignore the shipping date",
# "it slipped a week". What is not understood withdraws the permission. It never gives one.
_ABOUT_IT_AGAIN = re.compile(
    r"\b(?:ignore|forget|scratch|disregard|slipp\w*|postpon\w*|moved?|chang\w*|cancel\w*|no longer|not any ?more|wrong|mistake|instead|rather)\b",
    re.IGNORECASE)
# "Them: the order ships on Monday" is the other side's line, pasted in.
_THEIR_LINE = re.compile(r"^\W*(?:them|they|he|she|him|her|client|customer|sender|supplier|vendor|buyer|seller|landlord|tenant)\s*:", re.IGNORECASE)
# Who does it, where the present tense names somebody: "Ravi ships the order on Monday", "the lawyer's letter goes out
# on Monday". The reply may say that it happens, and may not say "we will".
_PRESENT_DOER = re.compile(
    rf"^\W*(?:(?:the|my|our|your|their|his|her|an?)\s+)?(?:[\w-]+\s+){{0,2}}?(?P<who>[\w-]+)\s+(?:{_PLAN_VERB})(?:e?s)\s+"
    r"(?:the|a|an|your|our|my|their|his|her|this|that|these|those|all|both|\d+)\b", re.IGNORECASE)
_POSSESSOR = re.compile(r"\b(?P<who>[\w-]+)['’]s\s+(?:[\w-]+\s+){0,2}?[\w-]+\s*$", re.IGNORECASE)
_NO_DOER = frozenset("it this that which who everything nothing team office staff company side today tonight tomorrow week month year "
                     "monday tuesday wednesday thursday friday saturday sunday morning evening".split())
_NO_TIME_OWNER = frozenset("today tonight tomorrow week month year monday tuesday wednesday thursday friday saturday sunday morning evening it".split())
_FIRST_PERSON = re.compile(r"\b(?:we|i|our|my|us|me)\b", re.IGNORECASE)


def _present_doer(clause: str) -> str:
    """Somebody else who does what a plan in the present tense says, or ""."""
    match = _PRESENT_DOER.search(clause)
    if not match:
        verb = next((found for found in _PRESENT_PLAN.finditer(clause) if found["verb2"]), None)
        match = _POSSESSOR.search(clause[:verb.start()]) if verb else None
        return match["who"].lower() if match and match["who"].lower() not in _NO_TIME_OWNER else ""
    who = match["who"].lower()
    return "" if who in _NO_DOER else who


def _plans(clause: str, for_this_case: bool) -> bool:
    """`for_this_case` is asked once for the sentence (_for_this_case), the verb for each of its clauses."""
    if not for_this_case:
        return False
    # "We pay on the 28th" is the user's own plan. A thing that "goes out" is theirs unless it is somebody else's, and
    # only if it is this thing ("the refund goes out"), not a kind of thing ("refunds go out").
    return any(match["verb"] or (not _SOMEONE_ELSES.search(clause[:match.start()]) or bool(_POSSESSOR.search(clause[:match.start()])))
               and (not (match["verb2"] or "").lower() == "go" or bool(_THIS_ONE.search(clause[:match.start()])))
               for match in _PRESENT_PLAN.finditer(clause))


def _for_this_case(sentence: str, condition: str) -> bool:
    if _HABIT.search(sentence) or _NO_PLAN.search(sentence) or _THEIR_LINE.match(sentence) or _LABELLED.search(sentence):
        return False
    return bool(_own_day(times(sentence))) or bool(condition) and bool(_ONE_OFF.search(condition))


# "I have to ask my manager" says what the user is going to do. With a date it is an obligation, not a promise:
# "we need to finish by Friday" does not authorise "we will finish by Friday".
_INTENDS = re.compile(r"\b(?:we|i)\s+(?:still\s+|also\s+)?(?:need|have)\s+to\b", re.IGNORECASE)
_PLEDGE = re.compile(r"\b(?:commit\w*|promis\w*|guarantee\w*|confirm\w*|agree\w*|pledge\w*|offer\w*)\b", re.IGNORECASE)
# A refusal without "not", or without its apostrophe: "I doubt we will", "it will be impossible", "dont say".
_DOUBTS = re.compile(
    r"\b(?:unable|impossible|unlikely|a long shot|(?<!no )(?<!without )doubt\w*|not sure|(?:hard|difficult) to|struggl\w+|fail to|tight|tough|a stretch|optimistic|broken|unavailable|sold out|against|nobody|no one|(?:was|were) going to|postponed|delayed|cancell?ed|called off"
    r"|(?:are|is|was|were|wo|ca|do|does|did|have|has|could|would|should)n['’]?t)\b|\bmiss(?:ed)?\s+(?:the|this|that|our|your)\b", re.IGNORECASE)
_NO_DOUBT = re.compile(r"\b(?:no doubt|without (?:a |any )?doubt|no problem|not a problem|no worries)\b", re.IGNORECASE)
_ASKS_THE_ASSISTANT = re.compile(r"^\W*(?:please\s+)?(?:can|could|would|will) you\s+(?:please\s+|also\s+)?", re.IGNORECASE)
# "Scratch that", "hold off on that", "do not say that", "take out the date": about what the user said before.
_TAKES_IT_BACK = re.compile(
    r"\b(?:scratch|cancel|forget|undo|withdraw|retract|drop|scrap) (?:that|it|this)\b|\bhold (?:off|on)\b|\bnever ?mind\b|\bchanged my mind\b|\bforget what i\b|\bignore (?:that|what i)\b|\bleave (?:that|it) out\b"
    r"|\btake (?:that|it|this) (?:back|out)\b|\b(?:do not|don['’]?t) (?:say|promise|commit to|confirm|include|mention|send|do) (?:that|it|this)\b"
    r"|\b(?:that|it|this)(?:['’]s| is) (?:not|no longer) (?:possible|happening|true|right|correct|going to)|\b(?:that|this)(?:['’]s| is| was) (?:wrong|impossible|off)\b"
    r"|\b(?:take out|remove|drop|delete|leave out) (?:the|that|any|our|my) (?:\w+ )?(?:date|deadline|commitment|promise)\b"
    # "we can no longer honour that", "that offer is off the table"
    r"|\bno longer (?:honou?r|keep|hold|offer|do|stand by|guarantee|promise|manage) (?:that|it|this)\b"
    r"|\b(?:that|this|it|(?:that|this|the|our) (?:offer|deal|promise|commitment|plan|quote))(?:['’]s| is| are)? (?:now )?off the table\b"
    r"|\b(?:that|it|this) (?:no longer|doesn['’]t|does not|won['’]t|will not) (?:stands?|holds?|appl(?:y|ies)|works?)\b", re.IGNORECASE)
# "Leave Thursday out of it", "take Thursday out": the date is no longer promised. What was promised without it still is.
_DATE_OUT = re.compile(r"^\W*(?:(?:please|actually|ok|okay|so)\W+)*(?:leave|take|keep|drop|skip|remove|forget|scrap|scratch)\b[^.]*\bout\b"
                       r"|^\W*(?:(?:please|actually|ok|okay|so)\W+)*(?:drop|skip|remove|forget|scrap|scratch)\b", re.IGNORECASE)
_WITHDRAWS = re.compile(
    r"\b(?:cancel|withdraw|retract|revoke|take back|scrap|forget|drop|remove|undo|no longer|rather not|instead of|rather than|off the table)\b",
    re.IGNORECASE)
# "They will receive the data on Monday" is what the user promises them, unless it is what they think or said.
_THEY_RECEIVE = re.compile(
    r"\b(?:they|he|she|you|the (?:client|customer|sender))(?:\s+will|['’]ll)\s+(?:\w+ly\s+|all\s+|then\s+|also\s+)*"
    r"(?:receive|have|get|hear (?:back )?from (?:us|me|our)|be (?:paid|refunded|reimbursed|contacted|notified|informed|updated|sent|given))\b"
    # "She will have the site ready" and "they will get the data to us" are about what they do.
    r"(?!\s+to\b)(?![^,;.]*\b(?:to (?:us|me|our)|ready|(?:sent|paid|done|made|built|\w+(?:ed|en))\s*(?:$|by|on|to|in|at|before|for)\b))", re.IGNORECASE)
# "We can do it by Friday": enough for a reply that says the same, not for "we will".
_OFFERS = re.compile(r"\b(?:we|i)\s+(?:can|could|(?:are|am)\s+able\s+to)\b|\b(?:works|is fine|is ok|is okay) (?:for|with) (?:me|us)\b", re.IGNORECASE)
_EXPECT_IT = re.compile(r"\byou\s+(?:can|may|will)\s+(?:\w+ly\s+)?expect\b", re.IGNORECASE)
_INABILITY = re.compile(r"\b(?:we|i)\s+(?:can['’]t|cannot|can not|won['’]t|will not|do not|don['’]t)\b", re.IGNORECASE)
# "Change Monday to Wednesday", "no, make it Wednesday". What follows is the new date.
_MOVES = re.compile(
    r"\b(?:change|move|push|shift|switch|swap|postpone)\b.*\b(?:to|for|with|until)\b(?P<new>.*)|\b(?:make|let['’]?s (?:say|make)) (?:it|that)\b(?P<new2>.*)"
    r"|\b(?:it|that) should be\b(?P<new3>.*)", re.IGNORECASE | re.DOTALL)
_WHOLE = ("full", "everything", "amount", "rest", "entire", "whole", "total", "balance", "remaining")
_PART = ("half", "part", "partial", "batch", "third", "quarter", "portion", "deposit", "draft", "instalment", "installment", "percent", "fraction")
_REMEDY_WORDS = re.compile(r"\b(?:refund|discount|compensat|reimburs|credit|off\b|waive|rebate|voucher)", re.IGNORECASE)
_TO_THE_READER = re.compile(
    r"\byou(?:\s+will|['’]ll)\s+(?:\w+ly\s+)?(?:receive|have|get|hear|be)\b|\b(?:reach|with) (?:you|them)\b"
    r"|\bbe\s+(?:\w+ly\s+)?(?:delivered|sent|shared|provided)\b|\b(?:send|deliver|share|provide)\b", re.IGNORECASE)

_SAME_ACTION = {
    **dict.fromkeys(("complete", "complet", "completion", "finish", "finalise", "finalis", "finalize", "finaliz", "done", "conclude",
                     "conclud"), "complete"),
    "sent": "send", "paid": "pay", "payment": "pay", "given": "give", "gave": "give", "made": "make", "brought": "bring", "kept": "keep",
    "held": "hold", "met": "meet", "built": "build", "bought": "buy", "sold": "sell", "written": "write", "taken": "take", "shown": "show",
    "told": "tell", "lent": "lend", "led": "lead", "left": "leave", "driven": "drive", "drawn": "draw", "spoken": "speak", "chosen": "choose",
    "begun": "begin", "taught": "teach", "found": "find", "spent": "spend", "thrown": "throw", "hung": "hang", "laid": "lay",
    "goes": "go", "went": "go", "gone": "go",
}


def _action_words(text: str) -> Set[str]:
    """Content words with the forms of one verb brought together: "process" and "processed", "share" and "shared"."""
    return {same_word(word) for word in tokens(text)}


def same_word(word: str) -> str:
    word = _SAME_ACTION.get(word, word)
    return word if word.isdigit() else re.sub(r"([a-z])\1$", r"\1", word.rstrip("e"))


# Words that name the act of committing, not what is committed to.
_PLEDGE_WORDS = frozenset(_action_words(
    "want commit committed committing commitment confirm confirmed promise promised guarantee guaranteed agree agreed pledge "
    "anything any deadline date timeline time yet fine okay actually instead now firm specific new longer cancel withdraw "
    "retract revoke forget drop remove rather something"))

# Verbs that promise the same thing in other words. Any other verb stands for itself.
_ACTS = {same_word(word): group for group, words in {
    "finish": "complete finish completed done ready conclude finalise finalize wrap place",
    "give": "send deliver share provide give receive get have reach ship forward email mail post arrive come coming arriving bring submit "
            "transfer upload hand with way inbox account follow follows go dispatch",
    "pay": "pay payment settle clear",
    "refund": "refund reimburse credit compensate",
    "talk": "call contact update inform notify tell respond reply answer ring phone message hear know back touch let talk speak",
    "attend": "attend join visit present there meet",
    "fix": "fix repair resolve correct",
    "handle": "handle sort arrange care",
    "keep": "keep hold reserve save",
    "ask": "ask check find enquire inquire",
}.items() for word in words.split()}
# These carry no meaning of their own: "the payment will be made", "we will give you a discount", "the repair will be done".
_NO_BESIDE: dict = {}


def _no_beside_the_plan(sentence: str, clause: str) -> bool:
    """A "no" in the plan's own sentence that is not part of the plan: "don't promise them anything, but we pay on the
    28th". Not "..., not Tuesday", which only names the day it is not."""
    key = (sentence, clause)
    if key not in _NO_BESIDE:
        if len(_NO_BESIDE) >= 512:
            _NO_BESIDE.clear()
        _NO_BESIDE[key] = any(part != clause and _NO_COMMITMENT.search(part) and not (len(part.split()) <= 3 and times(part))
                              for part, _ in _clauses(sentence))
    return _NO_BESIDE[key]


_SENTENCE_WORDS: dict = {}


def _sentence_words(sentence: str) -> Set[str]:
    """_action_words() of one sentence of the user, read once: it is compared with every sentence of a reply."""
    if sentence not in _SENTENCE_WORDS:
        if len(_SENTENCE_WORDS) >= 512:
            _SENTENCE_WORDS.clear()
        _SENTENCE_WORDS[sentence] = _action_words(sentence)
    return _SENTENCE_WORDS[sentence]


_ONLY_CONFIRMS = frozenset(_action_words("confirm pleased happy glad let know inform note kindly planned scheduled"))
# Sending is not arriving: "the order ships on Monday" does not say when it is there.
def _forms(words: str) -> frozenset:
    """The words as the reply's words and as its verbs are kept (some of them are left out of the content words)."""
    return frozenset(same_word(word) for word in words.split()) | frozenset(same_word(_stem(word)) for word in words.split())


_LEAVES = _forms("ship ships shipped dispatch dispatches post posts mail mails")
_ARRIVES = _forms("receive receives arrive arrives reach reaches get have account inbox with deliver delivers bring hands land")
# "Floor plan goes out tonight" says when it is sent, not when the recipient has it (the owner's policy of 20 Dec 2026).
# The frozen Stage 0 case S0-07-04 expects "you will have the floor plan tonight" to pass; it is kept as it is and is
# an open expected failure again (see backend/tests/test_policy_sending_is_not_arriving.py).
_GOES_OUT = _forms("go goes")
_CONTRACTED = re.compile(r"['’][a-z]+$")   # "you'll", "we're" as the words are kept ("you'l"); not "everybody's" ("everybody'")
_FRAGMENTS: dict = {}


def _said_after_it(sentence: str, clause: str) -> Set[str]:
    """Words of a short remark after the plan in the same sentence: "..., unconfirmed", "..., I think". Its dates
    aside ("..., not Tuesday" is about another day)."""
    key = (sentence, clause)
    if key not in _FRAGMENTS:
        if len(_FRAGMENTS) >= 512:
            _FRAGMENTS.clear()
        found, after = set(), False
        for part, _ in _clauses(sentence):
            if after and len(part.split()) <= 3:
                found |= _action_words(part) - _action_words(" ".join(times(part)))
            after = after or part == clause
        _FRAGMENTS[key] = found
    return _FRAGMENTS[key]   # "Confirm the floor plan will go out tonight": the ledger's wording
def _closing_remark(sentence: str) -> Set[str]:
    """The words of a remark of at most three words that ends the user's sentence after a comma: "..., God willing",
    "..., in principle", "..., hopefully". Its dates aside ("..., not Friday" names the day it is not)."""
    key = (sentence, "", "remark")
    if key not in _FRAGMENTS:
        if len(_FRAGMENTS) >= 512:
            _FRAGMENTS.clear()
        _, comma, remark = sentence.rstrip(" .!").rpartition(",")
        short = bool(comma) and 0 < len(remark.split()) <= 3
        _FRAGMENTS[key] = _action_words(remark) - _action_words(" ".join(times(remark))) if short else set()
    return _FRAGMENTS[key]


_SAME_ACT_ANY_WORD = frozenset({"give", "pay"})   # "goes out" and "send", "pay" and "payment". Not "meet" and "visit".
_LIGHT = frozenset(same_word(word) for word in "make do process issue offer give carry have get complete finish done".split())
_NAME = re.compile(r"(?<=[\w,] )[A-Z][a-z]+\b")
_ACT_NOUNS = frozenset(same_word(word) for word in "pay payment refund repair call discount".split())
_VERB_AFTER = re.compile(
    r"(?:\b(?:will|shall|can|able to|going to|want to|(?:promise|offer|commit|agree|happy|glad|ready|prepared|undertake|have|need)(?:\s+(?:them|him|her))?\s+to)\b|['’]ll\b)"
    r"(?:[\s,]+(?:\w+ly|also|all|still|then|now|soon|be|you|it|in|on|your|its|their|the|a|not|never)\b,?)*\s+(?P<verb>[a-z]+)", re.IGNORECASE)
_VERB_ONGOING = re.compile(r"\b(?:is|are|am|['’](?:s|re|m))\s+(?:on (?:its|their) )?(?P<verb>\w+ing|way)\b", re.IGNORECASE)
_VERB_FIRST = re.compile(
    r"^\W*(?:(?:please|also|then|just|and|but|actually|now|instead|so|ok|okay|yes|no)\W+)*(?P<verb>[a-z]+)", re.IGNORECASE)

# Words that stand for any thing, or for the people. They do not say what a commitment is about.
_NO_OBJECT = frozenset(_action_words(
    "full fully final signed remaining rest everything work job task thing available "
    "them they him her team colleague client customer sender someone also soon shortly today tomorrow possible able latest expect "
    "offer amount account inbox hands place way morning afternoon evening time day week first need")) | frozenset(_ACTS) | _LIGHT
# "Say Monday instead", "sorry, I meant Thursday", "it may slip to Wednesday": only the date is new.
_DATE_TALK = frozenset(_action_words(
    "say use instead sorry meant mean better best postpone slip correction make change move push shift switch swap let rather work works "
    "now actually moved bring forward earlier later sooner may might could possible fine okay good date deadline one realistic would likely")) | _PLEDGE_WORDS

_ALL_OF_IT = frozenset(_action_words(" ".join(_WHOLE)))
# "Yes, Friday works for me": names the day and nothing else.
_JUST_YES = frozenset(_action_words("yes yep yeah ok okay sure fine good works work suits suit"))
_VAGUE = frozenset(_action_words("that this any more longer anymore sure mind what said all hold please let matter reflection second thought thoughts turns out decided broken unavailable impossible unlikely against tight tough sold"))
_SOME_OF_IT = frozenset(_action_words(" ".join(_PART)))


def _verbs(text: str, first: bool = False) -> Set[str]:
    """What is promised to happen: the verb after "will", an ongoing one, or the one an instruction opens with."""
    found = [match["verb"] for pattern in (_VERB_AFTER, _VERB_ONGOING) for match in pattern.finditer(text) if not times(match["verb"])]
    if not found:
        # "the floor plan goes out tonight", "we pay on the 28th"
        found = [verb for match in _PRESENT_PLAN.finditer(text) for verb in [match["verb"] or match["verb2"]] if verb]
    if not found and first:
        found = [match["verb"] for match in [_VERB_FIRST.match(text)] if match]
    return {same_word(_stem(word)) for word in map(str.lower, found)}


def _acts(verbs: Set[str], words: Set[str]) -> Set[str]:
    """The kinds of act, with the noun in place of a verb that says nothing ("the payment will be made")."""
    acts = {_ACTS.get(verb, verb) for verb in verbs}
    if same_word("come") in verbs:
        acts.add("attend")
    if same_word("have") in verbs and "ready" in words:
        acts.add("finish")  # "we'll have the samples ready"
    if verbs & _LIGHT or "give" in acts:
        acts |= {_ACTS.get(word, word) for word in words if word in _ACT_NOUNS}
    return acts


def _objects(words: Set[str], verbs: Set[str]) -> Set[str]:
    """What the act is done to. "Payment" is a thing too, unless it is the verb."""
    return {word for word in words - _NO_OBJECT - _PLEDGE_WORDS | words & _ACT_NOUNS if word not in verbs and not word.isdigit()}


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", re.sub(r"['’]ll\b", " will", text.lower())))

# A clause that does not start a statement of its own continues the one before it, with its "not",
# "they said" or "if": "do not say we will finish and deliver by Monday".
_OWN_START = re.compile(
    r"^(?:(?:please|then|also|actually|instead|just|now|so|ok|okay)\s+)*"
    r"(?:we|i|you|it|they|he|she|there|our|my|the|confirm|commit|promise|guarantee|agree|say|tell|add|state|mention|include|let"
    r"|ask|request|propose|make|keep|do|don['’]t|offer|send|share|thank|apologi[sz]e|explain|give)\b|^(?:we|i)['’]", re.IGNORECASE)
_QUOTED = re.compile(r"[\"“](?P<text>[^\"“”]{3,}?)[\"”]")
_TOLD_TO_SAY = re.compile(
    r"\b(?:say|add|write|include|reply|reply with|use|put|state|mention|tell (?:them|him|her))\b[^.!?\"“”]{0,30}$", re.IGNORECASE)


@dataclass(frozen=True)
class Said:
    """One instruction. `may_authorise` is False for text that cannot give permission: an instruction that
    came from an AI suggestion, or an intention whose later corrections can no longer be seen. Such text can
    still withhold permission. `by_user` is False when the AI wrote it or part of it."""
    text: str
    may_authorise: bool = True
    by_user: bool = True


@dataclass(frozen=True)
class Statement:
    text: str
    sentence: str
    raw: frozenset
    words: frozenset
    subject: frozenset
    times: frozenset
    condition_times: frozenset
    refuses: bool
    requests: bool
    reassures: bool
    others: bool
    qualified: bool
    moves: bool
    grants: bool
    offers: bool
    pledges: bool
    by_user: bool
    asserts: bool
    gives_them: bool        # what the recipient will get
    doer: str               # an outside party that will do it, or ""
    takes_back: bool
    condition: str
    amounts: frozenset      # in the whole sentence: "75 chairs and 10 tables"
    verbs: frozenset
    plain: str              # the whole sentence, for comparing it word by word
    sentence_objects: frozenset
    sentence_verbs: frozenset
    named: bool             # the sentence holds a name
    they_first: bool
    own: bool               # may give permission (not text from an AI suggestion)
    style: bool             # about how the reply reads, or what it leaves out
    # What the user tied the promise to, read once for the sentence: a fee, an amount that is taken off, "both".
    for_a_fee: bool = False
    taken_off: frozenset = frozenset()
    several: bool = False
    omits: bool = False     # "leave out the raw tables": names a thing that is not to be part of it
    plan: bool = False      # permission read from the present tense only ("it goes out tonight"), matched more strictly


_IF = (r"(?:if|unless|once|provided|assuming|as long as|as soon as|subject to|pending|in case|only (?:if|with|after|when|once)"
       rf"|on (?:the )?condition|weather permitting|after (?:payment|approval|receipt|delivery|signature)|{_WHEN_SOMETHING})")


# Where the statement starts that a condition without a comma belongs to: "if they send a photo we refund half".
# At least two words have to stand between "if" and that "we": in "if we get the parts we will fix it" the first
# "we" is the condition's own.
_THEN_WE = re.compile(r"(?:\S+\s+){2,}?(?P<rest>(?:then\s+)?(?:we|i)(?:['’](?:ll|d|re|m)\b|\s+\S).*)$", re.IGNORECASE | re.DOTALL)


def _split_condition(text: str) -> Tuple[str, str]:
    """(what is promised, the condition), so that a date in the condition is not taken for the date of the promise."""
    first = re.match(rf"\W*{_IF}\b[^,]*,\s*(?P<rest>\S.*)$", text, re.IGNORECASE | re.DOTALL)
    if first:
        return first["rest"], text[:first.start("rest")]
    later = re.search(rf"\b{_IF}\b", text, re.IGNORECASE)
    if not later:
        return text, ""
    before, after = text[:later.start()], text[later.end():]
    follows = _THEN_WE.match(after.lstrip()) if "," not in after else None
    if follows:
        rest = follows["rest"]
        return f"{before} {rest}".strip(), text[later.start():len(text) - len(rest)]
    return (before, text[later.start():]) if later.start() > 3 else (text, "")


def _doer(clause: str) -> str:
    match = _OTHER_DOER.search(clause)
    if match:
        return (match["name"] or match["role"]).lower()
    match = _OUTSIDE_DOER.search(clause) or _NAMED_OUTSIDER.search(clause)
    return match["who"].lower() if match else ""


def _without_quotations(text: str) -> str:
    """Drop quoted speech, except words the user tells the reply to say."""
    def keep(match):
        before = text[:match.start()]
        return f" {match['text']} " if _TOLD_TO_SAY.search(before) and not OTHERS.search(before[-60:]) else " "
    return _QUOTED.sub(keep, text)


_NAMES_A_THING = re.compile(
    r"^(?:(?:the|a|an|my|our|your|their|his|her|its|this|that|these|those|both|all|some|any|another|\d+)\b|[A-Z][a-z]+\b)")
_HAS_A_VERB = re.compile(
    r"\b(?:will|shall|can|could|would|should|may|might|must|is|are|was|were|am|has|have|had|do|does|did|needs?|goes|go|\w+n['’]t)\b|['’](?:ll|re|ve|m|s|d)\b",
    re.IGNORECASE)


def _clauses(sentence: str) -> List[Tuple[str, bool]]:
    """The sentence cut into statements, each with whether it only names a second thing for the statement before it:
    "send the price list AND THE CONTRACT TODAY". Such a part has no verb of its own and no figure."""
    found: List[Tuple[str, bool]] = []
    joined = ""
    for index, part in enumerate(re.split(r"([,;:](?!\d)|\s+(?:and|but|then)\s+)", sentence)):
        if index % 2:
            joined = part
            continue
        clause = part.strip()
        if not clause:
            continue
        second_thing = bool(found) and joined.strip().lower() == "and" and bool(_NAMES_A_THING.match(clause)) \
            and not _HAS_A_VERB.search(clause) and not _PRESENT_PLAN.search(clause) and not amounts(without_times(clause))
        found.append((clause, second_thing))
    return found


def _statements(said: Said) -> List[Statement]:
    found = []
    for sentence in sentences(_without_quotations(said.text)):
        # "Can you say we will finish by Friday?" asks the assistant to say it.
        told = _ASKS_THE_ASSISTANT.sub("", sentence) if said.may_authorise else sentence
        asks = told == sentence and bool(sentence.endswith("?") or re.match(r"\W*(?:can|could|should|may|shall|would|do) (?:we|i)\b", sentence, re.IGNORECASE))
        sentence = _NO_DOUBT.sub(" ", told)
        reassures = bool(_REASSURE.search(sentence))
        conditional = bool(re.match(r"\W*(?:if|unless|once|as soon as|as long as|when|after|subject to|pending|in case|assuming|provided|suppose|for example|for instance|maybe|perhaps|hopefully|ideally)\b", sentence, re.IGNORECASE))
        condition = _split_condition(sentence)[1]
        condition_times = frozenset(times(condition))
        figures = amounts(without_times(sentence))
        meant = directives(sentence)
        style = bool(meant) and all(d.kind in ("length", "tone", "format") or d.value.startswith("mention|") for d in meant)
        plain, sentence_verbs = _plain(sentence), frozenset(_verbs(sentence))
        sentence_objects = frozenset(_objects(_action_words(sentence), set()))
        named, they_first = bool(_NAME.search(without_times(sentence))), bool(_THEY_FIRST.search(sentence))
        for_this_case = _for_this_case(sentence, condition)
        deducted = _TAKEN_OFF.search(sentence)
        limits = dict(for_a_fee=bool(_FOR_A_FEE.search(sentence)), several=bool(_SEVERAL.search(sentence)),
                      taken_off=frozenset(amounts(deducted["amount"])) if deducted else frozenset())
        previous: Optional[Statement] = None
        reported = False
        for clause, second_thing in _clauses(sentence):
            when = frozenset(times(_split_condition(clause)[0]))
            continues = previous is not None and not _OWN_START.match(clause)
            # "tell them not to worry" refuses nothing.
            comforts = reassures and not when and not _PLEDGE.search(clause) and not _INABILITY.search(clause)
            intends = bool(_INTENDS.search(clause)) and not when
            words = frozenset(_action_words(clause))
            gives = bool(_THEY_RECEIVE.search(clause)) and not REPORTED.search(clause)
            plan = _plans(clause, for_this_case) and not intends and not _GRANTS.search(clause)
            statement = Statement(
                text=clause, sentence=sentence, raw=frozenset(tokens(clause)), words=words, times=when,
                condition_times=condition_times, condition=condition,
                plain=plain, sentence_objects=sentence_objects, sentence_verbs=sentence_verbs, named=named, they_first=they_first,
                amounts=figures, style=style, own=said.may_authorise, omits=said.by_user and bool(_OMITS.match(clause)), **limits,
                plan=plan, verbs=frozenset(_verbs(clause, first=True)), takes_back=said.by_user and bool(_TAKES_IT_BACK.search(clause)),
                gives_them=gives, doer=_doer(clause) or (_present_doer(clause) if plan else ""),
                # What it is about, without the pledge itself, the date and figures.
                subject=frozenset(word for word in words - _PLEDGE_WORDS - _action_words(" ".join(when))
                                  if not word.isdigit() and "'" not in word and "’" not in word),
                refuses=not comforts and (
                    bool(NEGATION.search(clause) or _WITHDRAWS.search(clause) or _DOUBTS.search(clause))
                    or bool(when) and bool(_DATE_OUT.match(clause)) or (continues and previous.refuses)),
                requests=not intends and bool(_REQUEST.search(clause)) or (continues and previous.requests),
                # With the user's own date it is a commitment: "reassure them and say we will finish by Monday".
                reassures=reassures and not when,
                others=bool(OTHERS.search(clause)) and not gives or reported or (continues and previous.others),
                qualified=conditional or bool(QUALIFIED.search(clause)),
                moves=bool(_MOVES.search(clause)),
                grants=said.may_authorise and not asks and bool(
                    intends or _GRANTS.search(clause) or _plans(clause, for_this_case) or (continues and previous.grants)),
                offers=said.may_authorise and not asks and bool(_OFFERS.search(clause) or (continues and previous.offers)),
                pledges=bool(_PLEDGE.search(clause) or _INABILITY.search(clause)),
                by_user=said.by_user,
                asserts=said.by_user and not sentence.endswith("?") and not reported
                and not REPORTED.search(clause) and not _ONLY_MENTIONS.search(clause)
                and not (continues and not previous.asserts),
            )
            reported = bool(_REPORTS_AT_END.search(clause)) and not _TOLD_TO_SAY.search(clause)
            if second_thing and previous is not None and found and found[-1] is previous:
                # The statement before it is about this thing too, on the day named with it. Only what the commitment
                # checks read is widened; the texts, which the fact checks read, stay as they are.
                found[-1] = replace(previous, words=previous.words | words, subject=previous.subject | statement.subject,
                                    raw=previous.raw | statement.raw, times=previous.times | when)
            found.append(statement)
            previous = statement
    return found


_IT_DOES = re.compile(r"^\W*(?:(?:and|but|so|then|actually|ok|okay|yes)\W+)*(?:it|they|that|this|those|these)\b", re.IGNORECASE)
# "Leave out the raw tables", "skip the appendix": the thing is not to be sent, whatever was said before.
_OMITS = re.compile(
    r"^\W*(?:(?:please|actually|ok|okay|so|and|but|also)\W+)*(?:leave out|omit|skip|drop|exclude|take out|cut|without)\b|^\W*(?:(?:please|actually|so)\W+)*leave\b.+\bout\b",
    re.IGNORECASE)
_AND = re.compile(r"\s*,\s*(?:and\s+)?|\s+(?:and|as well as|plus|along with|together with)\s+", re.IGNORECASE)
# After "and": another thing ("the signed lease"), or another act on a thing ("repaint the wall"). Not "let you know".
_ADDS_A_THING = re.compile(
    r"^(?:the|a|an|my|our|your|their|his|her|its|this|that|these|those|both|all|some|any|another|\d+)\b"
    r"|^(?!hope|let|thank|look|wish|trust|appreciate|apologi[sz]e|see|know)[a-z]+\s+(?:you\s+)?(?:the|a|an|your|our|my|their|this|that|another|it|them)\b",
    re.IGNORECASE)
_SEVERAL = re.compile(r"\b(?:both|all (?:the|of|three|four|five|\d+)|every|each of)\b", re.IGNORECASE)
_FOR_A_FEE = re.compile(
    r"\bfor (?:an? |the |our )?(?:[\w-]+ ){0,2}?(?:fee|charge|surcharge)\b|\bat (?:an? )?(?:extra|additional) (?:cost|charge)\b"
    r"|\b(?:extra|additional) (?:fee|charge|cost)\b", re.IGNORECASE)
_FEE_WORD = re.compile(r"\b(?:fees?|charges?|surcharge|cost|costs|price(?!\s+list\b)|paid|pay|payable)\b", re.IGNORECASE)
# "There is no fee", "free of charge", "you do not need to pay anything", "we will waive the fee". Not "no worries, ...
# for an extra fee" and not "we cannot waive the fee".
_NO_FEE = re.compile(
    r"\b(?:no|without(?:\s+any)?|zero)\s+(?:(?:extra|additional|delivery|further|added)\s+)*(?:fees?|charges?|surcharge|costs?)\b"
    r"|\bfree of charge\b|\bfor free\b|\bat no (?:extra |additional )?(?:cost|charge)\b"
    r"|(?:\bnot\b|n['’]t\b|\bnever\b|\bnothing\b)[^.!?]{0,30}\b(?:pay|paid|charge|charged|cost)\b|\bpay nothing\b"
    r"|\b(?:fees?|charges?|surcharge|costs?)\b[^.!?]{0,25}(?:\b(?:not|no longer|never)\b|n['’]t\b)[^.!?]{0,15}\b(?:apply|applies|charged|added|due|needed|required)\b"
    r"|(?<!cannot )(?<!not )(?<!n't )(?<!n’t )(?<!never )\bwaiv(?:e|es|ed|ing)\b", re.IGNORECASE)


def _names_a_fee(text: str) -> bool:
    """Whether some sentence says that something is to be paid. "There is no fee for parking" and "you do not need to
    pay anything" say the opposite."""
    return any(_FEE_WORD.search(sentence) and not _NO_FEE.search(sentence) for sentence in sentences(text))
_TAKEN_OFF = re.compile(r"\b(?:minus|less|after deducting|net of|with a deduction of)\s+(?P<amount>\S*\d[\d.,]*)", re.IGNORECASE)
_NOT_A_KIND = frozenset("the a an my our your their his her its this that these those both all some any another and or of to for with by on in at".split())


_ONE_OF = re.compile(r"\b(?:one|a single|an?)\s+(?:year|month|week|day|hour|night|unit|item|piece|copy|box|order|person|time)\b", re.IGNORECASE)


def _counts(text: str) -> frozenset:
    """Figures, with "one year" and "a year" as 1: `amounts` leaves "one" out, because "this one" is no figure."""
    return amounts(text) | (frozenset({"1"}) if _ONE_OF.search(text) else frozenset())


_KINDS: dict = {}  # text -> its kinds. One sentence of the user is compared with every sentence of a reply.


def _kinds(text: str) -> dict:
    """For each word, the words that stand right in front of it: the "cleaned" of "the cleaned dataset"."""
    if text in _KINDS:
        return _KINDS[text]
    if len(_KINDS) >= 512:
        _KINDS.clear()
    found: dict = _KINDS.setdefault(text, {})
    words = re.findall(r"[a-z0-9]+(?:['’][a-z]+)?", text.lower())
    for before, word in zip(words, words[1:]):
        if before not in _NOT_A_KIND and not before.isdigit():
            found.setdefault(same_word(_stem(word)), set()).add(same_word(_stem(before)))
    return found


# ---------- A plan in the present tense, restated and nothing else (Stage 7) ----------
#
# The plan note (conversation_studio.PLAN_NOTE) stays the rule: whether a reply promises more than a plan says is not for
# word rules to decide. It is left out in one case only, and that case is decided by what has to be there, not by a list
# of what may not be:
#   the user's sentence is the bare plan and nothing else ("The report goes out on Monday.");
#   the user wrote nothing beside it but an instruction of courtesy or tone ("Make it a bit warmer.");
#   the reply's sentence is that very plan with "will" put in; and
#   the reply holds nothing beside that sentence but a greeting, thanks, an apology for the wait and a sign-off.
# Every word of the user's sentence then stands in the reply's sentence, in the same order, and the reply's sentence
# holds no word beside them but "will", "be", the verb in another form, "we" or "I", and "the" or "your" in front of
# the thing. A doubt, a condition, a second thing, somebody else or a question in the user's words is a character, a
# word or a sentence that these shapes have no place for, and then the note is shown as before.
_PLAIN_TEXT = re.compile(r"[A-Za-z0-9 ]+\.?")
_LEAD_IN = re.compile(r"^(?:please )?(?:(?:tell|let) (?:them|him|her) (?:know )?|say )(?:that )?")
_DETERMINERS = frozenset("the this that these those your our my their his her its a an".split())
_ONE_PLAN_VERB = re.compile(_PLAN_VERB)
# "goes out" is said of the thing; the user's side sends it. "Ships" is said of both.
_OF_THE_THING = {"out": ("go out", "send", "sent"), "up": ("go up", "upload", "uploaded"), "ships": ("ship", "ship", "shipped"),
                 "arrives": ("arrive", "", ""), "follows": ("follow", "", ""), "leaves": ("leave", "", ""), "lands": ("land", "", ""),
                 "launches": ("launch", "", ""), "reopens": ("reopen", "", "")}
# After "ships" a thing may follow ("Ravi ships order 12 on Monday"), and then the words in front are who ships it. "We
# will ship ..." is read from "... ships" only where what follows says when.
_STARTS_A_TIME = frozenset("on at by in before within this next today tonight tomorrow early late".split())
_HOW = r"(?:short|shorter|brief|concise|polite|formal|friendly|friendlier|warm|warmer|professional|casual|kind|kinder)"
# The whole of what else the user may have written: an instruction about courtesy or tone, in one of these shapes. None
# of them has room for "not", "only", a word of time, of doubt or of secrecy, so none can take the plan back or hedge it.
_COURTESY_ASKED = re.compile(
    rf"(?:please )?(?:(?:make|keep) it (?:a (?:little |bit )?(?:bit )?)?(?:more |less |very )?{_HOW}"
    rf"|be (?:more |less |very )?{_HOW}|(?:more |less )?{_HOW}"
    r"|(?:say|tell (?:them|him|her)) (?:sorry|thanks|thank you)|(?:thank|apologi[sz]e to) (?:them|him|her)|apologi[sz]e"
    r"|(?:reply|answer|respond|write) (?:politely|briefly|kindly|formally))(?: please)?")
# And the whole of what else the reply may hold, each in its place: a greeting in front, thanks or an apology for the
# wait, a line that invites questions, and a sign-off at the end. A name is one or two capitalised words, and it stands
# only where a name stands: after the greeting and after the sign-off.
_A_NAME = r"[A-Z][a-z]+(?: [A-Z][a-z]+)?"
_THANKS = (r"(?:[Tt]hank you|[Tt]hanks|[Mm]any thanks)(?: very much)?(?: for (?:your|the) (?:message|email|note|patience|understanding|update|reply"
           r"|question|enquiry|inquiry))?|(?:(?:I am|We are|I['’]m|We['’]re) s|S)orry for the (?:delay|wait|inconvenience)"
           r"|(?:I|We) apologi[sz]e for the (?:delay|wait|inconvenience)")
_CLOSING = r"Please let (?:me|us) know if you have any (?:other |further )?questions|(?:I|We) hope (?:this|that) helps"
_SIGN_OFF = r"(?:Best regards|Kind regards|Warm regards|Regards|Best wishes|Best|Sincerely|Yours sincerely|Thanks|Thank you)"
_AROUND_THE_PLAN = (rf"\s*(?:(?:Hi|Hello|Dear)(?: {_A_NAME})?,?\s+)?(?:(?:{_THANKS})[.!]\s+)*",
                    rf"\s*(?:(?:{_THANKS}|{_CLOSING})[.!]\s*)*(?:{_SIGN_OFF},?(?:\s+{_A_NAME})?[.!]?)?\s*")


def _only_courtesy(text: str) -> bool:
    """Every sentence of what else the user wrote is an instruction of courtesy. Read from the text as it was written."""
    return all(_COURTESY_ASKED.fullmatch(part.strip().lower()) for part in re.split(r"[.!\n]+", text) if part.strip())


_PLAN_SHAPES: dict = {}


def _plain_words(text: str) -> Optional[List[str]]:
    """The words of a sentence that holds letters, figures and spaces only, or None."""
    text = re.sub(r"['’]ll\b", " will", text.strip())
    return text.lower().rstrip(".").split() if _PLAIN_TEXT.fullmatch(text) else None


def _with_your(thing: List[str], may_add: bool = False) -> List[List[str]]:
    """The thing as a reply may name it: "the order" as "your order", and "floor plan" as "the floor plan"."""
    if thing and thing[0] == "the":
        return [thing, ["your"] + thing[1:]]
    if not may_add or not thing or thing[0] in _DETERMINERS:
        return [thing]
    return [thing, ["the"] + thing, ["your"] + thing]


def _plan_shape(sentence: str) -> Optional[tuple]:
    """("we", who, verb, rest) for "We ship the order on Monday", ("thing", thing, forms, rest) for "The report goes out on
    Monday", or None when the sentence is anything else."""
    if sentence in _PLAN_SHAPES:
        return _PLAN_SHAPES[sentence]
    if len(_PLAN_SHAPES) >= 512:
        _PLAN_SHAPES.clear()
    shape, words = None, _plain_words(sentence)
    if words:
        words = _LEAD_IN.sub("", " ".join(words)).split()
        if len(words) >= 3 and words[0] in ("we", "i") and _ONE_PLAN_VERB.fullmatch(words[1]):
            shape = ("we", words[0], words[1], words[2:])
        else:
            for index in range(1, min(len(words), 5)):
                word = words[index]
                if word in ("goes", "go"):
                    word, size = (words[index + 1] if index + 1 < len(words) else ""), 2
                    if word not in ("out", "up"):
                        continue
                elif word in _OF_THE_THING and word not in ("out", "up"):
                    size = 1
                else:
                    continue
                if words[index + size:]:
                    shape = ("thing", words[:index], _OF_THE_THING[word], words[index + size:])
                break
    _PLAN_SHAPES[sentence] = shape
    return shape


def restates(plan_sentence: str, reply_sentence: str) -> bool:
    """Whether the reply's sentence is the user's plan with "will" put in, word for word, and nothing else."""
    shape, reply = _plan_shape(plan_sentence), _plain_words(reply_sentence)
    if not shape or not reply or "will" not in reply:
        return False
    at = reply.index("will")
    before, after = reply[:at], reply[at + 1:]
    if shape[0] == "we":
        _, who, verb, rest = shape
        if before == [who] and after[:1] == [verb]:
            return after[1:] in _with_your(rest)                       # "We will ship your order on Monday."
        # "Your order will be shipped on Monday.": the thing, then what is left of the plan
        return bool(before) and len(after) >= 2 and after[0] == "be" and same_word(_stem(after[1])) == same_word(_stem(verb)) \
            and len(before) < len(rest) and before in _with_your(rest[:len(before)]) and after[2:] == rest[len(before):]
    _, thing, (stays, done_by_us, done), rest = shape
    named = _with_your(thing, may_add=True)
    if before in named and after == stays.split() + rest:
        return True                                                     # "The report will go out on Monday."
    if not done or stays == "ship" and not (rest[0] in _STARTS_A_TIME or times(rest[0])):
        return False
    if before in named:
        return after == ["be", done] + rest                             # "The report will be sent on Monday."
    return before in (["we"], ["i"]) and after[:1] == [done_by_us] and any(after[1:] == name + rest for name in named)  # "We will send the report ..."


# ---------- More than a promise in so many words says (Stage 7) ----------
# After the user's own "we will" the reply may word the same promise in its own way, and that is still so: a rule that
# asked for the user's own words here ("nothing beside the thing they named") flagged a sound live reply and the accepted
# "the signed contract", and was not kept. Four things are more than the user said whatever the wording, and each of
# them only ever adds a warning:
#   a pledge on top of the promise ("we guarantee", "I promise", "rest assured", "without fail") that the user did not make;
#   an earlier day ("before the 28th" after "on the 28th");
#   all of it, where the user spoke of no whole ("the full amount", "everything", "in full");
#   the promise without the remark that ended the user's sentence ("..., God willing"), or one day of a choice of days.
# The words that pledge are the ones conversation_commitments.DIRECT reads as a promise by themselves.
_PLEDGES_MORE = [(re.compile(reply, re.IGNORECASE), re.compile(user, re.IGNORECASE)) for reply, user in
                 ((r"guarant", r"guarant"), (r"promis", r"promis"), (r"assur", r"assur"), (r"\bwithout fail\b", r"\bwithout fail\b"),
                  (r"\byou have (?:my|our) word\b", r"\bword\b"),
                  # "before the 28th" is earlier than "on the 28th". After the user's "by the 28th" it says the same.
                  (r"\bbefore\b", r"\b(?:before|by)\b"))]
_ALL_OF_IT_SAID = frozenset(_action_words("full everything entire whole total"))
_WHOLE_OF = re.compile(r"\b(?:full|entire|whole|total)\s+([a-z]+)", re.IGNORECASE)
_ANY_WHOLE = re.compile(r"\b(?:full\w*|everything|entire\w*|whole|total\w*)\b", re.IGNORECASE)
# Said to be friendly, and no part of what is promised.
_FRIENDLY = _ONLY_CONFIRMS | frozenset(_action_words("gladly happily thanks thank sorry"))


# What the user's words say about one sentence of the reply.
AUTHORISED, REFUSED, REQUESTED, CHANGED, REASSURANCE, UNSUPPORTED = (
    "authorised", "refused", "requested", "changed", "reassurance", "unsupported")


class _Reply:
    """One promising sentence of the reply, and what the user would have had to say for it."""

    def __init__(self, sentence: str, typed_amounts: Set[str], around: Optional[Tuple[bool, frozenset]] = None):
        part = promising(sentence)
        promised, self.condition = _split_condition(sentence)
        self.when, self.condition_times = times(promised), times(self.condition)
        self.words, self.plain = _action_words(sentence), _plain(sentence)
        self.figures = amounts(without_times(part))
        # A refund or a discount has an amount only if the user named one. The sender's "I want 900 back" is a wish.
        self.unnamed_amount = bool(_REMEDY_WORDS.search(part)) and not self.figures <= typed_amounts
        self.hedged = bool(QUALIFIED.search(_EXPECT_IT.sub(" ", part)))  # "you can expect it on Friday" is firm
        self.possible, self.to_the_reader = only_says_possible(sentence), bool(_TO_THE_READER.search(sentence))
        self.verbs = _verbs(part)
        dates = self.date_words = _action_words(" ".join(self.when | self.condition_times))
        self.objects = _objects(self.words - dates, self.verbs)
        self.names = {name.lower() for name in _NAME.findall(part)} - self.when
        self.sentence = sentence
        # The things it names, one by one: "the floor plan and the signed lease" are two, and each needs the user's word.
        pieces = [piece.strip() for piece in _AND.split(promised)]
        verbs = [bool(_HAS_A_VERB.search(piece)) for piece in pieces]
        # A later part with a verb of its own, after a part that had one, is another statement ("..., and the contract is
        # with legal"). In "the payment and the bonus will go out" the two things share one verb.
        self.things = [(piece, things) for index, piece in enumerate(pieces)
                       if index == 0 or _ADDS_A_THING.match(piece) and not (verbs[index] and any(verbs[:index]))
                       for things in [_objects(_action_words(piece) - dates, self.verbs)] if things]
        self.several = bool(_SEVERAL.search(promised))
        # A fee or a deduction may stand in the sentence after the promise: "We will deliver on Sunday. There is an extra fee."
        # (`around` is read once for the whole reply: see Authority.verdict.)
        self.mentions_a_fee, self.all_figures = around or (_names_a_fee(sentence), amounts(sentence))
        self.promised_words, self.promise = _action_words(part), part
        # Filled in by Authority._judge: every word the user wrote, and their text as it stands.
        self.said_words: frozenset = frozenset()
        self.typed = ""

    def repeats(self, s: Statement) -> bool:
        """The user wrote this very sentence."""
        return s.grants and not s.refuses and not s.reassures and bool(self.condition or not s.condition) and (self.hedged or not s.qualified) \
            and len(self.plain.split()) >= 4 and self.plain in s.plain and self._limits_kept(s) \
            and not self._drops_what_qualified_it(s)  # not the sentence without its "for an extra fee", or its "God willing"

    def matches(self, s: Statement) -> bool:
        """The same act, on the same thing, under the same condition, and no larger."""
        if self.unnamed_amount or s.amounts and not self.figures <= s.amounts or not self._condition_kept(s):
            return False
        if not self._limits_kept(s) or not self._each_thing_allowed(s):
            return False
        if s.plan and not self._same_plan(s):
            return False
        if not s.plan and self._more_than_was_said(s):
            return False
        # "Commit to Friday", "we can do Friday": names only the date.
        promised = _verbs(s.text)
        if (s.pledges or self.possible and s.offers) and self.when and s.times and not s.subject - _JUST_YES and promised <= _LIGHT:
            return True
        mine = _objects(set(s.subject), set(s.verbs))
        theirs = self.objects
        acts, asked = _acts(set(s.verbs), set(s.words)), _acts(self.verbs, self.words)
        wider = (self.words & _ALL_OF_IT) - s.words
        # "Finish the interviews" does cover "finish the remaining work".
        if (s.words & _SOME_OF_IT) - self.words or mine and not theirs and wider and not s.words & _ALL_OF_IT and not (asked == {"finish"} and wider <= {"remain", "remaining"}):
            return False
        if s.named and self.names - set(s.plain.split()):
            return False  # the Pune invoice and the Mumbai invoice
        if len(self.verbs) > 1:
            acts |= _acts(set(s.sentence_verbs), set(s.words))
        if acts and asked and not (asked <= acts if len(self.verbs) > 1 else asked & acts):
            return False
        if mine and theirs:
            return bool(mine & theirs)
        if theirs & (s.sentence_objects - s.verbs):
            return True  # "the parcel is on its way and comes tomorrow"
        # One of the two names no thing. Then the verb itself and the date, or two other words, have to agree.
        # "It ships on Monday" is about the thing that was asked about: the verb is enough.
        return len(self.words & s.words) >= 2 or not mine and bool(asked & acts) and (not theirs or bool(_IT_DOES.match(s.text)))

    def _more_than_was_said(self, s: Statement) -> bool:
        """After a promise in so many words: a pledge on top of it, an earlier day, the whole where the user spoke of
        none, or the promise without what qualified it. See the note above _PLEDGES_MORE."""
        if any(more.search(self.promise) and not theirs.search(self.typed) for more, theirs in _PLEDGES_MORE):
            return True
        if self.promised_words & _ALL_OF_IT_SAID and not (self.said_words | s.words) & _ALL_OF_IT and not self._whole_of_what_was_named(s):
            return True   # "the full amount", "everything", "in full", and the user spoke of no whole anywhere
        return self._drops_what_qualified_it(s)

    def _whole_of_what_was_named(self, s: Statement) -> bool:
        """"The full dataset" after "I'll send the dataset": the whole of the very thing the user promised, which the
        cases accepted in Phase 4 read as the same promise. "The full amount" and "in full" after "we will pay" name a
        whole the user did not speak of, and "everything" names none at all: those stay more than was said."""
        whole = _WHOLE_OF.findall(self.promise)
        return bool(whole) and len(whole) == len(_ANY_WHOLE.findall(self.promise)) \
            and all(_action_words(thing) and _action_words(thing) <= s.words for thing in whole)

    def _drops_what_qualified_it(self, s: Statement) -> bool:
        """The user's sentence ends in a short remark that the reply leaves out, or names a choice of days of which the
        reply promises one. Either is part of what the user said: without it the promise is not the same."""
        if _closing_remark(s.sentence) - self.words - _FRIENDLY - _PLEDGE_WORDS:
            return True
        return len(s.times) > 1 and bool(_A_CHOICE.search(s.text)) and not s.times <= self.when | self.condition_times

    def _same_plan(self, s: Statement) -> bool:
        """A plan in the present tense ("we pay on the 28th", "the report goes out tonight") says less than a promise in so
        many words, so it covers less: the same act on the same thing and nothing beside it. "I pay my rent on the 1st" is
        not "we will pay you on the 1st", and "we pay on the 28th" is not "we will pay the outstanding amount"."""
        mine, theirs = _objects(set(s.subject), set(s.verbs)) - {same_word(s.doer)}, self.objects   # the doer is no thing
        acts, asked = _acts(set(s.verbs), set(s.words)), _acts(self.verbs, self.words)
        asked = asked - _LIGHT or asked   # "payment will be made": the act is the payment
        if not (acts and asked and asked <= acts) and not self.plain in s.plain:
            return False
        # Nothing beside it: every word of the reply's sentence is the user's, a word for the same act, or a date they
        # gave. "The full amount", "the signed plan", "to all tenants", "I promise", "without fail" are more than was said.
        if self.plain not in s.plain:
            dates = self.date_words
            said = s.words | _sentence_words(s.sentence)
            beside = {word for word in self.words - said - dates - _LIGHT - _ONLY_CONFIRMS
                      if _ACTS.get(word, word) not in acts & _SAME_ACT_ANY_WORD and not (word in theirs and _IT_DOES.match(s.text))
                      and not _CONTRACTED.search(word)}   # "you'll"
            arriving = (self.words | self.verbs) & _ARRIVES
            if beside or s.verbs & (_LEAVES | _GOES_OUT) and arriving:
                return False
            # And the other way round: every word of the user's plan comes back. "The order hardly ever ships on
            # Monday", "I heard the order ships on Monday" and "..., unconfirmed" say more than "the order will ship on
            # Monday", and what they say more is a doubt. No list of doubts is needed for that.
            theirs_dates = _sentence_words(" ".join(sorted(s.times | s.condition_times)))
            doer = same_word(s.doer)
            left_out = {word for word in (s.words | _said_after_it(s.sentence, s.text)) - self.words - theirs_dates - _LIGHT
                        if word not in s.verbs and _ACTS.get(word, word) not in asked & _SAME_ACT_ANY_WORD
                        and not (doer and word.startswith(doer))}   # "the client's order": whose it is may go
            if left_out:
                return False
        if mine:
            return bool(mine & (theirs | self.words))   # "the fix will ship": the thing may stand where the doer stood
        # The user named no thing. Then the reply names none either ("payment will be made" names the act), or one
        # thing where the user said "it".
        theirs = {thing for thing in theirs if _ACTS.get(thing, thing) not in acts}
        return not theirs or bool(_IT_DOES.match(s.text)) and len(self.things) <= 1

    def _limits_kept(self, s: Statement) -> bool:
        """What the user tied the promise to has to come back with it: a fee, or an amount that is taken off."""
        if s.for_a_fee and not self.mentions_a_fee:
            return False  # "we'll deliver on Sunday for an extra fee" is not "we will deliver on Sunday"
        return not s.taken_off or bool(s.taken_off & self.all_figures)

    def _each_thing_allowed(self, s: Statement) -> bool:
        """Permission for one thing is not permission for another one beside it, for "both", or for a different one of
        the same kind (the raw dataset for the cleaned one)."""
        mine = _objects(set(s.subject), set(s.verbs))
        if not mine:
            return True  # the user named no thing ("commit to Friday"): the other rules decide
        if self.several and not s.several:
            return False
        for piece, things in self.things:
            shared = things & mine
            if not shared:
                if len(self.things) > 1:
                    return False  # a second thing nobody mentioned
                continue
            ours = _kinds(piece)
            if any(ours.get(thing) for thing in shared):
                theirs = _kinds(s.sentence)
                if any(ours.get(thing) and theirs.get(thing) and not ours[thing] & theirs[thing] for thing in shared):
                    return False
        return True

    def _condition_kept(self, s: Statement) -> bool:
        """A condition has to come back as a condition about the same thing, and a guess as a guess."""
        if not s.condition:
            return self.hedged or not s.qualified
        theirs, ours = tokens(s.condition), tokens(self.condition)
        if _counts(s.condition) and not _counts(self.condition) <= _counts(s.condition):
            return False  # "if they sign for two years", "if you sign for one year"
        return bool(self.condition) and (not theirs or any(a.startswith(b[:3]) and b.startswith(a[:3]) for a in theirs for b in ours))


class Authority:
    """The user's statements in order, ready to be asked about sentences of a reply."""

    def __init__(self, said: List[Said]):
        found = [(index, statement) for index, item in enumerate(said) for statement in _statements(item)]
        self.statements = [statement for _, statement in found]
        # Which of the user's texts each statement comes from: "ignore that" is about the text before it.
        self.origins = [index for index, _ in found]
        self._typed_amounts = frozenset().union(*(s.amounts for s in self.statements if s.by_user))
        said_by_user = {s.sentence: s.style for s in self.statements if s.by_user}   # each sentence once, however many clauses
        self._refusing = frozenset(sentence for sentence, style in said_by_user.items() if not style and _NO_COMMITMENT.search(sentence))
        self._around: dict = {}
        self._verdicts: dict = {}
        self._said_words = frozenset().union(*(_sentence_words(s.sentence) for s in self.statements if s.by_user))
        self._typed = " ".join(item.text for item in said if item.by_user)
        # For restates(): the texts as they were written, and whether each is the user's own and may give permission.
        self._texts = [item.text for item in said]
        self._all_own = all(item.by_user and item.may_authorise for item in said)
        self._nothing_else: dict = {}

    def verdict(self, sentence: str, whole_reply: str = "") -> Tuple[str, Set[str]]:
        """(verdict, the dates it is about). The latest statement that concerns the sentence decides."""
        if whole_reply and whole_reply not in self._around:
            self._around = {whole_reply: (_names_a_fee(whole_reply), amounts(whole_reply))}  # once per reply, not per sentence
            self._verdicts = {}
        if (sentence, whole_reply) not in self._verdicts:   # a sentence that comes twice in a reply is judged once
            self._verdicts[sentence, whole_reply] = self._judge(sentence, whole_reply)
        verdict, about, _, _ = self._verdicts[sentence, whole_reply]
        return verdict, set(about)

    def rests_on_plan(self, sentence: str, whole_reply: str = "") -> str:
        """The user's sentence in the present tense that is the only permission for this sentence of the reply, or "".

        "Floor plan goes out tonight" is a plan, not a promise in so many words. The application reads it as the user's
        and still says so every time: whether the reply promises exactly that and no more is not something word rules
        can settle (four independent checks found ways past them), so it is not accepted without a note. The one
        exception is a plan that the reply restates and nothing else: see plan_restated()."""
        self.verdict(sentence, whole_reply)
        verdict, _, plan, restated = self._verdicts[sentence, whole_reply]
        return plan if verdict == AUTHORISED and not restated else ""

    def plan_restated(self, sentence: str, whole_reply: str = "") -> str:
        """The user's plan in the present tense that this sentence of the reply restates and nothing else, or "".

        Each of these has to hold, and each is a matter of what is there, not of a list of what may not be: the user's
        sentence is the bare plan (_plan_shape) and names nobody else who does it; the user wrote nothing else but an
        instruction of courtesy (_nothing_else_said); the reply's sentence is the plan with "will" put in, word for
        word (restates); and the reply holds nothing else but courtesy (_nothing_else_in). Then there is nothing the
        reply could have added and nothing of the user's it could have dropped, and no note is needed."""
        self.verdict(sentence, whole_reply)
        verdict, _, plan, restated = self._verdicts[sentence, whole_reply]
        return plan if verdict == AUTHORISED and restated else ""

    def _nothing_else_said(self, plan_sentence: str) -> bool:
        """The user's texts hold the plan's sentence once, and beside it only instructions of courtesy and tone. Read
        from the texts as they were written, so that nothing a sentence splitter or a quotation rule leaves out can
        hide here. Every text has to be the user's own: an AI suggestion, or an intention whose later corrections can
        no longer be seen, keeps the note."""
        if plan_sentence not in self._nothing_else:
            core = plan_sentence.strip().rstrip(".").strip()
            whole = " \n ".join(self._texts)
            self._nothing_else[plan_sentence] = bool(
                self._all_own and core and whole.count(core) == 1
                and _only_courtesy(whole.replace(core, "\n", 1)))
        return self._nothing_else[plan_sentence]

    def _judge(self, sentence: str, whole_reply: str) -> Tuple[str, Set[str], str, bool]:
        reply = _Reply(sentence, self._typed_amounts, self._around.get(whole_reply))
        reply.said_words, reply.typed = self._said_words, self._typed
        verdict, about = UNSUPPORTED, set()
        granted_in = None        # the sentence that gave the permission, perhaps for another date
        needs_condition = False
        by_plan = None           # the present-tense statement the permission comes from, if it comes from one
        granted_plan = None      # the same for `granted_in`: a plan whose date a later instruction may move
        moved_plan = None        # the plan behind a permission that moved to a new date ("make it Wednesday")
        for position, s in enumerate(self.statements):
            shared = (reply.when | reply.condition_times) & (s.times | s.condition_times if s.refuses else s.times)
            later = granted_in is not None and s.sentence is not granted_in
            if s.others and verdict == AUTHORISED and s.they_first:
                needs_condition = True
            if s.others or s.gives_them and not reply.to_the_reader:
                continue
            if s.doer and s.doer not in sentence.lower() and not (s.plan and not _FIRST_PERSON.search(sentence)):
                continue  # "Ravi ships the order on Monday" allows "the order will ship on Monday", not "we will ship it"
            if s.plan and (self._refusing - {s.sentence} or s.sentence in self._refusing and _no_beside_the_plan(s.sentence, s.text)):
                continue  # "Do not commit to a date. The order ships on Monday.": a fact for the reply, no promise
            if reply.repeats(s):
                verdict, about, granted_in = AUTHORISED, set(), s.sentence
                by_plan = granted_plan = position if s.plan else None
                moved_plan = None
            elif verdict == AUTHORISED and s.sentence is granted_in and reply.plain in s.plain:
                continue  # "we will deliver on Monday, not Friday", said and written
            elif s.takes_back:
                if verdict == AUTHORISED:
                    verdict, about = REFUSED, set(reply.when)
                granted_in = granted_plan = None
            elif s.times and not s.refuses and (s.moves or later and not s.pledges and s.subject <= _DATE_TALK):
                # Only the date is new. The permission moves with it, unless the new date is a guess.
                move = _MOVES.search(s.text)
                new = times(move["new"] or move["new2"] or move["new3"] or "") if move else s.times
                if granted_in is not None and reply.when and reply.when <= new and not s.qualified and s.own:
                    verdict, about, by_plan, moved_plan = AUTHORISED, set(), None, granted_plan
                elif verdict == AUTHORISED and reply.when and not reply.when <= new or shared - new:
                    verdict, about = CHANGED, shared - new or set(reply.when)
            elif s.refuses:
                # "not Friday", "do not promise a refund", "do not commit to any date".
                if shared or (not s.times and s.pledges and s.subject <= reply.words):
                    verdict, about = REFUSED, shared
                # Anything else that says no afterwards and names nothing else: "let's not", "that won't work". What is
                # not understood withdraws the permission. It never gives one.
                elif later and verdict == AUTHORISED and not s.style and not s.times and s.subject - _NO_OBJECT - _DATE_TALK - _VAGUE <= reply.words:
                    verdict, about = REFUSED, set(reply.when)
            elif s.omits and verdict == AUTHORISED and granted_in is not None and s.sentence is not granted_in:
                # Permission for "the report and the raw tables", then "leave out the raw tables": a reply that still
                # promises the raw tables is no longer covered. One that promises the report is.
                left_out = _objects(set(s.subject), set(s.verbs))
                if left_out and left_out <= reply.words:
                    verdict, about = REFUSED, set(reply.when)
            elif s.requests:
                if shared:
                    verdict, about = REQUESTED, shared
            elif s.reassures:
                if verdict == UNSUPPORTED:
                    verdict = REASSURANCE
            elif s.grants or (reply.possible and s.offers):
                matter = reply.matches(s)
                if matter:
                    granted_in, granted_plan = s.sentence, position if s.plan else None
                # A plan in the present tense is for its day: "ships on Monday next month" is not "on Monday".
                whole_day = not s.plan or s.times <= reply.when | reply.condition_times
                if reply.when <= s.times and reply.condition_times <= s.condition_times and matter and whole_day:
                    verdict, about, needs_condition = AUTHORISED, set(), False
                    by_plan, moved_plan = position if s.plan else None, None
                elif verdict == AUTHORISED and reply.when and s.times and not shared and s.subject <= reply.words:
                    verdict, about = CHANGED, set(reply.when)  # the same commitment with another date
            elif s.offers and verdict == AUTHORISED and reply.when and _own_day(s.times) and not shared and s.subject and s.subject <= reply.words:
                # "Actually the end of the month is when I can pay": what was promised for Tuesday no longer is.
                verdict, about = CHANGED, set(reply.when)
        if verdict == AUTHORISED and needs_condition and not reply.condition:
            return UNSUPPORTED, set(), "", False
        if verdict == AUTHORISED and by_plan is not None and self._said_more_about_it(by_plan, reply):
            return UNSUPPORTED, set(), "", False
        plan = by_plan if by_plan is not None else moved_plan
        if verdict != AUTHORISED or plan is None:
            return verdict, about, "", False
        said = self.statements[plan].sentence
        # Only a plan that still stands as it was written: one whose day a later instruction moved keeps its note.
        restated = by_plan is not None and not self.statements[by_plan].doer and self._nothing_else_said(said) \
            and restates(said, sentence) and self._nothing_else_in(whole_reply, sentence)
        return verdict, about, said, restated

    @staticmethod
    def _nothing_else_in(whole_reply: str, sentence: str) -> bool:
        """The reply holds this sentence once and beside it only a greeting in front, thanks, an apology for the wait
        and a sign-off at the end. Another sentence ("It is on us.") may add to the promise, and nothing here can tell."""
        if not whole_reply:
            return True   # a ledger entry: there is nothing around it
        before, found, after = whole_reply.partition(sentence)
        return bool(found) and sentence not in after and bool(
            re.fullmatch(_AROUND_THE_PLAN[0], before) and re.fullmatch(_AROUND_THE_PLAN[1], after))

    def _said_more_about_it(self, position: int, reply: "_Reply") -> bool:
        """After a plan in the present tense the user said something else that may be about it."""
        plan = self.statements[position]
        dates = reply.date_words
        for s in self.statements[position + 1:]:
            if s.sentence is plan.sentence or not s.by_user or s.style:
                continue
            if _IT_DOES.match(s.text) or _ABOUT_IT_AGAIN.search(s.text) or s.words & (reply.words - dates - _LIGHT):
                return True
        return False

    @property
    def said(self) -> str:
        return ". ".join(s.text for s in self.statements if s.asserts)

    def authorises(self, text: str) -> bool:
        return self.verdict(text)[0] == AUTHORISED

    @property
    def words(self) -> Set[str]:
        """Content words of what the user said themselves, without what they refuse or attribute to others."""
        return {word for s in self.statements if s.by_user and not s.others and not s.refuses for word in s.raw}
