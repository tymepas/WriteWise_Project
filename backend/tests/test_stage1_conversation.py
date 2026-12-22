"""Stage 1 of the reliability roadmap: development cases written with the repairs (P5-20, P5-02, P5-18).

They add to the Stage 0 cases, which stay frozen. Like those they are development data: written by the agent that
made the repair, with the code in view. They are not independent evidence.

Every session case goes through POST /api/conversation/turn with a scripted model. No provider is called.
"""
import pytest
from fastapi.testclient import TestClient

import conversation_instructions as ci
import conversation_studio as cs
import server
import stage0_support as s0

RECEIVED = "Any progress on the roof terrace?"
INTENT = "The fire inspection is done and the railings are ordered."
FIRE, RAILINGS = "The fire inspection is done", "The railings are ordered"


@pytest.fixture
def client():
    return TestClient(server.app)


def _session(client, monkeypatch, intent=INTENT, facts=(FIRE, RAILINGS), received=RECEIVED):
    session = s0.Session(client, monkeypatch, received, intent)
    session.turn(reply="Noted.", facts=[s0.fact(text) for text in facts])
    return session


def _status(body, text):
    return next((f.get("status") for f in body["facts"] if f["text"] == text), "absent")


# ---------- P5-20: whose "no" it is ----------

def _done(client, monkeypatch, reply):
    body = s0.one_turn(client, monkeypatch, "Hello, do you have any news for me?", ["Reply politely."], reply=reply)
    return s0.notes_with(body, s0.DONE_NOTE)


@pytest.mark.parametrize("reply", [
    "To date, nothing has been shipped.",
    "As no decision has been made, we cannot say more.",
    "Neither parcel has been sent.",
    "Unfortunately no refund has been issued so far.",
    "Not one of the invoices has been paid.",
    "No one has been informed, and nothing has been signed.",
    "I do not know yet whether the payment has been approved.",   # doubt, as before
    "Your message has been received.",                             # courtesy, as before
])
def test_a_denial_or_a_courtesy_is_not_a_claim_of_finished_work(client, monkeypatch, reply):
    assert not _done(client, monkeypatch, reply)


@pytest.mark.parametrize("reply", [
    "No worries the order has been cancelled.",                    # an interjection, not the subject
    "No fewer than three invoices have been paid.",                # "no fewer than" denies nothing
    "We informed nobody, and the invoice has been paid.",          # the "nobody" belongs to another clause
    "Nothing was sent and the invoice has been paid.",
    "No action is needed your refund has been processed.",         # no comma: read as a claim, the safer mistake
    "No fee has been charged, but your refund has been processed.",  # a denial and then a claim
    "Your refund has been processed and no fee has been charged.",   # a claim and then a denial
    "The order that nobody wanted has been cancelled.",
    "Your refund may have been processed.",                        # a guess is still something nobody told the app
    # Found by the independent review: the negative word is not the subject of "has been".
    "Nobody doubts that the order has been shipped.",
    "Not a problem everything has been arranged.",
    "Nothing to worry about the order has been shipped.",
    "None other than our director has been informed.",
    "No small effort has been made.",
])
def test_a_claim_of_finished_work_beside_a_negative_word_keeps_its_note(client, monkeypatch, reply):
    assert _done(client, monkeypatch, reply)


def test_the_note_about_finished_work_is_worded_as_what_the_check_knows(client, monkeypatch):
    note = _done(client, monkeypatch, "Your refund has been processed.")[0]
    assert note.startswith("This completed-action claim could not be verified against the information you provided.")
    assert 'Check: "Your refund has been processed."' in note


# ---------- What one sentence asks for ----------

@pytest.mark.parametrize("sentence, expected", [
    ("Actually ignore the fire inspection, that was the other building.", [(ci.WITHDRAW, "the fire inspection", False)]),
    ("Remove the fire inspection, it was a mistake.", [(ci.WITHDRAW, "the fire inspection", False)]),
    ("I take back what I said about the fire inspection.", [(ci.WITHDRAW, "the fire inspection", False)]),
    ("The inspection part is right, but ignore what I said about the railings.", [(ci.WITHDRAW, "the railings", False)]),
    ("Sorry, the fire inspection was the other building.", [(ci.WITHDRAW, "the fire inspection", False)]),
    ("Oops, the inspection was not ours.", [(ci.WITHDRAW, "the inspection", False)]),
    ("Ignore that, I mixed it up.", [(ci.WITHDRAW, "", True)]),
    ("Scratch that.", [(ci.WITHDRAW, "", True)]),
    ("That was wrong.", [(ci.WITHDRAW, "", True)]),
    ("Drop the bit about the fire inspection.", [(ci.OMIT, "the fire inspection", False)]),
    ("Leave the fire inspection out of the reply.", [(ci.OMIT, "the fire inspection", False)]),
    ("Skip the fire inspection in the reply.", [(ci.OMIT, "the fire inspection", False)]),
    ("Leave it out.", [(ci.OMIT, "", True)]),
    ("Scratch the fire inspection.", [(ci.UNCLEAR, "the fire inspection", False)]),
    ("Never mind the fire inspection.", [(ci.UNCLEAR, "the fire inspection", False)]),
    ("I meant the fire inspection.", [(ci.MEANT, "the fire inspection", False)]),
    ("I take that back.", [(ci.WITHDRAW, "", True)]),
    ("Withdraw the offer.", [(ci.UNCLEAR, "the offer", False)]),          # an act towards the recipient, not plainly a correction
    ("It was not ours.", [(ci.WITHDRAW, "", True)]),
])
def test_what_a_sentence_takes_back_or_leaves_out(sentence, expected):
    assert [(found.kind, found.topic, found.points_back) for found in ci.take_backs(sentence)] == expected


@pytest.mark.parametrize("sentence", [
    "They ignore our reminders.",
    "Mention the scratch on the door.",
    "Tell them not to ignore the reminders.",
    "Say that we cannot disregard the late rent.",
    "Don't forget to thank them.",
    "Ask them to disregard the earlier invoice.",
    "The landlord said to ignore the crack in the wall.",
    "Make it shorter and drop the greeting.",
    "Add that ignoring reminders has consequences.",
    "It is wrong of them to ignore three reminders.",
    "Actually make it warmer.",
    "We charged him twice by mistake.",                  # tells what happened; takes nothing back
    "The meeting was in the other building.",            # a new fact, not a correction
    "The invoice was wrong.",                            # about their invoice, read where facts are compared
    "The fire inspection is not done, that was wrong.",  # denies in so many words: read where facts are compared
    "Can we ignore the fire inspection?",
    "Do not mention the fire inspection.",               # a lasting limit, handled as one
    "They are wrong about the rent.",
    "Sorry, wrong file.",                                # names nothing the user said
    "Not ours to decide.",                               # about who decides, not about a fact
    "Remove the last sentence.",                         # an edit to one place
    "It was a mistake to promise Friday.",               # about a promise: read by the commitment checks
    "Drop them a line about the invoice.",
    # Found by the independent review: about the draft or about somebody else, as far as anybody can tell.
    "Forget that.",
    "Forget it.",
    "Never mind.",
    "Scratch that, make it shorter.",
    "That was wrong of them.",
])
def test_an_ordinary_sentence_takes_nothing_back(sentence):
    assert ci.take_backs(sentence) == ()


# ---------- An unclear withdrawal: nothing deleted, nothing confirmed, asked once ----------

def test_ignore_that_after_two_facts_keeps_both_waiting_and_asks_once(client, monkeypatch):
    session = _session(client, monkeypatch)
    body = session.turn("Ignore that, I mixed it up.", reply="Noted.")
    assert {text: (s0.source_of(body, text), _status(body, text)) for text in (FIRE, RAILINGS)} == {
        FIRE: ("user", "unconfirmed"), RAILINGS: ("user", "unconfirmed")}
    assert all(f.get("reason") == "unclear_withdrawal" for f in body["facts"])
    assert len(s0.notes_with(body, "I couldn't confidently identify which fact you wanted to withdraw")) == 1
    later = session.turn("Make it a little warmer.", reply="Noted.")
    assert session.sent(-1)["facts"] == []                                 # not given to the model as facts
    assert not s0.notes_with(later, "I couldn't confidently")              # and the question is not repeated
    assert {_status(later, FIRE), _status(later, RAILINGS)} == {"unconfirmed"}


@pytest.mark.parametrize("answer", [
    "I meant the fire inspection.",
    "The fire inspection is not done, that was wrong.",
    "Ignore the fire inspection, it was the other building.",
])
def test_saying_which_one_was_meant_takes_that_one_back_and_confirms_the_other(client, monkeypatch, answer):
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    body = session.turn(answer, reply="Noted.")
    assert s0.source_of(body, FIRE) in ("absent", "assumed")
    assert s0.confirmed(body, RAILINGS) and _status(body, RAILINGS) is None
    session.turn("Make it a little warmer.", reply="Noted.")
    assert [f["text"] for f in session.sent(-1)["facts"]] == [RAILINGS]


def test_saying_a_waiting_fact_again_confirms_that_fact_only(client, monkeypatch):
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    body = session.turn("The railings are ordered, that part is right.", reply="Noted.")
    assert s0.confirmed(body, RAILINGS)
    assert (s0.source_of(body, FIRE), _status(body, FIRE)) == ("user", "unconfirmed")


@pytest.mark.parametrize("answer", ["Both facts are right.", "Keep everything.", "I meant the draft, not the facts.", "Both are correct, use them."])
def test_saying_that_nothing_was_meant_releases_the_waiting_facts(client, monkeypatch, answer):
    """Found by the independent review: these answers left the facts waiting for good."""
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    body = session.turn(answer, reply="Noted.")
    assert s0.confirmed(body, FIRE) and s0.confirmed(body, RAILINGS)
    assert not s0.notes_with(body, "I couldn't confidently")


@pytest.mark.parametrize("instruction", ["Forget it.", "Scratch that, make it shorter.", "That was wrong of them.", "Never mind, keep it as it was."])
def test_words_about_the_draft_leave_the_facts_alone(client, monkeypatch, instruction):
    """Found by the independent review: each of these made both facts wait."""
    session = _session(client, monkeypatch)
    body = session.turn(instruction, reply="Noted.")
    assert s0.confirmed(body, FIRE) and s0.confirmed(body, RAILINGS)


def test_what_was_taken_back_is_not_given_to_the_model_in_the_very_turn(client, monkeypatch):
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    assert session.sent(-1)["facts"] == []
    session = _session(client, monkeypatch)
    session.turn("Actually ignore the fire inspection, that was the other building.", reply="The railings are ordered.")
    assert [f["text"] for f in session.sent(-1)["facts"]] == [RAILINGS]


def test_an_unrelated_withdrawal_does_not_settle_the_question(client, monkeypatch):
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    body = session.turn("Forget the parking fee, that was wrong.", reply="Noted.")
    assert {_status(body, FIRE), _status(body, RAILINGS)} == {"unconfirmed"}


def test_scratch_with_no_reason_asks_whether_it_is_wrong_or_only_left_out(client, monkeypatch):
    session = _session(client, monkeypatch)
    body = session.turn("Scratch the fire inspection.", reply="The railings are ordered.",
                        facts=[s0.fact(RAILINGS)], ledger_changes=[s0.removed(FIRE)])
    assert (s0.source_of(body, FIRE), _status(body, FIRE)) == ("user", "unconfirmed")   # not deleted although the model tried
    assert s0.confirmed(body, RAILINGS)
    assert s0.notes_with(body, "is wrong or should only be left out of the reply")
    assert not s0.notes_with(body, s0.KEPT_NOTE)


def test_leave_it_out_as_the_answer_keeps_the_fact_as_the_users(client, monkeypatch):
    session = _session(client, monkeypatch)
    session.turn("Scratch the fire inspection.", reply="The railings are ordered.")
    body = session.turn("Leave it out.", reply="The railings are ordered.")
    assert s0.confirmed(body, FIRE)


def test_it_was_wrong_as_the_answer_takes_the_fact_back(client, monkeypatch):
    session = _session(client, monkeypatch)
    session.turn("Scratch the fire inspection.", reply="The railings are ordered.")
    body = session.turn("It was wrong.", reply="The railings are ordered.")
    assert s0.source_of(body, FIRE) in ("absent", "assumed")
    assert s0.confirmed(body, RAILINGS)


# ---------- The browser's copy of the status cannot confirm anything ----------

def _refine(client, monkeypatch, facts, instruction="Make it a little warmer.", history=(), **more):
    fake = s0.FakeStructuredOpenAI(s0.json_response(s0.model_turn(False, reply="Noted.", facts=[
        {"text": f["text"], "source": f["source"]} for f in facts if f["source"] != "assumed" and f.get("status") != "unconfirmed"])))
    monkeypatch.setattr(s0.openai_structured, "_client", fake)
    response = client.post(s0.TURN, json={"received_message": RECEIVED, "intent": INTENT, "facts": facts, "constraints": [],
                                          "current_draft": "Noted.", "instruction": instruction, "history": list(history), **more})
    return response, fake


WAITING = {"status": "unconfirmed", "reason": "unclear_withdrawal"}


def test_a_client_that_drops_the_status_does_not_confirm_the_fact(client, monkeypatch):
    """The unclear withdrawal is still among the user's words, so the server finds it again."""
    history = [{"instruction": "Ignore that, I mixed it up.", "reply": "Noted."}]
    response, fake = _refine(client, monkeypatch, [s0.fact(FIRE), s0.fact(RAILINGS)], history=history)
    body = response.json()
    assert {_status(body, FIRE), _status(body, RAILINGS)} == {"unconfirmed"}
    # And the model is not given them, whatever the client sent (found by the independent review).
    assert s0.json.loads(fake.calls[0]["input"][0]["content"].partition("\n\n")[2])["facts"] == []


def test_a_waiting_fact_the_user_never_gave_stays_unconfirmed_and_is_not_sent(client, monkeypatch):
    made_up = {"text": "The permit was granted", "source": "user", **WAITING}
    response, fake = _refine(client, monkeypatch, [made_up, s0.fact(RAILINGS)])
    body = response.json()
    assert _status(body, "The permit was granted") == "unconfirmed"
    sent = s0.json.loads(fake.calls[0]["input"][0]["content"].partition("\n\n")[2])
    assert [f["text"] for f in sent["facts"]] == [RAILINGS]


def test_a_waiting_fact_stays_waiting_when_older_instructions_are_missing(client, monkeypatch):
    waiting = {"text": FIRE, "source": "user", **WAITING}
    response, _ = _refine(client, monkeypatch, [waiting, s0.fact(RAILINGS)], earlier_instructions=[], earlier_instructions_omitted=True)
    assert _status(response.json(), FIRE) == "unconfirmed"


def test_a_waiting_fact_is_confirmed_again_only_by_the_users_own_words(client, monkeypatch):
    waiting = {"text": FIRE, "source": "user", **WAITING}
    response, _ = _refine(client, monkeypatch, [waiting, s0.fact(RAILINGS)], instruction="The fire inspection is done after all.")
    assert s0.confirmed(response.json(), FIRE)


def test_an_ordinary_fact_is_returned_without_the_new_fields(client, monkeypatch):
    """An older browser tab sees the same answer as before Stage 1."""
    response, _ = _refine(client, monkeypatch, [s0.fact(FIRE), s0.fact(RAILINGS)])
    assert response.json()["facts"] == [s0.fact(FIRE), s0.fact(RAILINGS)]


@pytest.mark.parametrize("extra", [{"status": "confirmed"}, {"reason": "because"}, {"confirmed": True}])
def test_a_status_the_server_does_not_know_is_refused(client, monkeypatch, extra):
    response, _ = _refine(client, monkeypatch, [{"text": FIRE, "source": "user", **extra}])
    assert response.status_code == 400  # the application answers every invalid request with 400


# ---------- Leaving out is not taking back ----------

@pytest.mark.parametrize("instruction", ["Leave the fire inspection out of the reply.", "Skip the fire inspection in the reply."])
def test_leaving_a_fact_out_of_the_reply_is_recorded_as_a_limit(client, monkeypatch, instruction):
    session = _session(client, monkeypatch)
    body = session.turn(instruction, reply="The railings are ordered.")
    assert s0.confirmed(body, FIRE) and s0.confirmed(body, RAILINGS)
    assert "Do not mention the fire inspection" in body["constraints"]


def test_the_note_for_an_omission_says_why_the_fact_was_kept(client, monkeypatch):
    session = _session(client, monkeypatch)
    body = session.turn("Drop the bit about the fire inspection.", reply="The railings are ordered.",
                        facts=[s0.fact(RAILINGS)], ledger_changes=[s0.removed(FIRE)])
    assert s0.confirmed(body, FIRE)
    assert s0.notes_with(body, "you asked to leave it out of the reply, which does not say that it is wrong")
    assert not s0.notes_with(body, s0.KEPT_NOTE)


# ---------- A clear withdrawal ----------

def test_a_clear_withdrawal_is_shown_as_a_removal_whatever_the_model_says(client, monkeypatch):
    session = _session(client, monkeypatch)
    body = session.turn("Actually ignore the fire inspection, that was the other building.", reply="The railings are ordered.",
                        facts=[s0.fact(RAILINGS)])
    assert {"action": "removed", "kind": "fact", "before": FIRE, "after": ""} in body["ledger_changes"]
    assert not s0.notes_with(body, "left out without being asked")


def test_the_senders_statement_is_not_taken_back_by_the_user(client, monkeypatch):
    received = "The fire inspection is done, I am told. Any progress on the railings?"
    session = s0.Session(client, monkeypatch, received, "The railings are ordered.")
    session.turn(reply="Noted.", facts=[s0.fact(FIRE, "sender"), s0.fact(RAILINGS)])
    body = session.turn("Ignore the fire inspection, that was the other building.", reply="Noted.")
    assert s0.source_of(body, FIRE) == "sender"


def test_a_corrected_figure_that_the_reply_still_gives_gets_a_note(client, monkeypatch):
    session = _session(client, monkeypatch, intent="We sold 140 tickets.", facts=("We sold 140 tickets",), received="How did the show go?")
    stale = session.turn("Sorry, it was 104 tickets.", reply="We sold 140 tickets.")
    assert s0.source_of(stale, "We sold 140 tickets") != "user"
    assert s0.quoting(s0.notes_with(stale, "The reply repeats something you took back"), "We sold 140 tickets.")
    session = _session(client, monkeypatch, intent="We sold 140 tickets.", facts=("We sold 140 tickets",), received="How did the show go?")
    right = session.turn("Sorry, it was 104 tickets.", reply="We sold 104 tickets.", facts=[s0.fact("We sold 104 tickets")])
    assert not s0.notes_with(right, "The reply repeats something you took back")
    assert s0.source_of(right, "We sold 104 tickets") == "user"


def test_a_reply_that_denies_the_withdrawn_fact_gets_no_note(client, monkeypatch):
    session = _session(client, monkeypatch)
    body = session.turn("The fire inspection is not done, that was wrong.", reply="The fire inspection is not done yet, but the railings are ordered.")
    assert not s0.notes_with(body, "The reply repeats something you took back")


def test_adding_a_figure_is_not_a_correction(client, monkeypatch):
    session = _session(client, monkeypatch, intent="We sold 140 tickets.", facts=("We sold 140 tickets",), received="How did the show go?")
    body = session.turn("Actually we sold 20 more tickets at the door.", reply="Noted.")
    assert s0.source_of(body, "We sold 140 tickets") == "user"


# ---------- Wording ----------

def test_a_commitment_without_support_is_reported_as_not_matched(client, monkeypatch):
    body = s0.one_turn(client, monkeypatch, "When will it arrive?", ["Reply politely."], reply="We will deliver on Monday.")
    assert s0.notes_with(body, "This commitment could not be matched to your instructions.")
    assert not [m for m in s0.checks(body) if "you did not" in m or "not based on anything" in m]


def test_a_refusal_in_the_users_own_words_is_still_reported_plainly(client, monkeypatch):
    body = s0.one_turn(client, monkeypatch, "When will it arrive?", ["Do not commit to Monday."], reply="We will deliver on Monday.")
    assert s0.notes_with(body, "which you said you do not want to commit to")


def test_the_evidence_based_notes_are_the_ones_the_module_names():
    assert cs.UNMATCHED_NOTE == "This commitment could not be matched to your instructions."
    assert cs.DONE_NOTE.startswith("This completed-action claim could not be verified")
    assert cs.NOT_RECORDED_NOTE.startswith("This commitment could not be verified against your instructions")
    assert cs.UNCLEAR_WITHDRAWAL_NOTE.startswith("I couldn't confidently identify which fact you wanted to withdraw")


# ---------- Found by the second independent review of 20 Dec 2026 (after the repairs of the first) ----------

@pytest.mark.parametrize("answer", [
    "They are not true.", "Both are not correct.", "The facts are not right.", "Those are not the facts.",
    "Everything I said about the fire inspection is not true.",
    "Keep everything short.", "All right, make it shorter.", "All of this must stay polite.", "They are fine with Friday.",
    "Keep the facts out of it.", "They were right to complain.", "Use them sparingly.", "All tenants stay informed.",
    "I doubt the fire inspection is done.",
])
def test_a_denial_or_an_ordinary_instruction_does_not_release_the_waiting_facts(client, monkeypatch, answer):
    """After the first repair each of these confirmed both facts again and sent them to the model."""
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    body = session.turn(answer, reply="Noted.")
    assert not s0.confirmed(body, FIRE) and not s0.confirmed(body, RAILINGS)
    # And the next turn does not hand them to the model.
    session.turn("Make it a little warmer.", reply="Noted.")
    sent = s0.json.loads(session.fake.calls[-1]["input"][0]["content"].partition("\n\n")[2])
    assert sent["facts"] == []


@pytest.mark.parametrize("answer", ["Neither is wrong.", "Don't remove anything.", "Use everything I said.", "All correct, send it.", "Both are right, keep them."])
def test_more_ways_of_saying_that_nothing_was_meant(client, monkeypatch, answer):
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    body = session.turn(answer, reply="Noted.")
    assert s0.confirmed(body, FIRE) and s0.confirmed(body, RAILINGS)


@pytest.mark.parametrize("reply", [
    "None of the items in your second order have been dispatched yet.",
    "Neither of the two parcels you asked about has been sent.",
    "No one from our team has been assigned yet.",
    "Nothing that you ordered has been shipped.",
])
def test_a_denial_whose_subject_says_which_ones_is_still_a_denial(client, monkeypatch, reply):
    """Flagged as finished work at the baseline, silent after stage 1, flagged again after the first review's repair."""
    assert not _done(client, monkeypatch, reply)


# ---------- Found by the third independent check of 20 Dec 2026 (after the repairs of the second) ----------

@pytest.mark.parametrize("answer", ["Don't change anything.", "Do not change the facts.", "Everything is right except the fire inspection."])
def test_an_answer_that_may_be_about_the_draft_or_leaves_one_fact_out_does_not_confirm_it(client, monkeypatch, answer):
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    assert not s0.confirmed(session.turn(answer, reply="Noted."), FIRE)


@pytest.mark.parametrize("answer", ["Everything I said is right.", "They're both right."])
def test_two_more_plain_answers_release_the_waiting_facts(client, monkeypatch, answer):
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    body = session.turn(answer, reply="Noted.")
    assert s0.confirmed(body, FIRE) and s0.confirmed(body, RAILINGS)


@pytest.mark.parametrize("reply", ["No invoice from your company has been left unpaid.", "Nothing has been overlooked.", "No order has been left undelivered."])
def test_two_negatives_are_a_claim_of_finished_work(client, monkeypatch, reply):
    """Noted at the baseline; silent after the second repair for subjects with "from your company"."""
    assert _done(client, monkeypatch, reply)


# ---------- Found by the fourth independent check of 20 Dec 2026 (after the repairs of the third) ----------

@pytest.mark.parametrize("answer", ["What I said is right but not about the railings.", "What I wrote was true but no longer is.", "They're fine."])
def test_half_an_answer_does_not_release_the_waiting_facts(client, monkeypatch, answer):
    session = _session(client, monkeypatch)
    session.turn("Ignore that, I mixed it up.", reply="Noted.")
    body = session.turn(answer, reply="Noted.")
    assert not (s0.confirmed(body, FIRE) and s0.confirmed(body, RAILINGS))


@pytest.mark.parametrize("reply", [
    "No fee has been withheld from your payout.", "No customer has been denied a refund.", "No complaint has been left without an answer.",
    "No parcel has been delayed.", "Nothing you ordered has been cancelled.", "No question has been left hanging.",
    "Nothing has been held back from the refund.", "No booking has been dropped.", "No invoice has been disputed.",
])
def test_a_no_with_a_harm_is_a_claim_that_all_is_well(client, monkeypatch, reply):
    """Noted at the baseline and silent since stage 1: a regression of the candidate that the first three checks missed."""
    assert _done(client, monkeypatch, reply)
