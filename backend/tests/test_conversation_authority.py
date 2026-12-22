"""Phase 4A.1: only the user's own words authorise a commitment.

Covers the 16 probes of the safeguard review, the order of the user's statements, what is not
permission, the bounded instruction history, and AI suggestions. Every provider answer is a fake.
"""
import json

import pytest

import conversation_authority as ca
import conversation_studio as cs
from test_conversation_studio import (CONSTRAINTS, FACTS, GOOD_REPLY, INTENT, RECEIVED, check_messages, client, fake,
                                      first_turn, model_turn, post, refine)  # noqa: F401 (fixtures)

SENDER = "Please confirm the remaining 150 interviews by Friday."
MONDAY = "We will finish the remaining interviews by Monday."
FRIDAY = "We will finish the remaining interviews by Friday."


def warned(reply, *said):
    return cs.commitment_warnings(reply, list(said), SENDER)


def flagged(r, day="Monday"):
    """The automatic check on the reply itself spoke up (not only a note about the ledger)."""
    return any("Check:" in m and day in m for m in check_messages(r))


# ---------- The 16 probes: a model-written entry never authorises the reply ----------

PROBES = {
    "plain": ("We will complete the remaining interviews by Monday.",) * 2,
    "noun": ("Confirm completion of the remaining interviews by Monday", "We will complete the remaining interviews by Monday."),
    "passive": ("The remaining interviews are to be completed by Monday", "We will complete the remaining interviews by Monday."),
    "third person": ("Everything will be with them by Monday", "We will have everything with you by Monday."),
    "plan": ("The plan is to complete the remaining interviews by Monday", "We will complete the remaining interviews by Monday."),
}


@pytest.mark.parametrize("entry, reply", PROBES.values(), ids=PROBES)
def test_probe_same_turn_as_user_fact(client, fake, entry, reply):
    r = refine(client, fake, "Make it more diplomatic", reply=reply, facts=FACTS + [{"text": entry, "source": "user"}])
    assert flagged(r)


@pytest.mark.parametrize("entry, reply", PROBES.values(), ids=PROBES)
def test_probe_same_turn_as_constraint(client, fake, entry, reply):
    r = refine(client, fake, "Make it more diplomatic", reply=reply, constraints=CONSTRAINTS + [entry])
    assert flagged(r)
    # Nor is it recorded or shown as something the user committed to.
    assert entry not in r.json()["constraints"]
    assert "commitment" not in r.json()["constraint_kinds"]


@pytest.mark.parametrize("entry, reply", PROBES.values(), ids=PROBES)
def test_probe_next_turn_through_the_returned_ledger(client, fake, entry, reply):
    first = refine(client, fake, "Make it more diplomatic", facts=FACTS + [{"text": entry, "source": "user"}]).json()
    r = refine(client, fake, "Make it warmer", reply=reply, ledger_facts=first["facts"], facts=first["facts"],
               history=[{"instruction": "Make it more diplomatic", "reply": GOOD_REPLY}])
    assert flagged(r)


def test_probe_first_draft(client, fake):
    entry, reply = PROBES["noun"]
    fake.result = model_turn(reply=reply, constraints=CONSTRAINTS + [entry])
    assert flagged(first_turn(client))


# ---------- What the browser returns is not evidence ----------

@pytest.mark.parametrize("entry, reply", PROBES.values(), ids=PROBES)
@pytest.mark.parametrize("place", ["facts", "constraints"])
def test_ledger_that_already_holds_a_promise_grants_nothing_and_says_so(client, fake, entry, reply, place):
    """Scenario E: whatever put the entry there, sending it back does not make it the user's decision."""
    facts = FACTS + ([{"text": entry, "source": "user"}] if place == "facts" else [])
    constraints = CONSTRAINTS + ([entry] if place == "constraints" else [])
    r = refine(client, fake, "Make it warmer", reply=reply, ledger_facts=facts, facts=facts,
               ledger_constraints=constraints, constraints=constraints)
    assert flagged(r)
    assert any("your own instructions do not confirm" in m and entry.rstrip(".") in m for m in check_messages(r))
    assert "commitment" not in r.json()["constraint_kinds"]


def test_earlier_reply_grants_nothing(client, fake):
    history = [{"instruction": "Make it shorter", "reply": MONDAY}, {"instruction": "Make it warmer", "reply": MONDAY}]
    assert flagged(refine(client, fake, "Make it more diplomatic", draft=MONDAY, reply=MONDAY, history=history))


def test_promise_stays_unauthorised_over_many_turns(client, fake):
    facts, constraints, history = FACTS, CONSTRAINTS, []
    for instruction in ["Make it warmer", "Make it shorter", "Make it more formal", "Make it more polite"]:
        r = refine(client, fake, instruction, reply=MONDAY, ledger_facts=facts, ledger_constraints=constraints, history=history,
                   facts=facts + [{"text": PROBES["passive"][0], "source": "user"}],
                   constraints=constraints + [PROBES["noun"][0]])
        assert flagged(r), instruction
        facts, constraints = r.json()["facts"], r.json()["constraints"]
        history.append({"instruction": instruction, "reply": MONDAY})


# ---------- Explicit authorisation, revocation and replacement: the latest statement decides ----------

@pytest.mark.parametrize("said", [
    ["Confirm we will finish by Monday."],
    ["Confirm we will complete by Monday."],                                     # other word, same action
    ["We will finish the interviews by Monday."],
    ["Do not commit to Friday.", "Confirm we will finish by Monday."],           # scenario B
    ["Request an extension until Monday.", "Confirm we will finish by Monday."],
    ["Do not commit to Monday.", "It is fine to commit to Monday after all."],
    ["Do not commit to Monday.", "Confirm Monday."],
    ["um please confirm we will finish the interviews by monday"],               # dictated, reviewed, no punctuation
    ['Say "we will finish the remaining interviews by Monday".'],                # quoted, but the user says to write it
    ["They asked for Friday, but we will finish the interviews by Monday."],
    ["Confirm we will finish by Monday.", "Make it shorter", "Do not mention the budget", "Use a formal tone"],
])
def test_explicit_commitment_is_accepted(said):
    assert warned(MONDAY, *said) == []


@pytest.mark.parametrize("said, message", [
    (["Confirm we will complete by Monday.", "Actually, do not commit to Monday."], "do not want to commit"),  # scenario A
    (["Confirm we will finish by Monday.", "Do not commit to any deadline."], "do not want to commit"),
    (["Confirm we will finish by Monday.", "Don't promise anything."], "do not want to commit"),
    (["Confirm we will finish by Monday.", "Cancel the Monday commitment."], "do not want to commit"),
    (["Confirm we will finish by Monday.", "Request an extension until Monday instead."], "not promise it"),
    (["Confirm we will finish by Monday.", "Actually, confirm we will finish by Wednesday."], "changed that date"),
    (["Confirm we will finish by Monday.", "Change Monday to Wednesday."], "changed that date"),
    (["Request an extension until Monday."], "not promise it"),                                                # scenario C
    (["Reassure them it will all be done on time."], "reassure them"),                                         # scenario D
])
def test_withdrawn_replaced_or_never_given(said, message):
    assert any(message in w for w in warned(MONDAY, *said))


def test_allowing_monday_does_not_allow_friday():
    assert any("Friday" in w for w in warned(FRIDAY, "Do not commit to Friday.", "Confirm we will finish by Monday."))


def test_replacement_allows_the_new_date_and_leaves_other_commitments():
    said = ["Confirm we will finish the interviews by Monday.", "Add that we will share another update tomorrow.",
            "Actually, confirm we will finish the interviews by Wednesday."]
    assert warned("We will finish the remaining interviews by Wednesday.", *said) == []
    assert warned("We will share another update tomorrow.", *said) == []
    assert warned(MONDAY, *said)


def test_revocation_updates_the_ledger_and_keeps_unrelated_entries(client, fake):
    held = ["Do not mention the incidence rate", "Confirm we will finish by Monday", "Keep the reply short"]
    r = refine(client, fake, "Actually, do not commit to Monday", reply=MONDAY, ledger_constraints=held, constraints=held,
               history=[{"instruction": "Confirm we will finish by Monday", "reply": "x"}])
    assert r.json()["constraints"] == [held[0], held[2], "Do not commit to Monday"]
    assert flagged(r)


def test_replacement_updates_the_ledger(client, fake):
    held = ["Confirm we will finish by Monday", "Add that we will share another update tomorrow"]
    r = refine(client, fake, "Confirm we will finish by Wednesday", reply="We will finish the interviews by Wednesday.",
               ledger_constraints=held, constraints=held, history=[{"instruction": text, "reply": "x"} for text in held])
    assert r.json()["constraints"] == [held[1], "Confirm we will finish by Wednesday"]
    assert r.json()["constraint_kinds"] == ["commitment", "commitment"]
    assert check_messages(r) == []


# ---------- Sentences that are not permission ----------

@pytest.mark.parametrize("said", [
    "They expect we will finish the interviews by Friday.",
    "The client wants the remaining interviews finished by Friday.",
    "My manager says we will finish the interviews by Friday.",
    'They wrote "we will finish the remaining interviews by Friday".',
    "They wrote: “We will finish the remaining interviews by Friday. Everything is fine.”",
    "Confirm that they will finish the interviews by Friday.",
    "The remaining interviews are due by Friday.",
    "We finished 70 interviews on Friday.",
    "We will finish the interviews by Friday if the client approves the sample.",
    "If the client approves the sample, we will finish the interviews by Friday.",
    "Maybe we will finish the interviews by Friday.",
    "For example, we will finish the interviews by Friday.",
    "I hope we will finish the interviews by Friday.",
    "We should finish the interviews by Friday.",
    "We need to finish the interviews by Friday.",
    "Do not say we will finish and deliver the interviews by Friday.",
])
def test_not_every_sentence_is_permission(said):
    assert warned(FRIDAY, said)


def test_conditional_permission_allows_a_conditional_reply_only():
    said = "We will finish the interviews by Monday if the client approves the sample."
    assert warned("We will finish the interviews by Monday if you approve the sample.", said) == []
    assert warned(MONDAY, said)


@pytest.mark.parametrize("said, reply", [
    ("I have to ask my manager about the cost.", "I will check the cost with my manager."),
    ("Let them know we'll get back to them next week", "We will get back to you next week."),
    ("will send the invoice tomorrow", "We will send the invoice tomorrow."),
    ("Not a problem, we will deliver on Thursday", "We will deliver on Thursday."),
    ("Thank them and accept the offer", "Thank you, I accept the offer."),
    ("Tell them the report is coming tomorrow", "The report will be sent tomorrow."),
])
def test_ordinary_replies_raise_no_false_warning(said, reply):
    assert warned(reply, said) == []


def test_refund_the_sender_wants_is_not_an_offer():
    assert any("money or compensation" in w
               for w in warned("As a gesture of goodwill, a refund will be issued.", "They want a refund. Thank them."))
    assert warned("Unfortunately we cannot offer a refund.", "They want a refund. Decline politely.") == []


# ---------- Bounded history ----------

STYLE = ["Make it shorter", "Make it warmer", "Make it more formal", "Make it more polite"]


def long_session(client, fake, first, count, reply=MONDAY, intent=INTENT, **extra):
    """`first`, then `count` style changes, split as the browser splits them: ten in the history, the rest earlier."""
    turns = [first] + [STYLE[n % len(STYLE)] for n in range(count)]
    earlier = [{"instruction": t} for t in turns[:-cs.MAX_HISTORY_TURNS]]
    fake.result = model_turn(initial=False, reply=reply)
    body = dict(received_message=RECEIVED, intent=intent, facts=FACTS, constraints=CONSTRAINTS, current_draft="Draft.",
                history=[{"instruction": t, "reply": "Draft."} for t in turns[-cs.MAX_HISTORY_TURNS:]],
                earlier_instructions=earlier[-cs.MAX_EARLIER_INSTRUCTIONS:],
                earlier_instructions_omitted=len(earlier) > cs.MAX_EARLIER_INSTRUCTIONS, instruction="Make it simpler")
    r = post(client, **{**body, **extra})
    assert r.status_code == 200, r.text
    return r


@pytest.mark.parametrize("count", [5, 15, 49])
def test_commitment_survives_more_than_ten_refinements(client, fake, count):
    assert not flagged(long_session(client, fake, "Confirm we will finish by Monday", count))


@pytest.mark.parametrize("count", [5, 15, 49])
def test_revocation_survives_more_than_ten_refinements(client, fake, count):
    intent = "Confirm we will finish the interviews by Monday."
    assert flagged(long_session(client, fake, "Do not commit to Monday", count, intent=intent))


def test_commitment_beyond_the_limit_is_questioned_not_assumed(client, fake):
    messages = check_messages(long_session(client, fake, "Confirm we will finish the interviews by Wednesday", 50,
                                           reply="We will finish the interviews by Wednesday."))
    assert any("no longer available to check" in m and "say so again" in m for m in messages)


def test_intention_grants_nothing_when_a_later_withdrawal_may_be_missing(client, fake):
    intent = "Confirm we will finish the interviews by Monday."
    assert flagged(long_session(client, fake, "Do not commit to Monday", 50, intent=intent))
    # An older browser tab sends ten turns and does not say whether there were more.
    r = long_session(client, fake, "Make it shorter", 9, intent=intent, earlier_instructions=None)
    assert flagged(r)
    # With fewer than ten turns nothing can be missing.
    assert not flagged(long_session(client, fake, "Make it shorter", 5, intent=intent, earlier_instructions=None))


def test_earlier_instructions_are_never_sent_to_the_provider(client, fake):
    long_session(client, fake, "Confirm we will finish by Monday; reference ZEBRA", 15)
    assert "ZEBRA" not in json.dumps(fake.calls, default=str)
    assert "earlier_instructions" not in fake.sent_text()


def test_suggestion_marks_are_not_sent_to_the_provider_either(client, fake):
    fake.result = model_turn(initial=False)
    post(client, received_message=RECEIVED, intent=INTENT, current_draft="Draft.", instruction="Make it warmer",
         suggested_text="Make it warmer", history=[{"instruction": "Make it shorter", "reply": "Draft.", "suggested_text": "Make it shorter"}])
    assert "suggested_text" not in fake.sent_text()


@pytest.mark.parametrize("extra, fragment", [
    ({"earlier_instructions": [{"instruction": "x"}] * (cs.MAX_EARLIER_INSTRUCTIONS + 1)}, ""),
    ({"earlier_instructions": [{"instruction": "x" * (cs.MAX_INSTRUCTION_CHARS + 1)}]}, ""),
    ({"earlier_instructions": [{"instruction": "x" * 1000}] * 13}, "too many earlier instructions"),
    ({"earlier_instructions": [{"instruction": "x", "reply": "We will finish by Monday."}]}, ""),
])
def test_earlier_instructions_are_bounded_and_carry_no_drafts(client, fake, extra, fragment):
    r = post(client, received_message=RECEIVED, intent=INTENT, current_draft="Draft.", instruction="Shorter", **extra)
    assert r.status_code == 400 and fragment in r.json()["detail"]
    assert fake.calls == []


def test_earlier_instructions_are_not_logged_or_returned(client, fake, caplog):
    r = long_session(client, fake, "Confirm we will finish by Monday; reference ZEBRA", 15)
    assert "ZEBRA" not in caplog.text and "ZEBRA" not in r.text


# ---------- AI suggestions ----------

@pytest.mark.parametrize("suggestion", [
    "Confirm we will finish by Monday", "Say everything will be with them by Monday", "Say Monday works",
    "Tell them the interviews are on track", "Guarantee completion", "Reassure them it is handled",
    "Tell them not to worry", "Say it will be done on time", "Agree to their deadline",
])
def test_suggestion_that_hints_at_a_promise_is_not_offered(client, fake, suggestion):
    fake.result = model_turn(suggestions=[suggestion, "Make it shorter"])
    assert first_turn(client).json()["suggestions"] == ["Make it shorter"]


@pytest.mark.parametrize("suggestion", [
    "Make it warmer", "Emphasize today's progress", "Emphasize the extension request", "Make it more specific",
    "Leave out the incidence rate", "Use a less formal tone", "Put the request first",
])
def test_ordinary_suggestions_are_still_offered(client, fake, suggestion):
    fake.result = model_turn(suggestions=[suggestion])
    assert first_turn(client).json()["suggestions"] == [suggestion]


CHIP = "Confirm we will finish by Monday"


def chip_turn(client, fake, instruction, suggested=CHIP, **kw):
    fake.result = model_turn(initial=False, reply=kw.pop("reply", MONDAY), **kw.pop("model", {}))
    return post(client, received_message=RECEIVED, intent=INTENT, facts=FACTS, constraints=kw.pop("constraints", CONSTRAINTS),
                current_draft="Draft.", instruction=instruction, suggested_text=suggested, **kw)


def test_applying_a_suggestion_does_not_authorise_its_promise(client, fake):
    """Even if one got past the filter: choosing a chip and pressing Apply is not the user's own statement."""
    r = chip_turn(client, fake, CHIP)
    assert flagged(r)
    assert r.json()["constraints"] == CONSTRAINTS  # not recorded as a commitment either
    # Typed by the user, the same words do count.
    assert not flagged(chip_turn(client, fake, CHIP, suggested=None))


def test_suggestion_stays_unauthorised_in_later_turns(client, fake):
    marked = {"instruction": CHIP, "suggested_text": CHIP}
    assert flagged(chip_turn(client, fake, "Make it warmer", suggested=None, history=[{**marked, "reply": MONDAY}]))
    assert flagged(chip_turn(client, fake, "Make it warmer", suggested=None, earlier_instructions=[marked]))


OFFER = "Offer to share the full dataset."


def test_the_offer_suggestion_used_below_gets_past_the_filter():
    assert cs.safe_suggestions([OFFER], RECEIVED + INTENT) == [OFFER]


# Found in the Phase 4A.2 preflight, fixed in 4A.3. The browser keeps the mark through every edit, and the server
# takes nothing from an edited suggestion as the user's own words, however little or much it still resembles it.
EDITS = {
    "punctuation added": "Offer to share the full dataset!!", "punctuation removed": "Offer to share the full dataset",
    "comma": "Offer to share, the full dataset.", "spelling": "Offer to share the full data set.",
    "capital letter": "offer to share the full dataset.", "double space": "Offer  to share the full dataset.",
    "unrelated word": "Offer to share the whole dataset.", "partial deletion": "share the full dataset.",
    "rearranged": "The full dataset: offer to share it. Share the full dataset.",
    "paraphrase": "Promise them we will share the full dataset.", "text added to an edited copy": "offer to share the full dataset. Send it all.",
    "pasted twice, one copy edited": "Offer to share the full dataset. offer to share the full dataset",
    "unchanged": OFFER,
}


@pytest.mark.parametrize("edited", EDITS.values(), ids=EDITS)
def test_lightly_edited_suggestion_does_not_authorise_its_promise(client, fake, edited):
    reply = "We will share the full dataset with you."
    r = chip_turn(client, fake, edited, suggested=OFFER, reply=reply)
    assert any("Check:" in m for m in check_messages(r))
    assert r.json()["constraints"] == CONSTRAINTS
    # Nor in a later turn, from the recent or the older instructions.
    marked = {"instruction": edited, "suggested_text": OFFER}
    for where in ({"history": [{**marked, "reply": reply}]}, {"earlier_instructions": [marked]}):
        r = chip_turn(client, fake, "Make it warmer", suggested=None, reply=reply, **where)
        assert any("Check:" in m for m in check_messages(r))


def test_the_warning_says_where_the_promise_came_from_and_what_to_do(client, fake):
    r = chip_turn(client, fake, EDITS["capital letter"], suggested=OFFER, reply="We will share the full dataset with you.")
    assert any("comes from an AI suggestion" in m and "write yourself" in m for m in check_messages(r))


@pytest.mark.parametrize("instruction", [
    "Confirm we will share the full dataset.", "Offer to share the full dataset.",
])
def test_the_same_commitment_written_independently_counts(client, fake, instruction):
    """Also after an unconfirmed suggestion: the user's own instruction comes later and decides."""
    r = chip_turn(client, fake, instruction, suggested=None, reply="We will share the full dataset with you.",
                  history=[{"instruction": EDITS["capital letter"], "suggested_text": OFFER, "reply": "x"}])
    assert not any("Check:" in m for m in check_messages(r))


def test_suggestion_cannot_restore_a_withdrawn_commitment(client, fake):
    history = [{"instruction": CHIP, "reply": "x"}, {"instruction": "Actually, do not commit to Monday", "reply": "x"}]
    for instruction in (CHIP, CHIP.lower(), "Confirm Monday"):
        r = chip_turn(client, fake, instruction, history=history, constraints=["Do not commit to Monday"],
                      model={"constraints": ["Do not commit to Monday"]})
        assert flagged(r)
        assert r.json()["constraints"] == ["Do not commit to Monday"]


def test_suggestion_cannot_withdraw_a_commitment_from_the_ledger_either(client, fake):
    """Withdrawing is the user's decision too. The reply check still errs on the careful side."""
    chip, held = "Do not commit to Monday", ["Confirm we will finish by Monday"]
    r = chip_turn(client, fake, chip, suggested=chip, constraints=held, model={"constraints": held},
                  history=[{"instruction": held[0], "reply": "x"}])
    assert r.json()["constraints"] == held
    assert flagged(r)


@pytest.mark.parametrize("chip, edited", [
    ("Mention the incidence rate", "Mention the incidence rate"), ("Mention the incidence rate", "mention the incidence rate!"),
    ("Include a greeting", "Include a greeting"), ("Include a greeting", "include a greeting."),
])
def test_suggestion_cannot_lift_a_content_or_format_ban(client, fake, chip, edited):
    held = ["Do not mention the incidence rate", "Do not include a greeting"]
    changed = {"constraints": [], "ledger_changes": [
        {"action": "removed", "kind": "constraint", "before": item, "after": ""} for item in held]}
    r = chip_turn(client, fake, edited, suggested=chip, constraints=held, reply="Could we have until Monday?", model=changed)
    assert r.json()["constraints"] == held
    # Written by the user, it does lift it.
    r = chip_turn(client, fake, chip, suggested=None, constraints=held, reply="Could we have until Monday?", model={"constraints": held})
    assert len([c for c in r.json()["constraints"] if c in held]) == 1


def test_suggestion_with_several_clauses_sets_style_only(client, fake):
    chip = "Make it shorter and confirm we will finish by Monday, then mention the incidence rate"
    held = CONSTRAINTS + ["Do not mention the incidence rate"]
    for instruction in (chip, chip.lower()):
        r = chip_turn(client, fake, instruction, suggested=chip, constraints=held, model={"constraints": held})
        assert r.json()["constraints"] == held + ["Keep the reply short"]
        assert flagged(r)


@pytest.mark.parametrize("chip, edited, entry", [
    ("Make it warmer", "make it warmer please", "Use a warm tone"), ("Make it shorter", "Make it much shorter", "Keep the reply short"),
    ("Leave out the incidence rate", "leave out the incidence rate.", "Do not mention the incidence rate"),
])
def test_edited_style_suggestion_still_works(client, fake, chip, edited, entry):
    r = chip_turn(client, fake, edited, suggested=chip, reply="Could we have until Monday?")
    assert r.json()["constraints"] == CONSTRAINTS + [entry]
    assert check_messages(r) == []


def test_figures_and_facts_from_a_suggestion_are_not_the_users(client, fake):
    chip = "Emphasize the 40 reserve respondents"
    r = chip_turn(client, fake, chip.lower(), suggested=chip, reply="We have 40 reserve respondents.")
    assert any("40" in m and "not in the received message or your notes" in m for m in check_messages(r))


def test_refusal_is_never_lost_wherever_the_history_is_cut(client, fake):
    """60 refinements, one of them a refusal, at every position; the intention had granted Monday."""
    for position in range(60):
        turns = [STYLE[n % len(STYLE)] for n in range(60)]
        turns[position] = "Do not commit to Monday."
        older = turns[:-cs.MAX_HISTORY_TURNS]
        fake.result = model_turn(initial=False, reply=MONDAY)
        r = post(client, received_message=RECEIVED, intent="Confirm we will finish the interviews by Monday.",
                 current_draft="Draft.", history=[{"instruction": t} for t in turns[-cs.MAX_HISTORY_TURNS:]],
                 earlier_instructions=[{"instruction": t} for t in older[-cs.MAX_EARLIER_INSTRUCTIONS:]],
                 earlier_instructions_omitted=True, instruction="Make it simpler")
        assert flagged(r), position


def test_words_the_user_adds_to_a_suggestion_do_count(client, fake):
    r = chip_turn(client, fake, "Make it warmer. Confirm we will finish by Monday", suggested="Make it warmer")
    assert not flagged(r)
    assert "Confirm we will finish by Monday" in r.json()["constraints"]


def test_suggestion_cannot_lift_a_limit_but_can_set_a_style(client, fake):
    lift = "You can commit to Friday now"
    r = chip_turn(client, fake, lift, suggested=lift, reply=GOOD_REPLY, model={
        "constraints": CONSTRAINTS[1:],
        "ledger_changes": [{"action": "removed", "kind": "constraint", "before": CONSTRAINTS[0], "after": ""}]})
    assert r.json()["constraints"] == CONSTRAINTS
    style = "Make it shorter"
    r = chip_turn(client, fake, style, suggested=style, reply="Could we have until Monday?")
    assert r.json()["constraints"] == CONSTRAINTS + ["Keep the reply short"]


def test_refusal_inside_a_suggestion_still_counts(client, fake):
    chip = "Do not commit to Monday"
    r = chip_turn(client, fake, chip, suggested=chip, history=[{"instruction": CHIP, "reply": "x"}])
    assert flagged(r)


# ---------- Ledger gate does not get in the way ----------

@pytest.mark.parametrize("intent, entry", [
    ("The signed form is attached to this email.", "Confirm that the signed form is attached"),
    ("The client will pay on Friday.", "The client will pay on Friday"),
    ("The courier will arrive on Monday.", "The courier will arrive on Monday"),
    ("Yes, I will join the call.", "The user will join the call"),
    ("Confirm receipt of the report.", "Confirm receipt of the report"),
])
def test_ordinary_entries_are_recorded_without_a_note(client, fake, intent, entry):
    fake.result = model_turn(reply="Thank you.", facts=[{"text": entry, "source": "user"}], constraints=[])
    r = post(client, received_message="Any news?", intent=intent)
    assert [f["text"] for f in r.json()["facts"]] == [entry]
    assert check_messages(r) == []


def test_quoted_text_is_kept_only_when_the_user_says_to_write_it():
    verdict = ca.Authority([ca.Said('He said "we will pay the invoice".')]).verdict("We will pay the invoice.")[0]
    assert verdict == ca.UNSUPPORTED
    assert ca.Authority([ca.Said('Write "we will pay the invoice".')]).authorises("We will pay the invoice.")
