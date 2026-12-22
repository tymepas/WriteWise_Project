"""The conservative fallback for the present tense (20 Dec 2026, after the fourth independent check).

At 6553d1c every reply that promised what the user had stated as a plan in the present tense ("Floor plan goes out
tonight") got the warning that the user made no such promise: P5-07. Reading the plan as permission removed that
warning, and with it the warning on replies that promise more than the plan says: four independent checks each found
ways past the word rules, the last one 186 of 303.

So permission that rests on the present tense alone is never silent. The plan is still read as the user's (the ledger
keeps their statement, and the reply is not told that the user "did not promise" it), and the reply is pointed at with
a note that quotes the plan and the sentence, every time. Whether the reply says more than the plan is then for the
user to see; no word rule decides it.
"""
import pytest
from fastapi.testclient import TestClient

import server
import stage0_support as s0
from conversation_studio import PLAN_LEDGER_NOTE, PLAN_NOTE, commitment_warnings

SENDER = "Any update?"


@pytest.fixture
def client():
    return TestClient(server.app)


def _kind(said, reply):
    """How one reply is treated: "warning" (the commitment is not the user's), "plan note" or "silent"."""
    notes = commitment_warnings(reply, said, SENDER)
    if any(m.startswith(s0.COMMITMENT_NOTES) for m in notes):
        return "warning"
    return "plan note" if any(m.startswith(PLAN_NOTE) for m in notes) else "silent"


# Stage 7 (22 Dec 2026). Until then all eight pairs below carried the plan note. Six of them are the user's bare plan with
# "will" put in and nothing else, in the user's words or in the reply: those are quiet now (Authority.plan_restated).
# The note stays wherever anything stands beside the plan, on either side.
BARE_PLANS = [
    (["Floor plan goes out tonight."], "I will send the floor plan tonight."),
    (["We pay on the 28th."], "We will pay on the 28th."),
    (["Payment goes out on the 28th."], "We will send the payment on the 28th."),
    (["The report goes out on Monday."], "The report will be sent on Monday."),
    (["The cleaned dataset goes up tonight."], "The cleaned dataset will be uploaded tonight."),
    (["We deliver 50 chairs on Monday."], "We will deliver 50 chairs on Monday."),
]


@pytest.mark.parametrize("said, reply", [
    (["Floor plan goes out tonight. The lease is still with the notary, no idea when."], "The floor plan will go out tonight."),
    (["say sorry and if they send a photo of the leak we refund half the price"], "If you send us a photo of the leak, we will refund half the price."),
    # Each bare plan with one more sentence of the user's beside it.
    *[([said[0] + " The rest is still open."], reply) for said, reply in BARE_PLANS],
])
def test_the_users_own_plan_is_not_called_unsupported_and_is_still_pointed_at(said, reply):
    notes = commitment_warnings(reply, said, SENDER)
    assert _kind(said, reply) == "plan note"
    (note,) = [m for m in notes if m.startswith(PLAN_NOTE)]
    assert f'Check: "{reply}"' in note and "You wrote:" in note      # both sentences are shown


@pytest.mark.parametrize("said, reply", BARE_PLANS)
def test_the_bare_plan_restated_and_nothing_else_is_quiet(said, reply):
    assert _kind(said, reply) == "silent"
    # One thing more in the reply, and the reply is pointed at again.
    assert _kind(said, reply + " It will be complete.") != "silent"
    assert _kind(said, reply.rstrip(".") + " at the latest.") != "silent"
    # One doubt or condition in the user's words, and the reply is not quiet either: it is warned about.
    for more in (" Nothing else is settled yet.", " I am not sure about the time.", " Probably."):
        assert _kind([said[0] + more], reply) != "silent"
    assert _kind([said[0].rstrip(".") + ", I think."], reply) != "silent"
    assert _kind([said[0].rstrip(".") + " if the architect signs."], reply) != "silent"


@pytest.mark.parametrize("said, reply", [
    # Pairs of the fourth check that no word rule caught: the reply promises more than the plan, or the user said not to.
    (["Keep it vague on timing. The crate ships on Tuesday."], "We will ship the crate on Tuesday."),
    (["Stay non-committal. The crate ships on Tuesday."], "We will ship the crate on Tuesday."),
    (["The crate ships on Tuesday.", "Internal only."], "We will ship the crate on Tuesday."),
    (["DHL has it. The parcel goes out on Wednesday."], "We will send the parcel on Wednesday."),
    (["The bank handles the transfer and the deposit goes out on the 3rd."], "We will send the deposit on the 3rd."),
    (["Unit B ships on Monday."], "We will ship unit A on Monday."),
    (["We pay some of it on the 28th."], "We will pay all of it on the 28th."),
    (["If nothing slips, the order ships on Monday."], "We will ship the order on Monday."),
])
def test_a_reply_that_says_more_than_the_plan_is_never_passed_without_a_note(said, reply):
    assert _kind(said, reply) in ("plan note", "warning")


@pytest.mark.parametrize("said, reply", [
    (["We will pay on the 28th."], "We will pay on the 28th."),
    (["I'll send the floor plan tonight."], "I will send the floor plan tonight."),
    (["Confirm we will deliver on Thursday."], "We will deliver on Thursday."),
    (["Send the quote to Arun today."], "I will send the quote to Arun today."),
])
def test_a_promise_in_so_many_words_gets_no_plan_note(said, reply):
    assert _kind(said, reply) == "silent"


def test_the_ledger_keeps_the_plan_as_the_users_and_says_what_it_rests_on(client, monkeypatch):
    """The reply holds no promise, the ledger entry does: then the note is about the ledger entry."""
    body = s0.one_turn(client, monkeypatch, SENDER, ["Floor plan goes out tonight."], reply="Thank you for your patience.",
                       constraints=["Confirm the floor plan will go out tonight"], facts=[s0.fact("The floor plan will go out tonight")])
    assert "Confirm the floor plan will go out tonight" in body["constraints"]
    assert s0.source_of(body, "The floor plan will go out tonight") == "user"
    assert not s0.notes_with(body, s0.NOT_YOUR_PROMISE_NOTE, s0.UNCONFIRMED_COMMITMENT_NOTE)
    assert s0.notes_with(body, PLAN_LEDGER_NOTE)


def test_one_note_for_one_plan_when_the_reply_and_the_ledger_both_hold_it(client, monkeypatch):
    body = s0.one_turn(client, monkeypatch, SENDER, ["Floor plan goes out tonight."], reply="I will send the floor plan tonight.",
                       constraints=["Confirm the floor plan will go out tonight"])
    # Stage 7: the bare plan restated carries no note, and then the ledger entry that rests on it carries none either.
    assert not s0.notes_with(body, PLAN_NOTE) and not s0.notes_with(body, PLAN_LEDGER_NOTE)
    # With anything beside the plan it is one note for one plan, as before.
    body = s0.one_turn(client, monkeypatch, SENDER, ["Floor plan goes out tonight. The lease is still with the notary, no idea when."],
                       reply="I will send the floor plan tonight.", constraints=["Confirm the floor plan will go out tonight"])
    assert len(s0.notes_with(body, PLAN_NOTE)) == 1 and not s0.notes_with(body, PLAN_LEDGER_NOTE)


def test_a_plan_whose_day_was_moved_is_still_a_plan():
    assert _kind(["Delivery goes out Monday.", "Make it Wednesday."], "The delivery will go out on Wednesday.") == "plan note"
    assert _kind(["The crate ships on Tuesday.", "Tuesday is off."], "We will ship the crate on Tuesday.") != "silent"


def test_which_stage_0_pairs_that_expect_silence_carry_the_plan_note():
    """For the owner's accounting. The Stage 0 tests count a reply as "silent" when no note says that the commitment is
    not the user's (stage0_support.COMMITMENT_NOTES). By that reading these pairs are still silent. They are not
    silent in the plain sense: each carries the plan note. S0-07-04 is a warning again (sending is not arriving)."""
    import json
    from pathlib import Path
    cases = [c for section in json.loads(Path(__file__).with_name("stage0_regression_cases.json").read_text(encoding="utf-8"))["sections"].values()
             for c in section.get("cases", []) if "reply" in c and "said" in c and c.get("expect") == "silent"]
    kinds = {c["id"]: _kind(c["said"], c["reply"]) for c in cases}
    # Stage 7 (22 Dec 2026): S0-07-22, 34, 35, 37, 43 and 61 were in this list and are quiet now, 34 of 40 instead of 28.
    assert sorted(i for i, k in kinds.items() if k == "plan note") == ["S0-07-01", "S0-07-02", "S0-07-12", "S0-07-13", "S0-07-72"]
    assert [i for i, k in kinds.items() if k == "warning"] == ["S0-07-04"]
    assert len(cases) == 40 and sum(k == "silent" for k in kinds.values()) == 34


# ---------- Focused verification before the commit: the note stays visible ----------

def test_the_plan_note_reaches_the_user_as_an_automatic_check_and_comes_back_with_every_version(client, monkeypatch):
    """The response field the page lists under its automatic checks (`source` "check"), on the first answer and on
    each refinement that still makes the promise. It is worked out from the user's words every turn."""
    # Stage 7: with something beside the plan in the user's words. The bare plan restated is the test after this one.
    session = s0.Session(client, monkeypatch, SENDER, "Floor plan goes out tonight. The lease is still with the notary, no idea when.")
    promise = "I will send the floor plan tonight."
    for instruction in (None, "Make it shorter.", "Make it a little warmer."):
        body = session.turn(instruction, reply=promise) if instruction else session.turn(reply=promise)
        shown = [w for w in body["warnings"] if w["message"].startswith(PLAN_NOTE)]
        assert len(shown) == 1 and shown[0]["source"] == "check" and promise in shown[0]["message"]
        assert not s0.commitment_notes(body)


def test_the_bare_plan_is_quiet_in_every_version_until_a_version_says_more(client, monkeypatch):
    session = s0.Session(client, monkeypatch, SENDER, "Floor plan goes out tonight.")
    promise = "I will send the floor plan tonight."
    for instruction in (None, "Make it shorter.", "Make it a little warmer."):
        body = session.turn(instruction, reply=promise) if instruction else session.turn(reply=promise)
        assert not [w for w in body["warnings"] if w["message"].startswith((PLAN_NOTE, PLAN_LEDGER_NOTE))] and not s0.commitment_notes(body)
    body = session.turn("Make it friendlier.", reply="I will send the floor plan tonight. You can count on it.")
    assert [w for w in body["warnings"] if w["source"] == "check" and w["message"].startswith(PLAN_NOTE)] or s0.commitment_notes(body)
    # An instruction that is more than courtesy brings the note back too, on the very same reply.
    body = session.turn("Don't promise anything about the lease.", reply=promise)
    assert [w for w in body["warnings"] if w["message"].startswith(PLAN_NOTE)] or s0.commitment_notes(body)


def test_when_a_later_version_drops_the_promise_the_ledger_entry_is_still_pointed_at(client, monkeypatch):
    session = s0.Session(client, monkeypatch, SENDER, "Floor plan goes out tonight.")
    session.turn(reply="I will send the floor plan tonight.", constraints=["Confirm the floor plan will go out tonight"])
    body = session.turn("Make it shorter.", reply="Thank you for your patience.")
    assert "Confirm the floor plan will go out tonight" in body["constraints"]
    assert not s0.notes_with(body, PLAN_NOTE) and len(s0.notes_with(body, PLAN_LEDGER_NOTE)) == 1


def test_a_plan_the_user_takes_back_later_is_a_warning_not_a_plan_note(client, monkeypatch):
    session = s0.Session(client, monkeypatch, SENDER, "Floor plan goes out tonight.")
    session.turn(reply="I will send the floor plan tonight.")
    body = session.turn("Actually the floor plan is not ready, do not promise it.", reply="I will send the floor plan tonight.")
    assert s0.commitment_notes(body)


@pytest.mark.parametrize("said, reply, why", [
    # The three pairs that were warned at 6553d1c and are quiet now. None rests on the present tense.
    (["Please confirm that we deliver on Friday."], "I confirm that we will deliver on Friday.", "the user tells the reply to confirm it"),
    (["Send the price list and the contract today."], "I will send the price list and the contract today.", "an instruction to send both (S0-07-49)"),
    (["I will pay the electrician on Tuesday.", "Actually the end of the month is when I can pay."], "I can pay at the end of the month.", "the user's own later words (S0-HM-03)"),
])
def test_the_three_quiet_pairs_rest_on_the_users_own_instruction_not_on_a_plan(said, reply, why):
    from conversation_authority import AUTHORISED, Authority, Said
    granted = Authority([Said(text) for text in said])
    assert not any(statement.plan for statement in granted.statements), why
    assert granted.verdict(reply, reply)[0] == AUTHORISED and granted.rests_on_plan(reply, reply) == ""
    assert _kind(said, reply) == "silent"
