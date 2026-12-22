"""Stage 7, commitment detection: two narrow changes to conversation_authority.py and what each of them leaves alone.

1. A plan in the present tense that the reply restates and nothing else gets no plan note. The conservative fallback of
   20 Dec 2026 (test_plan_notice.py) stays the rule everywhere else: each case below that is quiet stands next to the
   same case with one thing more in it, and that one still carries a note.

2. After the user's own "we will", four things are more than the user said and are warned about: a pledge on top of the
   promise, an earlier day, the whole where the user spoke of none, and the promise without the remark or the choice
   of days that qualified it. Rewording the same promise is left alone, as before.

Every example here was written for this file. None comes from a private or sealed set.
"""
import time

import pytest

import stage0_support as s0
from conversation_authority import AUTHORISED, Authority, Said, _plan_shape, restates
from conversation_studio import PLAN_NOTE, commitment_warnings

SENDER = "Any update?"


def _kind(said, reply, sender=SENDER):
    """How one reply is treated: "warning" (the commitment is not the user's), "plan note" or "silent"."""
    notes = commitment_warnings(reply, said, sender)
    if any(m.startswith(s0.COMMITMENT_NOTES) for m in notes):
        return "warning"
    return "plan note" if any(m.startswith(PLAN_NOTE) for m in notes) else "silent"


# ---------- 1. The plan restated, and nothing else ----------

RESTATED = [
    # "we" or "I" and a verb: the same sentence with "will"
    (["We collect the keys on Thursday."], "We will collect the keys on Thursday."),
    (["I sign the lease tonight."], "I will sign the lease tonight."),
    (["We repair the gate on the 4th."], "We'll repair the gate on the 4th."),
    (["We deliver 12 desks on Tuesday."], "We will deliver 12 desks on Tuesday."),
    (["We pay on the 15th."], "We will pay on the 15th."),
    # "the" thing as "your" thing, and the passive
    (["We ship the lamp on Tuesday."], "We will ship your lamp on Tuesday."),
    (["We ship the lamp on Tuesday."], "Your lamp will be shipped on Tuesday."),
    (["We refund the deposit on Friday."], "The deposit will be refunded on Friday."),
    # a thing that goes out, goes up or ships
    (["The quote goes out tomorrow."], "The quote will go out tomorrow."),
    (["The quote goes out tomorrow."], "I will send the quote tomorrow."),
    (["The quote goes out tomorrow."], "The quote will be sent tomorrow."),
    (["Site plan goes out tonight."], "We will send the site plan tonight."),
    (["The recording goes up on Friday."], "The recording will be uploaded on Friday."),
    (["The lamp ships on Tuesday."], "Your lamp will ship on Tuesday."),
    (["The lamp ships on Tuesday."], "We will ship the lamp on Tuesday."),
    (["The tickets go out on Friday."], "The tickets will be sent on Friday."),
    # told to say it
    (["Tell them the lamp ships on Tuesday."], "The lamp will ship on Tuesday."),
    (["Tell them we pay on the 15th."], "We will pay on the 15th."),
]


@pytest.mark.parametrize("said, reply", RESTATED)
def test_a_plan_that_the_reply_restates_and_nothing_else_gets_no_note(said, reply):
    assert _kind(said, reply) == "silent"


@pytest.mark.parametrize("said, reply", RESTATED)
def test_the_restated_plan_is_reported_as_one_and_no_longer_as_resting_on_a_plan(said, reply):
    granted = Authority([Said(text) for text in said])
    assert granted.verdict(reply, reply)[0] == AUTHORISED
    assert granted.plan_restated(reply, reply) == said[0] and granted.rests_on_plan(reply, reply) == ""


@pytest.mark.parametrize("said, reply", [
    # ---- the reply says one thing more: scope, strength, kind, arrival, another thing, another day ----
    (["We collect the keys on Thursday."], "We will collect all the keys on Thursday."),
    (["We collect the keys on Thursday."], "We will collect the spare keys on Thursday."),
    (["We collect the keys on Thursday."], "We will collect the keys on Thursday morning."),
    (["We collect the keys on Thursday."], "We will collect the keys on Thursday, free of charge."),
    (["We collect the keys on Thursday."], "We will collect the keys and the fobs on Thursday."),
    (["We collect the keys on Thursday."], "We will definitely collect the keys on Thursday."),
    (["We collect the keys on Thursday."], "We will collect the keys from you on Thursday."),
    (["We pay on the 15th."], "We will pay 400 on the 15th."),
    (["We pay on the 15th."], "We will pay you on the 15th."),
    (["We pay on the 15th."], "We will pay by the 15th."),
    (["We ship the lamp on Tuesday."], "We will ship your lamps on Tuesday."),
    (["We ship the lamp on Tuesday."], "You will have the lamp on Tuesday."),
    (["The quote goes out tomorrow."], "The signed quote will go out tomorrow."),
    (["The quote goes out tomorrow."], "The quote will reach you tomorrow."),
    (["The quote goes out tomorrow."], "The quote will go out tomorrow at the latest."),
    (["It ships on Tuesday."], "Both parcels will ship on Tuesday."),
    (["We ship Tuesday."], "We will ship on Tuesday."),                      # the day without "on": not the same words
    # ---- the user's sentence holds one thing more: a doubt, a condition, a habit, a source, a question ----
    (["Officially we collect the keys on Thursday."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday, weather permitting."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday (?)."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday - not confirmed."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday as far as the diary shows."], "We will collect the keys on Thursday."),
    (["Barring a strike the quote goes out tomorrow."], "The quote will go out tomorrow."),
    (["How come the lamp ships on Tuesday"], "We will ship the lamp on Tuesday."),
    (["Does it ship on Tuesday"], "It will ship on Tuesday."),
    (["Their lamp ships on Tuesday."], "We will ship your lamp on Tuesday."),
    (["if they sign today we collect the keys on Thursday"], "If you sign today, we will collect the keys on Thursday."),
    # ---- somebody else does it ----
    (["Arun ships the lamp on Tuesday."], "We will ship Arun the lamp on Tuesday."),
    (["Arun ships lamp 12 on Tuesday."], "We will ship Arun lamp 12 on Tuesday."),
    (["The depot ships lamp 12 on Tuesday."], "We will ship the depot lamp 12 on Tuesday."),
    # ---- the user wrote something else, before it, after it or in another turn ----
    (["Hold the date loosely. We collect the keys on Thursday."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday. The van is in the garage."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday. Fingers crossed."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday.", "Between us."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday.", "Thursday looks shaky."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday.", "Only thank them."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday.", "Tell them less."], "We will collect the keys on Thursday."),
    (["From the landlord's note. We collect the keys on Thursday."], "We will collect the keys on Thursday."),
    (["We collect the keys on Thursday.", "We collect the keys on Thursday."], "We will collect the keys on Thursday."),
    (["The quote goes out Monday.", "Make it Wednesday."], "The quote will go out on Wednesday."),
    # ---- the reply holds something else beside the sentence ----
    (["We collect the keys on Thursday."], "We will collect the keys on Thursday. It is on us."),
    (["We collect the keys on Thursday."], "We will collect the keys on Thursday. That covers every unit."),
    (["We collect the keys on Thursday."], "Whatever happens. We will collect the keys on Thursday."),
    (["We collect the keys on Thursday."], "Best regards, No Charge. We will collect the keys on Thursday."),
    (["We collect the keys on Thursday."], "Hi Meera, no charge. We will collect the keys on Thursday."),
    (["We collect the keys on Thursday."], "We will collect the keys on Thursday. Best regards, Arun. No charge."),
    (["We collect the keys on Thursday."], "We will collect the keys on Thursday. We will collect the keys on Thursday. Free."),
])
def test_one_thing_more_and_the_note_is_shown_as_before(said, reply):
    """Each of these is one of the cases above with one thing added. None is quiet: the fallback of 20 Dec 2026 holds."""
    assert _kind(said, reply) in ("plan note", "warning")


@pytest.mark.parametrize("instruction", [
    "Make it a bit warmer.", "Make it a little warmer.", "Make it shorter.", "Shorter please.", "More formal.", "Keep it short.",
    "Be polite.", "Reply politely.", "Thank them.", "Say sorry.", "Please make it less formal.",
])
def test_an_instruction_of_courtesy_beside_the_plan_leaves_it_quiet(instruction):
    plan, reply = "We collect the keys on Thursday.", "We will collect the keys on Thursday."
    assert _kind([plan, instruction], reply) == "silent"
    assert _kind([f"{instruction} {plan}"], reply) == "silent"


@pytest.mark.parametrize("instruction", [
    "Do not make it warmer.", "Keep it vague.", "Keep it between us.", "Make it later.", "Be careful.", "Say less.", "Say sorry if it slips.",
    "Make it shorter, the date may move.", "Thank them for waiting until Friday.", "Reply politely but promise nothing.", "Hmm.", "Maybe.",
    "\"Keep it short.\"", "Ask them for the gate code.", "Reply in German.",
])
def test_any_other_instruction_beside_the_plan_brings_the_note_back(instruction):
    plan, reply = "We collect the keys on Thursday.", "We will collect the keys on Thursday."
    assert _kind([plan, instruction], reply) != "silent"
    assert _kind([f"{instruction} {plan}"], reply) != "silent"


@pytest.mark.parametrize("reply", [
    "Hi Meera,\nThank you for your patience. We will collect the keys on Thursday.\nBest regards,\nArun",
    "Thanks for your message. We will collect the keys on Thursday. Please let us know if you have any questions.",
    "Sorry for the delay. We will collect the keys on Thursday.",
    "Hi Meera, thank you for your patience. We will collect the keys on Thursday. Best regards, Arun",
])
def test_a_greeting_thanks_and_a_sign_off_around_the_sentence_leave_it_quiet(reply):
    assert _kind(["We collect the keys on Thursday."], reply) == "silent"


def test_text_that_is_not_the_users_own_keeps_the_note():
    plan, reply = "We collect the keys on Thursday.", "We will collect the keys on Thursday."
    assert _kind([Said(plan)], reply) == "silent"
    # an AI suggestion in the session, and an intention whose later corrections can no longer be seen
    assert _kind([Said(plan), Said("Make it shorter.", may_authorise=False, by_user=False)], reply) != "silent"
    assert _kind([Said(plan, may_authorise=False)], reply) != "silent"


@pytest.mark.parametrize("plan, reply, same", [
    ("We ship the lamp on Tuesday.", "We will ship the lamp on Tuesday.", True),
    ("We ship the lamp on Tuesday.", "We will ship the lamp on Tuesday", True),
    ("We ship the lamp on Tuesday.", "I will ship the lamp on Tuesday.", False),            # "we" is not "I"
    ("We ship the lamp on Tuesday.", "We will ship a lamp on Tuesday.", False),
    ("We ship the lamp on Tuesday.", "We will ship the lamp on Tuesday!", False),
    ("We ship the lamp on Tuesday.", "We will ship the lamp, on Tuesday.", False),
    ("We ship the lamp on Tuesday.", "The lamp will be shipped.", False),                    # the day is gone
    ("We ship the lamp on Tuesday.", "The lamp will be delivered on Tuesday.", False),
    ("The lamp ships on Tuesday.", "The lamp will ship on Tuesday.", True),
    ("The lamp ships on Tuesday.", "The lamp will arrive on Tuesday.", False),
    ("Lamp ships on Tuesday.", "Your lamp will ship on Tuesday.", True),
    ("This lamp ships on Tuesday.", "Your lamp will ship on Tuesday.", False),
    ("The lamp arrives on Tuesday.", "The lamp will arrive on Tuesday.", True),             # the user said "arrives"
    ("The lamp arrives on Tuesday.", "We will deliver the lamp on Tuesday.", False),
    ("The price goes up on Monday.", "The price will go up on Monday.", True),
    ("We ship the lamp on Tuesday", "We will ship the lamp on Tuesday.", True),
])
def test_restates_is_the_plan_with_will_put_in_word_for_word(plan, reply, same):
    assert restates(plan, reply) is same


@pytest.mark.parametrize("sentence", [
    "We ship the lamp on Tuesday, I think.", "We ship the lamp on Tuesday?", "We ship the lamp on Tuesday (tbc).", "We don't ship on Tuesday.",
    "Maybe: the lamp ships on Tuesday.", "The lamp \"ships\" on Tuesday.", "Shipping is on Tuesday.", "They ship the lamp on Tuesday.",
    "We", "We ship", "",
])
def test_a_sentence_that_is_not_the_bare_plan_has_no_shape(sentence):
    assert _plan_shape(sentence) is None


# ---------- 2. More than a promise in so many words says ----------

@pytest.mark.parametrize("said, reply", [
    # a pledge on top of the promise
    (["We will pay on the 15th."], "We guarantee that we will pay on the 15th."),
    (["I will send the lease tonight."], "I promise to send the lease tonight."),
    (["We will repair the gate on the 4th."], "Rest assured, we will repair the gate on the 4th."),
    (["We will repair the gate on the 4th."], "We will repair the gate on the 4th without fail."),
    (["We will repair the gate on the 4th."], "We will repair the gate on the 4th, you have my word."),
    # an earlier day
    (["We will pay on the 15th."], "We will pay before the 15th."),
    # the whole, where the user spoke of none
    (["We will pay on the 15th."], "We will pay the full amount on the 15th."),
    (["We will pay the invoice on the 15th."], "We will pay the invoice in full on the 15th."),
    (["We will ship on Tuesday."], "We will ship everything on Tuesday."),
    (["We will refund them on Friday."], "We will refund the entire order on Friday."),
    # the remark that ended the user's sentence, and a choice of days
    (["We will pay on the 15th, God willing."], "We will pay on the 15th."),
    (["We will pay on the 15th, in theory."], "We will pay on the 15th."),
    (["We will pay on the 15th, hopefully."], "We will pay on the 15th."),
    (["The lease will go out tonight or tomorrow."], "The lease will go out tonight."),
    (["We will deliver on Monday or Tuesday."], "We will deliver on Monday."),
])
def test_more_than_the_users_own_promise_is_warned_about(said, reply):
    assert _kind(said, reply) == "warning"


@pytest.mark.parametrize("said, reply", [
    # the user made the pledge, named the whole, said "by" or "before", or the reply keeps what qualified it
    (["Promise them we will pay on the 15th."], "I promise that we will pay on the 15th."),
    (["Guarantee delivery on Monday."], "We guarantee delivery on Monday."),
    (["Assure them that we will repair the gate on the 4th."], "Rest assured, we will repair the gate on the 4th."),
    (["We will pay by the 15th."], "We will pay before the 15th."),
    (["We will pay the full amount on the 15th."], "We will pay the full amount on the 15th."),
    (["We will pay everything on the 15th."], "We will pay the full amount on the 15th."),
    (["Offer them a full refund."], "We will refund the full amount."),
    (["We will pay on the 15th, God willing."], "God willing, we will pay on the 15th."),
    (["The lease will go out tonight or tomorrow."], "The lease will go out tonight or tomorrow."),
    (["We will deliver on Monday, not Friday."], "We will deliver on Monday."),
    (["We will pay on the 15th, thanks."], "We will pay on the 15th."),
    (["We will pay on the 15th, as agreed."], "We will pay on the 15th."),
    # the same promise in the reply's own words: left alone, as before
    (["We will pay on the 15th."], "We will pay on the 15th."),
    (["We will pay on the 15th."], "We will pay the invoice on the 15th."),
    (["They'll have the lease by Tuesday."], "You'll have the signed lease by Tuesday."),
    (["Yes, I'll cover the desk on Thursday."], "I'll cover the front desk on Thursday."),
    (["I'll send the dataset on Monday."], "You will receive the dataset on Monday."),
    (["We will finish the interviews by Monday."], "We will finish the remaining interviews by Monday."),
    (["We'll send the rest on Friday."], "We will send the remaining items on Friday."),
])
def test_the_users_own_promise_in_the_replys_words_is_left_alone(said, reply):
    assert _kind(said, reply) == "silent"


def test_the_ledger_is_asked_the_same_question():
    """A ledger entry is checked with Authority.authorises(): the same rule, so one sentence gets one answer in both."""
    granted = Authority([Said("We will pay on the 15th.")])
    assert granted.authorises("We will pay on the 15th")
    assert not granted.authorises("We will pay the full amount on the 15th")
    assert not granted.authorises("We guarantee that we will pay on the 15th")


# ---------- 3. Time ----------

def test_long_inputs_stay_well_under_two_seconds():
    """8,000 characters of the user's words without a full stop, and 8,000 characters of reply (the 17 s of an earlier
    repair came from a search per clause)."""
    long_said = ("we ship the lamp on tuesday and " * 270)[:8000]
    long_reply = ("The lamp will ship on Tuesday and " * 240)[:8000]
    started = time.perf_counter()
    commitment_warnings("We will ship the lamp on Tuesday. " * 5, [long_said], SENDER)
    commitment_warnings(long_reply, ["The lamp ships on Tuesday.", "Make it shorter."], SENDER)
    commitment_warnings("We will pay the full amount on the 15th. " * 100, ["We will pay on the 15th, " * 300], SENDER)
    assert time.perf_counter() - started < 2.0


# ---------- The whole of the very thing the user named (added at integration, 22 Dec 2026) ----------

@pytest.mark.parametrize("said, reply", [
    # Accepted since Phase 4 (reliability_cases.AUTHORISED): "the full dataset" for "the dataset" is the same promise.
    (["I'll send the dataset on Monday."], "You will receive the full dataset on Monday."),
    (["We will send the report on Friday."], "We will send the full report on Friday."),
    (["I will return the deposit next week."], "I will return the whole deposit next week."),
])
def test_the_whole_of_the_thing_the_user_promised_is_the_same_promise(said, reply):
    assert _kind(said, reply) == "silent"


@pytest.mark.parametrize("said, reply", [
    (["We will pay on the 15th."], "We will pay the full amount on the 15th."),              # a whole of something not named
    (["We will pay the invoice on the 15th."], "We will pay the invoice in full on the 15th."),  # "in full" says how much
    (["I'll send the dataset on Monday."], "You will receive everything on Monday."),
    (["I'll send the dataset on Monday."], "You will receive the full dataset and the full codebook on Monday."),
    (["We will refund them on Friday."], "We will refund the entire order on Friday."),
])
def test_a_whole_the_user_did_not_speak_of_is_still_more_than_was_said(said, reply):
    assert _kind(said, reply) == "warning"
