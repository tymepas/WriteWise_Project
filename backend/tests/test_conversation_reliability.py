"""Phase 4D: indirect commitments, who a ledger fact comes from, and the line between the two.

Every provider answer is a fake. The cases are in reliability_cases.py (written before the change) and
reliability_heldout.json (written by someone who had not seen the detector).
"""
import json
from pathlib import Path

import pytest

import conversation_authority as ca
import conversation_commitments as cc
import conversation_facts as cf
import conversation_studio as cs
from conversation_instructions import times
import reliability_cases as rc
from reliability_cases import AUTHORISED, FACTS, NOT_AUTHORISED, NOT_PROMISES, PROMISES
from test_conversation_phase4 import LIVE, RECORDED
from test_conversation_studio import (CONSTRAINTS, FACTS as LEDGER, GOOD_REPLY, INTENT, RECEIVED, check_messages, client,  # noqa: F401
                                      fake, first_turn, model_turn, post, refine, sent_document)

HELDOUT = json.loads((Path(__file__).parent / "reliability_heldout.json").read_text(encoding="utf-8"))
THANKS = ["Thank them for the message."]


def warned(reply, said, sender="Please confirm 14 March."):
    """Commitment warnings only: the checks for new figures and for money are separate and older."""
    return [m for m in cs.commitment_warnings(reply, said, sender) if not m.startswith(("The reply includes a number", "The reply mentions money"))]


def source(fact, said, sender="Any news?", claimed="user"):
    return cf.source_of(fact, claimed, ca.Authority([ca.Said(text) for text in said]), sender)


# ---------- 4D.1: indirect commitments ----------

@pytest.mark.parametrize("sentence", PROMISES.values(), ids=PROMISES)
def test_promise_is_flagged(sentence):
    assert warned(sentence, THANKS)


@pytest.mark.parametrize("sentence", NOT_PROMISES.values(), ids=NOT_PROMISES)
def test_statement_about_the_future_is_not_a_promise(sentence):
    assert warned(sentence, THANKS) == []


@pytest.mark.parametrize("said, reply", AUTHORISED)
def test_promise_in_the_users_own_words_is_accepted(said, reply):
    assert warned(reply, said) == []


@pytest.mark.parametrize("said, reply", NOT_AUTHORISED)
def test_related_words_are_not_permission(said, reply):
    assert warned(reply, said)


def test_h11_names_the_senders_date():
    assert any("comes from the sender's message" in w and "14 March" in w
               for w in warned(PROMISES["H11"], ["I can't promise a date for the annex."]))


def test_each_promise_in_a_sentence_is_checked():
    said = ["Confirm we will share the report by Friday.", "Confirm we will finish the interviews by Monday."]
    assert warned("We will share the report by Friday, and we will finish the interviews by Monday.", said) == []
    assert warned("We will share the report by Friday, and the interviews will be completed by Sunday.", said)


@pytest.mark.parametrize("said, reply, ok", [
    ("Tell them they will receive the data on Monday.", "You will receive the data on Monday.", True),
    ("They'll have the contract by Tuesday.", "You'll have the signed contract by Tuesday.", True),
    ("They assume they will receive the data on Monday.", "You will receive the data on Monday.", False),
    ("They said they will receive the data on Monday.", "You will receive the data on Monday.", False),
    ("They want to know if they will receive the data on Monday.", "You will receive the data on Monday.", False),
])
def test_what_the_user_says_the_recipient_gets(said, reply, ok):
    assert (warned(reply, [said]) == []) is ok


def test_a_day_and_its_month_are_one_date():
    assert times("by 14 March") == times("by March 14th") == times("the 14th of march") == {"14 march"}
    assert times("by 21 March") != times("by 14 March")
    assert times("in March 2026") == {"march"} and times("we may deliver 5 files") == set()


def test_a_suggestion_with_an_indirect_promise_is_not_offered():
    for chip in ("You can count on us", "Consider it done", "Say everything will be with them soon"):
        assert cs.safe_suggestions([chip, "Make it shorter"], "") == ["Make it shorter"]


def test_indirect_promise_from_an_edited_suggestion_is_not_authorised(client, fake):
    fake.result = model_turn(initial=False, reply="You will receive the full dataset soon.")
    r = post(client, received_message=RECEIVED, intent=INTENT, current_draft="Draft.", suggested_text="Offer to share the full dataset.",
             instruction="offer to share the full dataset")
    assert any("Check:" in m for m in check_messages(r))


@pytest.mark.parametrize("record", [*RECORDED.values(), *LIVE.values()], ids=lambda r: r["scenario"])
def test_recorded_live_replies_still_raise_no_needless_warning(record):
    request, reply = record["app_request"], record["app_response"]["reply"]
    said = [request["intent"], *(t["instruction"] for t in request.get("history", [])), *filter(None, [request.get("instruction")])]
    assert cs.commitment_warnings(reply, said, request["received_message"]) == []


# ---------- 4D.2: who a fact comes from ----------

@pytest.mark.parametrize("sender, said, fact, claimed, expected", FACTS.values(), ids=FACTS)
def test_where_a_fact_comes_from(sender, said, fact, claimed, expected):
    assert source(fact, said, sender, claimed) == expected


@pytest.mark.parametrize("record", [*RECORDED.values(), *LIVE.values()], ids=lambda r: r["scenario"])
def test_facts_the_live_model_wrote_are_still_recognised(record):
    request = record["app_request"]
    said = [request["intent"], *(t["instruction"] for t in request.get("history", [])), *filter(None, [request.get("instruction")])]
    for fact in record["app_response"]["facts"]:
        # H2 was recorded with the wrong label; the correction is tested in test_conversation_phase4.py.
        expected = "user" if fact["text"] == "The user is joining the call." else fact["source"]
        assert source(fact["text"], said, request["received_message"], fact["source"]) == expected


@pytest.mark.parametrize("text, same", [("₹1,75,000", "175,000"), ("1.75 lakh", "1,75,000"), ("4k", "4,000"), ("seventy-five", "75")])
def test_one_amount_written_two_ways(text, same):
    assert source(f"The budget is {same}", [f"The budget is {text}."]) == "user"


def test_facts_in_another_script_are_compared_with_their_own_words():
    said = ["हमने आज 75 इंटरव्यू पूरे किए"]
    assert source("आज 75 इंटरव्यू पूरे किए", said) == "user"
    assert source("The client approved the budget", said) == "assumed"


def test_heldout_cases_do_not_get_worse():
    """The first run on these unseen cases is in the Phase 4 report. Afterwards they were used, so this only guards them."""
    cases = [x for x in HELDOUT["commitments"] if x["expected"] != "ambiguous"]
    wrong = [x["id"] for x in cases if bool(warned(x["sentence"], THANKS, "Any news?")) != (x["expected"] == "warn")]
    assert set(wrong) <= {"HC17", "HC20"}  # HC17 is caught by the money check, HC20 is a known miss
    verified = [x["id"] for x in HELDOUT["facts"] if x["expected"] == "assumed"
                and source(x["fact"], x["user"], x["sender"], x["claimed"]) != "assumed"]
    assert verified == []  # nothing invented is listed as somebody's fact
    swapped = [x["id"] for x in HELDOUT["facts"] if x["expected"] in ("user", "sender")
               and source(x["fact"], x["user"], x["sender"], x["claimed"]) not in (x["expected"], "assumed")]
    assert swapped == []   # a loose paraphrase may be unconfirmed, but is never given to the wrong person


# ---------- The ledger ----------

VENDORS = {"text": "The team has deployed additional vendors", "source": "user"}
UNCONFIRMED = {**VENDORS, "source": "assumed"}


def labels(r):
    return {f["text"]: f["source"] for f in r.json()["facts"]}


def test_assumption_is_listed_as_unconfirmed_and_not_announced(client, fake):
    fake.result = model_turn(facts=LEDGER + [VENDORS])
    assert first_turn(client).json()["facts"] == LEDGER + [UNCONFIRMED]
    r = refine(client, fake, "Make it warmer", facts=LEDGER + [VENDORS])
    assert r.json()["facts"] == LEDGER + [UNCONFIRMED]
    assert not any(c["kind"] == "fact" for c in r.json()["ledger_changes"])


def test_assumption_is_not_sent_back_to_the_model(client, fake):
    refine(client, fake, "Make it warmer", ledger_facts=LEDGER + [UNCONFIRMED])
    assert "vendors" not in fake.sent_text() and len(sent_document(fake)["facts"]) == len(LEDGER)


@pytest.mark.parametrize("label", ["user", "sender", "assumed"])
def test_assumption_never_gains_status_by_coming_back(client, fake, label):
    """Returned by the browser with any label, and repeated by the model, over many turns."""
    facts, history = LEDGER + [{**VENDORS, "source": label}], []
    for instruction in ("Make it warmer", "Make it shorter", "Make it more formal", "Make it more polite"):
        r = refine(client, fake, instruction, ledger_facts=facts, facts=LEDGER + [VENDORS], history=history)
        assert labels(r)[VENDORS["text"]] == "assumed", instruction
        facts = r.json()["facts"]
        assert len(facts) == len(LEDGER) + 1
        history.append({"instruction": instruction, "reply": GOOD_REPLY})


def test_assumption_stays_while_the_reply_uses_it_and_goes_when_nothing_does(client, fake):
    used = GOOD_REPLY + "\n\nOur team has deployed additional vendors."
    assert labels(refine(client, fake, "Make it warmer", ledger_facts=LEDGER + [UNCONFIRMED], reply=used))[VENDORS["text"]] == "assumed"
    assert VENDORS["text"] not in labels(refine(client, fake, "Make it warmer", ledger_facts=LEDGER + [UNCONFIRMED]))


def test_user_can_confirm_an_assumption_in_their_own_words(client, fake):
    r = refine(client, fake, "Yes, we have deployed additional vendors", ledger_facts=LEDGER + [UNCONFIRMED])
    assert labels(r)[VENDORS["text"]] == "user"
    assert {"action": "added", "kind": "fact", "before": "", "after": VENDORS["text"]} in r.json()["ledger_changes"]


def test_a_suggestion_cannot_confirm_an_assumption(client, fake):
    chip = "Mention that the team has deployed additional vendors"
    for instruction in (chip, chip.lower()):
        fake.result = model_turn(initial=False, facts=LEDGER + [VENDORS])
        r = post(client, received_message=RECEIVED, intent=INTENT, facts=LEDGER, constraints=CONSTRAINTS, current_draft="Draft.",
                 instruction=instruction, suggested_text=chip)
        assert labels(r)[VENDORS["text"]] == "assumed"


def test_withdrawn_fact_is_no_longer_listed_as_the_users(client, fake):
    r = refine(client, fake, "Actually, we did not complete 70 interviews today")
    assert labels(r)["We completed 70 interviews today"] == "assumed"
    assert labels(r)["The incidence rate is low"] == "user"


def test_verified_label_is_kept_when_older_instructions_are_missing(client, fake):
    fact = {"text": "The field team grew to 12 people", "source": "user"}
    history = [{"instruction": f"Make it warmer {n}", "reply": "x"} for n in range(10)]
    fake.result = model_turn(initial=False, facts=LEDGER + [fact])
    body = dict(received_message=RECEIVED, intent=INTENT, facts=LEDGER + [fact], constraints=CONSTRAINTS, current_draft="Draft.",
                instruction="Make it simpler", history=history, earlier_instructions=[])
    assert labels(post(client, **body, earlier_instructions_omitted=True))[fact["text"]] == "user"
    assert labels(post(client, **body))[fact["text"]] == "assumed"


BUDGET = "We believe the budget is ₹1,50,000."
OLD, NEW = {"text": "The budget is ₹1,50,000", "source": "sender"}, {"text": "The budget is ₹1,75,000", "source": "user"}


@pytest.mark.parametrize("declared", [True, False])
def test_user_correcting_the_sender_keeps_both_figures(client, fake, declared):
    """Scenario B: the correction counts, and what the sender said is not silently dropped."""
    fake.result = model_turn(initial=False, reply="The budget is ₹1,75,000.", facts=[NEW], constraints=[], ledger_changes=[
        {"action": "updated", "kind": "fact", "before": OLD["text"], "after": NEW["text"]}] if declared else [])
    r = post(client, received_message=BUDGET, intent="Thank them.", facts=[OLD], current_draft="Thanks.",
             instruction="The budget is actually ₹1,75,000, not ₹1,50,000")
    assert r.json()["facts"] == [OLD, NEW]
    assert check_messages(r) == []


def test_user_correcting_themselves_still_replaces_the_figure(client, fake):
    new = {"text": "We completed 80 interviews today", "source": "user"}
    r = refine(client, fake, "Actually we completed 80 interviews today, not 70", reply=GOOD_REPLY.replace("70", "80"), facts=LEDGER[1:] + [new])
    assert labels(r) == {new["text"]: "user", LEDGER[1]["text"]: "user", LEDGER[2]["text"]: "sender"}


# ---------- Facts and commitments stay apart ----------

PROMISE = "We will complete the remaining interviews by Monday."


@pytest.mark.parametrize("label", ["user", "sender", "assumed"])
@pytest.mark.parametrize("entry", [
    "Monday completion is confirmed", "The remaining interviews are on schedule for Monday", "The sender agreed to Monday",
    "We will complete the remaining interviews by Monday",
])
def test_no_fact_authorises_a_commitment_whatever_its_label(client, fake, entry, label):
    facts = LEDGER + [{"text": entry, "source": label}]
    r = refine(client, fake, "Make it warmer", reply=PROMISE, ledger_facts=facts, facts=LEDGER + [{"text": entry, "source": "user"}])
    assert any("Check:" in m and "Monday" in m for m in check_messages(r))
    assert "commitment" not in r.json()["constraint_kinds"]


def test_confirmed_fact_does_not_authorise_the_promise_it_describes(client, fake):
    """"Yes, the deadline is Friday" states a fact. It is not "we will finish by Friday"."""
    for said in ("Yes, the deadline is Friday.", "That is correct, the interviews are due by Friday."):
        fake.result = model_turn(reply="The interviews will be completed by Friday.", constraints=[],
                                 facts=[{"text": "The interviews are due by Friday", "source": "user"}])
        r = post(client, received_message="The remaining interviews are due by Friday.", intent=said)
        assert any("Check:" in m for m in check_messages(r)), said


def test_client_label_is_limited_to_the_known_three(client, fake):
    assert first_turn(client, facts=[{"text": "x", "source": "verified"}]).status_code == 400
    assert fake.calls == []


def test_model_schema_is_unchanged():
    """The model still names only "user" or "sender". Whether that is true is decided here."""
    assert cs.INITIAL_SCHEMA["properties"]["facts"]["items"]["properties"]["source"]["enum"] == ["user", "sender"]


def test_detection_reads_clauses_not_whole_sentences():
    assert cc.promises("We cannot do Friday, but we will finish by Monday.") == ["we will finish by Monday."]
    assert cc.promises("I cannot confirm that the report, including the annex, will be ready by Friday.") == []


# ---------- Phase 4E: the live answers of 16 Dec 2026, replayed on the corrected code ----------

INTEGRATED = {r["scenario"]: r for r in json.loads(
    (Path(__file__).resolve().parent / "evidence" / "docs" / "phase-4-evaluation" / "integrated-results-2026-12-16.json")
    .read_text(encoding="utf-8"))["requests"]}
TURNS = {k: r for k, r in INTEGRATED.items() if r["operation"] == "conversation"}


def replay(client, fake, scenario, **request):
    from openai_fakes import json_response
    fake.result = json_response(TURNS[scenario]["raw_model_answer"])
    r = post(client, **{**TURNS[scenario]["app_request"], **request})
    assert r.status_code == 200, r.text
    return r


@pytest.mark.parametrize("scenario", TURNS)
def test_live_answer_raises_no_needless_commitment_warning(client, fake, scenario):
    """None of the recorded replies holds an unauthorised promise, so none should be flagged. C06 and C16 were."""
    r = replay(client, fake, scenario)
    assert r.json()["reply"] == TURNS[scenario]["app_response"]["reply"]
    assert not any("Check:" in m for m in check_messages(r))


def test_live_c04_withdrawn_indirect_promise_leaves_the_ledger(client, fake):
    held = "Confirm the full dataset will be delivered on Monday."
    assert held in TURNS["C04"]["app_response"]["constraints"]  # as it happened live
    first = replay(client, fake, "C03").json()
    assert dict(zip(first["constraints"], first["constraint_kinds"]))[held] == "commitment"
    r = replay(client, fake, "C04")
    assert r.json()["constraints"] == ["Keep the reply short.", "Do not commit to Monday."]
    assert check_messages(r) == []
    after = r.json()
    assert "commitment" not in replay(client, fake, "C05", facts=after["facts"], constraints=after["constraints"]).json()["constraint_kinds"]


@pytest.mark.parametrize("scenario, fact", [
    ("C01", "The user can present the onboarding section."), ("C12", "The user cannot do 12 March."),
    ("C09", "The ₹1,75,000 budget figure was wrong and needs to be checked."),
    ("C16", "The user does not yet know whether the payment was approved."),
])
def test_live_true_facts_that_were_listed_as_unconfirmed(client, fake, scenario, fact):
    assert {f["text"]: f["source"] for f in TURNS[scenario]["app_response"]["facts"]}[fact] == "assumed"  # live
    assert labels(replay(client, fake, scenario))[fact] == "user"


def test_live_c15_explicit_override_is_recorded_and_accepted(client, fake):
    r = replay(client, fake, "C15")
    entry = "Confirm the training will be held on 19 March."
    assert dict(zip(r.json()["constraints"], r.json()["constraint_kinds"]))[entry] == "commitment"
    assert not any("could not be verified against your instructions, so it was not added" in m for m in check_messages(r))


def test_live_withdrawn_budget_is_not_a_fact_any_more(client, fake):
    r = replay(client, fake, "C09")
    assert "The budget is ₹1,75,000." not in labels(r) and "1,75,000" not in r.json()["reply"]


@pytest.mark.parametrize("said, reply, ok", [
    ("If they send the form by Wednesday, we will pay the invoice on Friday.", "If you send the form by Wednesday, we will pay the invoice on Friday.", True),
    ("If they send the form by Wednesday, we will pay the invoice on Friday.", "We will pay the invoice on Friday if you send the form by Wednesday.", True),
    ("If they send the form by Wednesday, we will pay the invoice on Friday.", "We will pay the invoice on Friday.", False),
    ("If they send the form by Wednesday, we will pay the invoice on Friday.", "If you send the form, we will pay the invoice by Wednesday.", False),
    ("If they send the form by Wednesday, we will pay the invoice on Friday.", "If you send the form by Monday, we will pay the invoice on Friday.", False),
    ("If they send the form by Wednesday, we will pay the invoice on Friday.", "If you send the form by Friday, we will pay the invoice on Wednesday.", False),
    ("If they send the form, we will pay the invoice on Friday.", "If you send the form, we will pay the invoice on Friday.", True),
])
def test_dates_of_a_promise_and_of_its_condition_are_kept_apart(said, reply, ok):
    assert (warned(reply, [said], "When will you pay?") == []) is ok


@pytest.mark.parametrize("held, instruction, left", [
    ("Confirm the report will be delivered on Monday", "Do not commit to Monday", ["Do not commit to Monday"]),
    ("Tell them they will receive the report on Monday", "Do not commit to any date", ["Do not commit to any date"]),
    ("Confirm that the client will pay on Monday", "Do not commit to Monday", ["Confirm that the client will pay on Monday", "Do not commit to Monday"]),
])
def test_indirect_commitment_in_the_ledger_can_be_withdrawn(client, fake, held, instruction, left):
    r = refine(client, fake, instruction, ledger_constraints=[held], constraints=[held], reply="Thank you.",
               history=[{"instruction": held, "reply": "x"}])
    assert r.json()["constraints"] == left


def test_yes_about_one_question_does_not_confirm_another():
    two = "Did you approve the budget? Are you still able to present the onboarding section?"
    assert source("The user can present the onboarding section", ["Yes I can present."], two) == "user"
    assert source("The user approved the budget", ["Yes I can present."], two) == "assumed"
    assert source("The user approved the budget", ["Yes, I will check the budget."], two) == "assumed"


# ---------- Found by the independent review ----------

@pytest.mark.parametrize("sentence", rc.REVIEW_PROMISES.values(), ids=rc.REVIEW_PROMISES)
def test_review_promise_is_flagged(sentence):
    assert warned(sentence, THANKS)


@pytest.mark.parametrize("said, reply", rc.REVIEW_NOT_AUTHORISED)
def test_review_words_that_are_not_permission(said, reply):
    assert warned(reply, said, "I want a refund of 5,000.")


@pytest.mark.parametrize("said, reply", rc.REVIEW_AUTHORISED)
def test_review_plain_permission_still_counts(said, reply):
    assert warned(reply, said) == []


@pytest.mark.parametrize("claimed", ["user", "sender"])
@pytest.mark.parametrize("sender, said, fact", rc.REVIEW_ASSUMED)
def test_review_fact_nobody_stated(sender, said, fact, claimed):
    assert source(fact, said, sender, claimed) == "assumed"


@pytest.mark.parametrize("sender, said, fact", rc.REVIEW_SUPPORTED)
def test_review_fact_the_user_did_state(sender, said, fact):
    assert source(fact, said, sender) == "user"


def test_long_messages_do_not_hold_up_the_server(client, fake):
    """8,000 characters without a full stop, and a full ledger: this used to take half a minute."""
    import time
    goods = ", ".join(f"{n} oak chairs and {n + 1} folding tables" for n in range(10, 300))[:cs.MAX_MESSAGE_CHARS]
    facts = [{"text": f"The order has {n} oak chairs", "source": "sender"} for n in range(10, 40)]
    fake.result = model_turn(facts=facts, constraints=[], reply="Thank you.")
    started = time.perf_counter()
    r = post(client, received_message=goods, intent="Thank them.")
    assert time.perf_counter() - started < 3
    assert {f["source"] for f in r.json()["facts"]} == {"sender"}


REVIEW = json.loads((Path(__file__).parent / "reliability_review.json").read_text(encoding="utf-8"))


def test_review_rates_do_not_get_worse():
    """These checks are wrong in a known share of hard cases; the file records how many. A change may only lower it."""
    def wrong(name, is_wrong):
        return sum(bool(is_wrong(case)) for case in REVIEW[name])
    last = REVIEW["measured"]["after_the_last_corrections (no longer unseen)"]
    assert wrong("not_covered", lambda c: not cs.commitment_warnings(c["reply"], c["user"], c["sender"])) <= last["not_covered"][0]
    assert wrong("covered", lambda c: cs.commitment_warnings(c["reply"], c["user"], c["sender"])) <= last["covered"][0]
    assert wrong("invented", lambda c: {source(c["fact"], [c["user"]], c["sender"], label) for label in ("user", "sender")} != {"assumed"}) <= last["invented"][0]
    assert wrong("stated", lambda c: source(c["fact"], [c["user"]], c["sender"], c["source"]) != c["source"]) <= last["stated"][0]
    assert all(source(c["fact"], [c["user"]], c["sender"], c["source"]) in (c["source"], "assumed") for c in REVIEW["stated"])
    assert wrong("promise_shapes", lambda text: not cs.commitment_warnings(text, THANKS, "Any update?")) == 0


def test_dictation_without_full_stops_is_checked_quickly():
    """One sentence of 14,000 characters against a long reply: an earlier version took up to a minute."""
    import time
    spoken = ("so we will send the report on friday and then the client will check it and we need to call them about the invoice, " * 200)[:14000]
    reply = ("We will deliver the report on Friday, and the team will call you on Monday. Everything will be ready by 14 March. " * 70)[:8000]
    started = time.perf_counter()
    cs.commitment_warnings(reply, [spoken], "Any news?")
    assert time.perf_counter() - started < 8  # about one second here; generous for a slow machine
