"""Stage 7 (22 Dec 2026): fact preservation and fact provenance in Conversation Studio.

Minimal examples written with the repairs, with the code in view. They are development data and not independent
evidence. None of them is taken from, or modelled on, the owner's private evaluation: only its counts were known.

Every case goes through POST /api/conversation/turn with a scripted model. No provider is called.

Each allowance below stands next to the nearest thing that must stay unconfirmed, because the rule of this module is
unchanged: who said a fact is read from their words, and what nobody said stays "assumed".
"""
import pytest
from fastapi.testclient import TestClient

import conversation_instructions as ci
import server
import stage0_support as s0


@pytest.fixture
def client():
    return TestClient(server.app)


def _source(client, monkeypatch, sender, said, text, claimed="user"):
    said = [said] if isinstance(said, str) else said
    body = s0.one_turn(client, monkeypatch, sender, said, facts=[s0.fact(text, claimed)])
    return s0.source_of(body, text)


# ---------- Workstream 3: the user's own facts, said briefly or in other words ----------

@pytest.mark.parametrize("sender, said, text", [
    # A yes that adds a detail: the question says what, the user says yes and when.
    ("Did the parcel arrive?", "yes came this morning", "The parcel arrived this morning."),
    # A note with a shortened day.
    ("Any update on the invoice?", "invoice sent tue", "The invoice was sent on Tuesday."),
    # "Not yet." as the whole answer to the one question asked.
    ("Is the report ready?", "Not yet. Finance is still checking the figures.", "The report is not ready yet."),
    # The same thing in another common word.
    ("What happened with the leak?", "The plumber fixed the leak yesterday.", "The leak was repaired by the plumber yesterday."),
    # "No decision yet": the noun says what, "has been made" adds nothing.
    ("Do you have any news about my application?", "No decision yet, two interviews are left.", "No decision has been made yet."),
    # A correction that gives only the new date.
    ("When is the meeting?", ["The meeting is on the 14th.", "Sorry, it is on the 15th."], "The meeting is on the 15th."),
    # The figure is the user's, the words are the question's.
    ("How many people are coming?", "There are 12 of us.", "12 people are coming."),
    # Two days in one sentence.
    ("When can we meet?", "I am free on Tuesday and on Thursday.", "The user is free on Thursday."),
    # From the development set (conversation-dev F5-002, F5-005, F5-007, F5-021): the yes and its detail are one clause;
    # a denial cut short; a rough figure for a rough fact; a yes that repeats the figure asked about.
    ("Did the parcel arrive?", "yes came this morning, box was wet", "The parcel arrived this morning."),
    ("Is the hall booked?", "Hall is booked for the 9th, catering isn't.", "The catering is not booked."),
    ("How many people are coming?", "Around 35, maybe more.", "About 35 people are coming."),
    ("Is the fee 500 per person?", "yes 500 each", "The fee is 500 per person."),
    ("Have you signed the lease?", "Yes, on Friday.", "The user signed the lease on Friday."),
    ("Have you signed the lease?", "Not yet.", "The user has not signed the lease yet."),
])
def test_a_fact_the_user_gave_is_shown_as_theirs(client, monkeypatch, sender, said, text):
    assert _source(client, monkeypatch, sender, said, text) == "user"


@pytest.mark.parametrize("sender, said, text", [
    # The yes covers what was asked and what the user added, nothing more.
    ("Did the parcel arrive?", "yes came this morning", "The parcel arrived yesterday."),
    ("Did the parcel arrive?", "yes came this morning", "The parcel arrived this morning and was signed for by the neighbour."),
    ("Did the parcel arrive and is it complete?", "yes came this morning", "The parcel is complete."),
    # Another day than the one in the note.
    ("Any update on the invoice?", "invoice sent tue", "The invoice was sent on Thursday."),
    ("Any update on the invoice?", "invoice sent tue", "The invoice was paid on Tuesday."),
    # "Not yet" says no. It does not say yes, and with two questions it does not say to which.
    ("Is the report ready?", "Not yet. Finance is still checking the figures.", "The report is ready."),
    ("Is the report ready? Has the invoice been paid?", "Not yet.", "The invoice has not been paid."),
    # The date that was corrected away.
    ("When is the meeting?", ["The meeting is on the 14th.", "Sorry, it is on the 15th."], "The meeting is on the 14th."),
    # The figure answers the question that was asked, not another one.
    ("How many people are coming?", "There are 12 of us.", "12 tables are needed."),
    ("How many people are coming?", "There are 12 of us.", "15 people are coming."),
    ("How many people are coming?", ["There are 12 of us.", "No wait, 15."], "12 people are coming."),
    # The twins of the four development cases above.
    ("Did the parcel arrive?", "yes came this morning, box was wet", "The box was dry."),
    ("Is the hall booked?", "Hall is booked for the 9th, catering isn't.", "The hall is not booked."),
    ("Is the hall booked?", "Hall is booked for the 9th, catering isn't.", "The catering is booked."),
    ("How many people are coming?", "Around 35, maybe more.", "35 people are coming."),
    ("How many people are coming?", "Around 35, maybe more.", "About 40 people are coming."),
    ("Is the fee 500 per person?", "yes 500 each", "The fee is 500 per group."),
    ("Is the fee 500 per person?", "yes 450 each", "The fee is 500 per person."),
    ("Is the fee 500 per person and is lunch included?", "yes 500 each", "Lunch is included."),
    ("Have you signed the lease?", "Yes, on Friday.", "The user signed the lease on Thursday."),
    ("Have you signed the lease?", "Yes, on Friday.", "The user signed the lease on Friday and paid the deposit."),
    # A day nobody named.
    ("When can we meet?", "I am free on Tuesday and on Thursday.", "The user is free on Friday."),
    ("When can we meet?", "I am free on Tuesday, not on Thursday.", "The user is free on Thursday."),
])
def test_what_the_short_answer_does_not_say_stays_unconfirmed(client, monkeypatch, sender, said, text):
    assert _source(client, monkeypatch, sender, said, text) == "assumed"


# ---------- Workstream 3: support is more than shared words ----------

@pytest.mark.parametrize("sender, said, text, why", [
    ("How heavy is it?", "The box weighs 12 kg.", "The box weighs 12 pounds.", "another unit"),
    ("How long will it take?", "The repair takes 3 days.", "The repair takes 3 weeks.", "another unit"),
    ("How are the repairs going?", "Two of the five laptops are repaired.", "The five laptops are repaired.", "a part for the whole"),
    ("How are the repairs going?", "Two of the five laptops are repaired.", "All laptops are repaired.", "a part for the whole"),
    ("Did the forms arrive?", "We received some of the forms.", "We received all of the forms.", "some for all"),
    ("Did the forms arrive?", "We received some of the forms.", "We received the forms.", "some for the lot"),
    ("Why is the delivery late?", "One of our drivers is ill.", "Our drivers are ill.", "one for all"),
    ("When does Maria start?", "Maria starts on Monday.", "Maria starts on Monday as team lead.", "an attached detail"),
    ("Who approved it?", "Ravi approved the budget.", "Sunita approved the budget.", "another person"),
    ("Is the budget approved?", "The budget is approved for the first phase only.", "The budget is approved.", "the restriction dropped"),
    ("Is the room free?", "Everyone except Sam has signed.", "Everyone has signed.", "the exception dropped"),
    ("Who did the training?", "Priya trained Arun on the new system.", "Arun trained Priya on the new system.", "the other way round"),
    ("Has the supplier replied?", "The supplier has not confirmed the order.", "The supplier has confirmed the order.", "the negation dropped"),
    ("Is the room free?", "The room is booked.", "The room is not booked.", "a negation added"),
    ("How far are you?", "We entered 160 forms this week.", "We entered 180 forms this week.", "another figure"),
])
def test_a_changed_fact_is_not_the_users_fact(client, monkeypatch, sender, said, text, why):
    assert _source(client, monkeypatch, sender, said, text) == "assumed", why


@pytest.mark.parametrize("sender, said, text", [
    ("How heavy is it?", "The box weighs 12 kg.", "The box weighs 12 kilos."),
    ("How long will it take?", "The repair takes 3 days.", "The repair takes 3 days."),
    ("How are the repairs going?", "Two of the five laptops are repaired.", "Two of the five laptops are repaired."),
    ("Did the forms arrive?", "We received some of the forms.", "The user received some of the forms."),
    ("Did the forms arrive?", "We received some of the forms.", "The user received some forms."),
    ("How are the repairs going?", "Two of the five laptops are repaired.", "Two laptops are repaired."),
    ("Why is the delivery late?", "One of our drivers is ill.", "A driver is ill."),
    ("Is the budget approved?", "The budget is approved for the first phase only.", "The budget is approved for the first phase only."),
    ("When does Maria start?", "Maria starts on Monday as team lead.", "Maria starts on Monday as team lead."),
    ("Who approved it?", "Ravi approved the budget.", "Ravi approved the budget."),
    ("How was the trip?", "I have some good news: the grant was approved.", "The grant was approved."),
])
def test_the_same_facts_said_as_they_were_given_stay_the_users(client, monkeypatch, sender, said, text):
    assert _source(client, monkeypatch, sender, said, text) == "user"


@pytest.mark.parametrize("sender, said, text", [
    # The sender asks whether they may. That does not say that they may, with or without the user's condition.
    ("Can we use the hall?", "We can use the hall if the caretaker agrees.", "We can use the hall."),
    ("Can I come at ten?", "Tell them I will check.", "The sender can come at ten."),
    ("Would you be able to deliver on Friday?", "say I will look into it", "The user is able to deliver on Friday."),
])
def test_a_question_of_the_sender_is_not_their_statement(client, monkeypatch, sender, said, text):
    assert _source(client, monkeypatch, sender, said, text, claimed="sender") == "assumed"


@pytest.mark.parametrize("sender, text", [
    ("Can we move the call to Friday?", "The sender asks whether the call can be moved to Friday."),
    ("We moved the workshop to room 12.", "The workshop was moved to room 12."),
    ("The invoice is 4,500 plus tax.", "The invoice is 4,500 plus tax."),
])
def test_what_the_sender_wrote_is_still_the_senders(client, monkeypatch, sender, text):
    assert _source(client, monkeypatch, sender, "ok noted", text, claimed="sender") == "sender"


# ---------- Workstream 1: taking back, correcting, and what the AI is sent afterwards ----------

RECEIVED = "Any progress on the roof terrace?"
INTENT = "The fire inspection is done and the railings are ordered."
FIRE, RAILINGS = "The fire inspection is done.", "The railings are ordered."


def _session(client, monkeypatch, received=RECEIVED, intent=INTENT, facts=(FIRE, RAILINGS)):
    session = s0.Session(client, monkeypatch, received, intent)
    session.turn(reply="Noted.", facts=[s0.fact(text) for text in facts])
    return session


def _sent_facts(session, index=-1):
    return [fact["text"] for fact in session.sent(index)["facts"]]


def _status(body, text):
    return next((f.get("status") for f in body["facts"] if f["text"] == text), "absent")


@pytest.mark.parametrize("instruction", [
    "Actually ignore that, I mixed something up.",
    "Ignore that, I got something wrong.",
    "Scratch that, I made a mistake.",
    "Forget that, I misremembered.",
])
def test_an_unclear_withdrawal_keeps_both_facts_waiting_and_out_of_the_request(client, monkeypatch, instruction):
    session = _session(client, monkeypatch)
    body = session.turn(instruction, reply="I will get back to you about the roof terrace.")
    # Which of the two was meant is not said: both wait, with their source, and neither is handed to the AI as a fact.
    assert [_status(body, FIRE), _status(body, RAILINGS)] == ["unconfirmed", "unconfirmed"]
    assert s0.sources(body) == {FIRE: "user", RAILINGS: "user"}
    assert _sent_facts(session) == []                      # from the very turn that took them back
    session.turn("Make it shorter.", reply="I will get back to you.")
    assert _sent_facts(session) == []                      # and they do not come back on the next turn
    assert [_status(session.last, FIRE), _status(session.last, RAILINGS)] == ["unconfirmed", "unconfirmed"]
    body = session.turn("I meant the railings.", reply="The fire inspection is done.")
    assert s0.confirmed(body, FIRE) and s0.source_of(body, RAILINGS) == "absent"
    session.turn("Make it friendlier.", reply="Good news: the fire inspection is done.")
    assert _sent_facts(session) == [FIRE]


@pytest.mark.parametrize("instruction", [
    "They mixed the delivery dates up again.",              # somebody else's mistake
    "Tell them we mixed nothing up.",
    "Make it shorter, I got a call and have to go.",
    "If they ask, ignore the question about the price.",
])
def test_words_that_only_look_like_a_withdrawal_take_nothing_back(client, monkeypatch, instruction):
    session = _session(client, monkeypatch)
    body = session.turn(instruction, reply="The fire inspection is done and the railings are ordered.")
    assert s0.confirmed(body, FIRE) and s0.confirmed(body, RAILINGS)
    assert _sent_facts(session) == [FIRE, RAILINGS]


def test_a_named_withdrawal_after_a_comma_holds_that_fact_back_and_leaves_the_other(client, monkeypatch):
    tuesday, thursday = "The user is free on Tuesday.", "The user is free on Thursday."
    session = _session(client, monkeypatch, "When can we meet?", "I am free on Tuesday and on Thursday.", (tuesday, thursday))
    assert s0.sources(session.last) == {tuesday: "user", thursday: "user"}
    body = session.turn("Tuesday no longer works, forget Tuesday.", reply="I am free on Thursday.")
    # "Forget Tuesday" may mean it is wrong or only that it should be left out: it waits, and the user is asked.
    assert _status(body, tuesday) == "unconfirmed" and s0.confirmed(body, thursday)
    assert _sent_facts(session) == [thursday]
    assert s0.notes_with(body, "wrong or should only be left out")
    session.turn("Make it shorter.", reply="Thursday works.")
    assert _sent_facts(session) == [thursday]
    body = session.turn("It is wrong, I am not free on Tuesday.", reply="Thursday works.")
    assert s0.source_of(body, tuesday) == "absent" and s0.confirmed(body, thursday)


@pytest.mark.parametrize("intent, old, instruction, new", [
    ("The inspection is on 4 August in the morning.", "The inspection is on 4 August in the morning.",
     "Make that 14 August.", "The inspection is on 14 August in the morning."),
    ("We sold 140 tickets for the gala.", "We sold 140 tickets for the gala.", "No wait, 104 tickets.", "We sold 104 tickets for the gala."),
    ("We sold 140 tickets for the gala.", "We sold 140 tickets for the gala.", "Make it 104 tickets.", "We sold 104 tickets for the gala."),
])
def test_a_correction_replaces_the_fact_and_the_old_one_does_not_return(client, monkeypatch, intent, old, instruction, new):
    session = _session(client, monkeypatch, "Can you send me the details?", intent, (old,))
    body = session.turn(instruction, reply=new, facts=[s0.fact(new)])
    assert s0.sources(body) == {new: "user"}
    session.turn("Make it shorter.", reply=new)
    assert _sent_facts(session) == [new]
    # A model that brings the old figure back does not get it accepted as the user's.
    body = session.turn("Make it friendlier.", reply=old, facts=[s0.fact(new), s0.fact(old)])
    assert s0.source_of(body, old) in ("assumed", "absent") and s0.source_of(body, new) == "user"


def test_a_bare_figure_after_no_wait_replaces_the_answer(client, monkeypatch):
    session = _session(client, monkeypatch, "How many people are coming?", "There are 12 of us.", ("12 people are coming.",))
    assert s0.sources(session.last) == {"12 people are coming.": "user"}
    body = session.turn("No wait, 15.", reply="There are 15 of us.", facts=[s0.fact("15 people are coming.")])
    assert s0.sources(body) == {"15 people are coming.": "user"}


@pytest.mark.parametrize("instruction", ["Make that warmer.", "Make it shorter.", "No wait, keep the greeting.", "Make that the last line."])
def test_an_ordinary_instruction_with_the_same_opening_corrects_nothing(client, monkeypatch, instruction):
    old = "We sold 140 tickets for the gala."
    session = _session(client, monkeypatch, "How did ticket sales go?", old, (old,))
    body = session.turn(instruction, reply="We sold 140 tickets for the gala. Thank you!")
    assert s0.sources(body) == {old: "user"} and s0.confirmed(body, old)
    assert _sent_facts(session) == [old]


def test_the_order_of_the_users_words_decides_what_stands(client, monkeypatch):
    packed, booked = "The samples are packed.", "The courier is booked."
    session = _session(client, monkeypatch, "Any update on the samples?", "The samples are packed. The courier is booked.", (packed, booked))
    body = session.turn("The courier is not booked after all, take that out.", reply="The samples are packed.", facts=[s0.fact(packed)])
    assert s0.sources(body) == {packed: "user"}
    assert _sent_facts(session) == [packed]                # withheld in the turn that took it back
    # Taken back, and a model that says it again: not the user's fact, and the user is told.
    body = session.turn("Make it friendlier.", reply="Good news, the samples are packed and the courier is booked!",
                        facts=[s0.fact(packed), s0.fact(booked)])
    assert s0.source_of(body, booked) in ("assumed", "absent")
    assert s0.notes_with(body, "took back")
    # Said again by the user: theirs again, and sent again from the next turn on.
    again = "The courier is booked for Thursday."
    body = session.turn("Actually the courier is booked after all, for Thursday.", reply="The samples are packed and the courier is booked for Thursday.",
                        facts=[s0.fact(packed), s0.fact(again)])
    assert s0.source_of(body, again) == "user" and s0.confirmed(body, again)
    session.turn("Make it shorter.", reply="Samples packed, courier booked for Thursday.")
    assert {packed, again} <= set(_sent_facts(session))
    # And taken back a second time.
    body = session.turn("Sorry, the courier is not booked.", reply="The samples are packed.", facts=[s0.fact(packed)])
    assert s0.source_of(body, again) == "absent" and not s0.confirmed(body, booked)
    session.turn("Make it shorter.", reply="Samples packed.")
    assert _sent_facts(session) == [packed]


def test_leaving_a_fact_out_of_the_reply_does_not_make_it_untrue(client, monkeypatch):
    packed, booked = "The samples are packed.", "The courier is booked."
    session = _session(client, monkeypatch, "Any update on the samples?", "The samples are packed. The courier is booked.", (packed, booked))
    body = session.turn("Leave the courier out for now.", reply="The samples are packed.", facts=[s0.fact(packed)])
    assert s0.confirmed(body, booked) and s0.confirmed(body, packed)


# ---------- The words themselves ----------

@pytest.mark.parametrize("sentence, kinds", [
    ("Tuesday no longer works, forget Tuesday.", [(ci.UNCLEAR, "Tuesday")]),
    ("The quote was for the old flat, scrap what I said about the quote.", [(ci.WITHDRAW, "the quote")]),
    ("If they call, ignore the invoice.", []),               # a condition, not a withdrawal
    ("When you reply, leave out the price.", []),
    ("Thanks, forget it.", []),
])
def test_a_take_back_after_a_comma_is_read_unless_it_is_conditional(sentence, kinds):
    assert [(found.kind, found.topic) for found in ci.take_backs(sentence)] == kinds


@pytest.mark.parametrize("sentence, pointing", [
    ("Ignore that, I mixed something up.", True),
    ("I got something wrong.", True),
    ("I made a mistake.", True),
    ("They mixed something up.", False),
    ("The supplier made a mistake.", False),
    ("I mixed the two batches of paint.", False),
])
def test_only_the_users_own_slip_points_back_at_what_they_said(sentence, pointing):
    found = ci.take_backs(sentence)
    assert bool(found and found[0].points_back and found[0].kind == ci.WITHDRAW) is pointing or (
        pointing and found and found[0].points_back)
