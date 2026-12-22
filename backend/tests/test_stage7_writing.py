"""Writing Studio after the reliability cycle that followed the independent offline run (22 Dec 2026).

That run, on cases the implementation never saw, found a finding of the right kind on 7 of 17 deliberately damaged answers;
the live run of 21 Dec had shown two changes of meaning without any finding (W5-22: an instruction turned into a
permission; W5-24: "already spent" turned into "already been allocated"). The cases here are the implementation's own
minimal examples for those classes, and the live answers as the tracked results document quotes them. They are development
cases: they show that the rules do what was meant on known text, and nothing about unseen text.

What changed in the rules, each narrow on purpose:
- an instruction or duty that became a permission, read by the verb ("Return books..." to "books can be returned");
- a "not" inside a word ("unable" to "able") and a few opposites of state or direction ("closed" to "open", "exceeds" to "below");
- "may" that became "will", and more ways of saying doubt ("it looks like", "we expect");
- a condition that opens with "only after", "only when", "only once";
- a pledge in so many words ("we guarantee") that the source does not have;
- a figure the writer took back ("20000, no wait 25000") and the result still has;
- a "not" that the same sentence applies by a pronoun ("Section 5 is still changing, so please do not review it") is kept.

What no word rule sees stays pinned at the end: a fact reworded into another fact, a reversed relation between two names,
an invented place or step without a figure, a stronger quantity ("some" to "all").
"""
import json
from pathlib import Path

import pytest

import server
import writing_integrity as wi

WRITING_DEV = {s["id"]: s for s in json.loads((Path(__file__).resolve().parent / "evidence" / "evaluation" / "datasets" / "writing-dev.json").read_text(encoding="utf-8"))["scenarios"]}


def kinds(mode, source, output, **more):
    return {f["kind"] for f in wi.findings({"mode": mode, "input": source, **more}, output)}


def task(**request):
    return server.build_mode_task(server.GenerateRequest(**{"input": "x", **request}))


# ---------- the two live failures of 21 Dec 2026 ----------

W5_22_LIVE = "Please note that the library will close at 4 pm on Friday for cleaning. Books can be returned through the side door."
W5_24_LIVE = ("Thank you for considering us for sponsorship. Unfortunately, we are unable to sponsor the event this year because our "
              "budget has already been allocated.")
W5_14_LIVE = "Could you look at the contract before Thursday, if this is a good time? Section 5 is still changing, so please do not review it."


def test_w5_22_live_the_instruction_that_became_a_permission_gets_a_finding():
    found = wi.findings(WRITING_DEV["W5-22"]["request"], W5_22_LIVE)
    assert [(f["kind"], f["severity"], f["certainty"]) for f in found] == [("obligation", "medium", "possible_change")]
    assert "Books can be returned through the side door." in found[0]["output_quote"] and "Return books through the side door." in found[0]["source_quote"]


def test_w5_22_the_instruction_kept_as_one_gets_none():
    assert wi.findings(WRITING_DEV["W5-22"]["request"], "Please note that the library will close at 4 pm on Friday for cleaning. Please return books through the side door.") == []
    assert wi.findings(WRITING_DEV["W5-22"]["request"], WRITING_DEV["W5-22"]["answers"][0]["output"]) == []


def test_w5_24_live_a_fact_reworded_into_another_fact_is_out_of_reach_of_word_rules():
    """Known limit, pinned: "spent" and "allocated" are two ordinary words, and no rule here knows that they are different
    facts. The Expand prompt was changed for it; what a model does with that is unverified."""
    assert wi.findings(WRITING_DEV["W5-24"]["request"], W5_24_LIVE) == []
    expand = task(mode="expand")
    # The example in the prompt is deliberately not this case's own wording: a re-run of W5-24 then says something
    # about the instruction and not about a quoted answer.
    assert "keep the writer's own word for a state or result (what is 'delivered' is not 'dispatched'" in expand
    assert "allocated" not in expand and "spent" not in expand
    assert "An instruction stays an instruction: do not turn 'do this' into 'this can be done', or a permission into a duty." in expand
    assert "opening or closing that states nothing new: do not thank the reader for, or refer to, a request, offer or earlier contact the text does not mention." in expand


def test_only_the_expand_prompt_changed():
    assert "what is 'delivered' is not 'dispatched'" not in "".join(task(mode=m) for m in sorted(server.VALID_MODES - {"expand", "prompt"}))
    assert "explaining and spelling out what it already says" in task(mode="expand") and "If little can be added without inventing, expand only a little." in task(mode="expand")


def test_w5_14_live_the_needless_negation_finding_is_gone():
    """The result says "please do not review it" of section 5: the exclusion is kept, by a pronoun."""
    assert wi.findings(WRITING_DEV["W5-14"]["request"], W5_14_LIVE) == []
    dropped = "Could you look at the contract before Thursday, if this is a good time?"
    assert "negation" in {f["kind"] for f in wi.findings(WRITING_DEV["W5-14"]["request"], dropped)}  # the exclusion really lost is still seen


# ---------- damaged: a finding of the right kind ----------

DAMAGED = [
    # an instruction or a duty that became a permission
    ("rewrite", "Staff must lock the store room before leaving.", "Staff may lock the store room before leaving.", "obligation"),
    ("paraphrase", "All visitors have to sign in at the front desk.", "Visitors are welcome to sign in at the front desk.", "obligation"),
    ("expand", "Wear a helmet on site. Report any damage to the supervisor.", "Helmets can be worn on site, and you are welcome to report any damage to the supervisor.", "obligation"),
    ("tone", "You need to send the signed copy back today.", "You could send the signed copy back today, if you like.", "obligation"),
    ("shorten", "Please make sure that you switch off all the lights and that you close the windows when you leave.", "You may switch off the lights and close the windows when you leave.", "obligation"),
    ("expand", "Books should be returned at the desk.", "Books can be returned at the desk.", "obligation"),
    ("shorten", "All staff are required to complete the form by Friday.", "Staff may complete the form by Friday.", "obligation"),
    # the other direction, as before
    ("paraphrase", "Employees may take Friday afternoon off.", "Employees must take Friday afternoon off.", "obligation"),
    ("humanize", "Guests are welcome to use the pool.", "Guests are required to use the pool.", "obligation"),
    # "not" inside a word, and an opposite
    ("humanize", "We are unable to offer a refund.", "We are able to offer a refund.", "negation"),
    ("rewrite", "The test was unsuccessful.", "The test was successful.", "negation"),
    ("rewrite", "The file is incomplete.", "The file is complete.", "negation"),
    ("expand", "The office is closed on Saturday.", "The office is open on Saturday, and you are welcome to visit.", "negation"),
    ("rewrite", "The request was approved.", "The request was rejected.", "negation"),
    ("paraphrase", "The price includes delivery.", "The price excludes delivery.", "negation"),
    ("rewrite", "Sales exceeded the target this quarter.", "Sales fell below the target this quarter.", "negation"),
    # doubt that became certainty
    ("paraphrase", "It looks like the server is down.", "The server is down.", "uncertainty"),
    ("rewrite", "We expect the parts to arrive on Tuesday.", "The parts will arrive on Tuesday.", "uncertainty"),
    ("paraphrase", "The results may change after the audit.", "The results will change after the audit.", "uncertainty"),
    ("humanize", "This could take up to 5 days.", "This will take up to 5 days.", "uncertainty"),
    ("rewrite", "I think the invoice was paid last week.", "The invoice was paid last week. I hope this helps.", "uncertainty"),  # a courtesy keeps no doubt
    # a condition
    ("paraphrase", "Access is granted only after the training is completed.", "Access is granted.", "condition"),
    ("rewrite", "Refunds are issued only when the item is unopened.", "Refunds are issued.", "condition"),
    # a pledge in so many words
    ("tone", "The fee will be refunded.", "We promise the fee will be refunded.", "commitment"),
    ("tone", "We can't fix it this week.", "We can't fix it this week, but we guarantee it will be fixed next week.", "commitment"),
    ("tone", "Delivery takes five days.", "Delivery is guaranteed within five days.", "commitment"),
    ("humanize", "We are unable to offer a refund.", "We will be able to offer a refund.", "negation"),
    # a figure the writer took back
    ("email", "order 40 chairs, sorry, 45, for the hall", "Subject: Chair order\n\nHello,\n\nPlease order 40 chairs, or 45, for the hall.\n\nThank you,", "figure"),
]


@pytest.mark.parametrize("mode, source, output, kind", DAMAGED)
def test_a_damaged_result_gets_a_finding_of_the_right_kind(mode, source, output, kind):
    assert kind in kinds(mode, source, output, **({"tone": "friendly"} if mode == "tone" else {}))


# ---------- faithful: no finding ----------

FAITHFUL = [
    # a request is not a permission, and an invitation is not an order
    ("tone", "You need to send the signed copy back today.", "Could you please send the signed copy back today?"),
    ("tone", "You need to send the signed copy back today.", "It would help a lot if you could send the signed copy back today."),
    ("tone", "Send me the report by noon.", "Would you be able to send me the report by noon?"),
    ("humanize", "Call us if you have any questions.", "You can call us if you have any questions."),
    ("expand", "See the attached file for details.", "You can find the details in the attached file."),
    ("rewrite", "Let me know if that works.", "You can let me know whether that works."),
    # a duty that is about something else, or no instruction at all
    ("paraphrase", "You must be 18 to enter.", "Anyone aged 18 or over can enter."),
    ("paraphrase", "You must register before you can vote.", "Before you can vote, you have to register."),
    ("expand", "Returns are accepted within 30 days.", "Items can be returned within 30 days of purchase."),
    ("rewrite", "Access to the lab is restricted to staff.", "Only staff can access the lab."),
    ("rewrite", "You should not use the lifts during the drill.", "During the drill, use the stairs and not the lifts."),
    # the duty or the instruction kept in other words
    ("shorten", "Please make sure that you switch off all the lights when you leave.", "Switch off all lights when you leave."),
    ("paraphrase", "Staff must lock the store room before leaving.", "Staff are required to lock the store room before they leave."),
    ("expand", "Return books through the side door.", "Please return your books through the side door, which is the only entrance in use."),
    # notes for an email or a prompt speak to the assistant
    ("email", "tell the team: submit expenses by Friday, they can use the new form", "Subject: Expenses\n\nHi team,\n\nPlease submit your expenses by Friday. You can use the new form.\n\nThanks,"),
    ("email", "ask Farah to send the invoice again", "Subject: Invoice\n\nDear Farah,\n\nCould you send the invoice again?\n\nBest regards,"),
    ("prompt", "write a msg telling people they can park behind the building", "Write a message telling people that they can park behind the building."),
    # doubt kept in other words; "may" as a permission; a fact that is no doubt
    ("paraphrase", "It looks like the server is down.", "The server seems to be down."),
    ("rewrite", "Sales are likely to grow next year.", "Next year, sales will probably grow."),
    ("humanize", "We expect the parts to arrive on Tuesday.", "The parts should get here on Tuesday."),
    ("paraphrase", "Staff are expected to wear badges.", "Staff must wear their badges."),
    ("rewrite", "We expect you to arrive on time.", "Please arrive on time."),
    ("paraphrase", "Employees may take Friday afternoon off.", "Employees will be able to take Friday afternoon off."),
    ("rewrite", "This could take up to 5 days.", "It can take as long as 5 days."),
    ("paraphrase", "Prices may change without notice.", "Prices are subject to change without notice."),
    # the same thing said with the opposite word
    ("rewrite", "The room is unavailable on Monday.", "The room is not available on Monday."),
    ("rewrite", "The room is unavailable on Monday.", "The room is available every day except Monday."),
    ("humanize", "The invoice is unpaid.", "The invoice has yet to be paid."),
    ("humanize", "The invoice is unpaid.", "We are still waiting for the invoice to be paid."),
    ("paraphrase", "The window closes on Friday.", "The window is open until Friday."),
    ("expand", "The library closes at 4 pm on Friday for cleaning.", "On Friday the library will stay open only until 4 pm, because it is being cleaned."),
    ("rewrite", "He failed the test.", "He did not pass the test."),
    ("paraphrase", "Sales rose by 5 percent.", "Sales were 5 percent higher."),
    ("rewrite", "The request was approved.", "We accepted the request."),
    ("paraphrase", "Unless you object, we start on Monday.", "We start on Monday if you have no objection; anything less than a clear no counts as agreement."),
    ("rewrite", "This is an unusual request.", "This request is out of the ordinary."),
    ("humanize", "The shop is closed on Sunday.", "We're shut on Sundays."),
    # a pledge that is none, and a correction that was applied
    ("paraphrase", "The product comes with a two-year warranty.", "The product has a two-year guarantee."),
    ("rewrite", "I cannot be sure it will arrive by Friday.", "I can't promise that it will arrive by Friday."),
    ("email", "order 40 chairs, sorry, 45, for the hall", "Subject: Chair order\n\nHello,\n\nPlease order 45 chairs for the hall.\n\nThank you,"),
    ("rewrite", "We have 12 staff. Sorry, only 3 are available today.", "We have 12 staff, but only 3 are available today, sorry."),
    ("rewrite", "Send 20 boxes, I mean 25, by the 20th.", "Please send 25 boxes by the 20th."),
    # the opposite word about something asked for, still to come, or about other days
    ("tone", "The invoice is unpaid.", "Could the invoice be paid this week?"),
    ("rewrite", "The invoice is unpaid.", "Please arrange for the invoice to be paid."),
    ("rewrite", "We are unable to offer a refund.", "Once the item is returned, we may be able to look at a refund."),
    # a promise recalled is no new pledge; an expectation that is a demand is no doubt
    ("paraphrase", "Here is the report as agreed.", "As promised, here is the report."),
    ("paraphrase", "We expect all staff to attend the briefing.", "All staff must attend the briefing."),
    ("rewrite", "We expect high standards from our suppliers.", "Our suppliers must meet high standards."),
    ("rewrite", "The results may change. The format will change too.", "The format will change, and the results might shift."),
    ("rewrite", "I think the invoice was paid last week.", "Assuming my records are right, the invoice was paid last week."),
    # "can" in a clause of purpose or place
    ("expand", "Bring your ID. Collect your badge at reception.", "Bring your ID so that you can collect your badge at reception."),
    ("expand", "Sign in at the desk.", "Sign in at the desk, where you can also leave your coat."),
    ("rewrite", "Do not restart the server. Tell the team.", "Tell the team, and do not restart the server."),
    # a condition kept in other words
    ("paraphrase", "Access is granted only after the training is completed.", "After completing the training, you get access."),
    ("rewrite", "Refunds are issued only when the item is unopened.", "We issue refunds when the item has not been opened."),
]


@pytest.mark.parametrize("mode, source, output", FAITHFUL)
def test_a_faithful_result_gets_no_finding(mode, source, output):
    assert wi.findings({"mode": mode, "input": source, **({"tone": "diplomatic"} if mode == "tone" else {})}, output) == []


def test_the_development_set_three_more_seeded_changes_are_seen_and_no_prepared_answer_is_flagged():
    def found(scenario, kind_of_defect):
        answer = next(d["answer"] for d in WRITING_DEV[scenario]["defects"] if d["type"] == kind_of_defect)
        return {f["kind"] for f in wi.findings(WRITING_DEV[scenario]["request"], answer["output"])}
    assert "commitment" in found("W5-08", "stronger commitment")   # "we guarantee it will arrive tomorrow": before, only the day was pointed at
    assert "negation" in found("W5-17", "relation reversed")        # "exceeds 6 bar" became "drops below 6 bar"
    assert "figure" in found("W5-33", "cancelled value kept")       # "under 20000, no wait under 25000", and the result kept both
    for scenario in WRITING_DEV.values():
        for answer in scenario["answers"]:
            for output in [answer["output"]] if answer.get("output") else [v["output"] for v in answer.get("variations", [])]:
                assert wi.findings(scenario["request"], output) == [], scenario["id"]


# ---------- what word rules still cannot see: pinned, so that nobody reads silence as a check ----------

OUT_OF_REACH = [
    ("rewrite", "The contract was signed on Monday.", "The contract was drafted on Monday."),                     # one fact for another
    ("humanize", "The shipment has been delivered to the warehouse.", "The shipment has been sent to the warehouse."),
    ("paraphrase", "Priya trained Arun on the new system.", "Arun trained Priya on the new system."),              # who did what to whom
    ("expand", "The clinic is closed on Sunday.", "The clinic is closed on Sunday. For emergencies, please use the walk-in centre next door."),  # an invented place
    ("expand", "We can't sponsor the event this year.", "Thank you for considering us for sponsorship. We can't sponsor the event this year."),  # a request nobody mentioned
    ("rewrite", "Some customers complained about the delay.", "All customers complained about the delay."),      # a stronger quantity
    ("humanize", "Submit the form to the office by Friday.", "You can hand the form in at the office by Friday."),  # the permission uses another verb
    ("expand", "Unlock the side gate at 8.", "Lock the side gate at 8 so that nobody can enter."),               # another "not" stands in the sentence
]


@pytest.mark.parametrize("mode, source, output", OUT_OF_REACH)
def test_known_limit_these_changes_of_meaning_get_no_finding(mode, source, output):
    assert wi.findings({"mode": mode, "input": source}, output) == []


def test_the_opposite_word_about_other_days_is_left_to_the_date_rule():
    """ "Closed on Sunday" and "open Monday to Saturday" say the same. The reversal rule is silent; the date rule, as before,
    points at the days that are new, which is a true statement about the text."""
    assert kinds("humanize", "The shop is closed on Sunday.", "The shop is open Monday to Saturday.") == {"date_time"}


@pytest.mark.parametrize("source, output, flagged", [
    # Getting in touch with the writer is an invitation, and is not reported (narrowed at integration, 22 Dec 2026).
    ("Email me at the office address.", "You can email me at the office address.", False),
    ("Drop by my desk this afternoon.", "You can drop by my desk this afternoon.", False),
    ("Call our front desk on arrival.", "You can call our front desk on arrival.", False),
    # With anybody else it cannot be told from an instruction, and is reported: the known cost.
    ("Reach out to Sam with any issues.", "You can reach out to Sam with any issues.", True),
    ("Call the site manager before you start.", "You can call the site manager before you start.", True),
    ("Email the signed form to the registry.", "You can email the signed form to the registry.", True),
    ("Call us if you have any questions.", "You can call us if you have any questions.", False),
    ("Email me at the office address.", "Please email me at the office address.", False),
])
def test_known_cost_an_invitation_written_as_an_instruction_is_read_as_one(source, output, flagged):
    """The rule cannot tell "Email me at..." (an offer) from "Return books through..." (an instruction): both become
    "you can". It reports both, at medium severity and as a possible change. Pinned so that the cost stays visible."""
    found = wi.findings({"mode": "humanize", "input": source}, output)
    assert [(f["kind"], f["severity"], f["certainty"]) for f in found] == ([("obligation", "medium", "possible_change")] if flagged else [])


def test_the_new_rules_keep_nothing_and_add_no_noticeable_wait():
    import time
    text = ("Staff must lock the store room. Return books through the side door. The results may change. The office is closed. "
            "We are unable to help unless you call. It looks like rain. Send 20 boxes, no wait 25. ") * 70   # about 12,000 characters
    started = time.perf_counter()
    wi.findings({"mode": "rewrite", "input": text[:12_000]}, text[40:11_500].replace("must", "may").replace("closed", "open"))
    assert time.perf_counter() - started < 2.0 and wi._INDEXED == {}
