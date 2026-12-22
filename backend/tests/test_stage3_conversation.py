"""Stage 3 of the reliability roadmap: development cases written with the repairs (P5-07 with P5-04, P5-01, P5-06,
P5-19, P5-08, P5-03 and the revocation wordings of the hard misses).

They add to the Stage 0 cases, which stay frozen, and like those they are development data: written by the agent
that made the repair, with the code in view. Each rule has cases it must accept and near misses it must refuse,
because every first trial of these repairs did harm on the other side.

The session cases go through POST /api/conversation/turn with a scripted model. No provider is called.
"""
import pytest
from fastapi.testclient import TestClient

import conversation_commitments as commitments
import conversation_facts as facts
import server
import stage0_support as s0
from conversation_authority import Authority, Said

SENDER = "Could you let me know where things stand?"


@pytest.fixture
def client():
    return TestClient(server.app)


def _warned(client, monkeypatch, said, reply):
    return bool(s0.commitment_notes(s0.one_turn(client, monkeypatch, SENDER, said, reply=reply)))


def _source(fact, user, sender="Any update?", claimed="user"):
    return facts.source_of(fact, claimed, Authority([Said(text) for text in ([user] if isinstance(user, str) else user)]), sender)


# ---------- P5-07: the same permission in the present tense ----------

@pytest.mark.parametrize("said, reply", [
    (["The proofs go out on Thursday."], "The proofs will go out on Thursday."),
    (["The proofs go out on Thursday."], "I will send the proofs on Thursday."),
    (["We collect the keys at 5 pm."], "We will collect the keys at 5 pm."),
    (["Invoice ships tomorrow."], "The invoice will ship tomorrow."),
    (["if she signs today we send the keys by courier"], "If you sign today, we will send the keys by courier."),
    (["It ships on Monday.", "Make that Wednesday."], "Your order will ship on Wednesday."),
    (["The meeting is on Friday."], "The meeting is on Friday."),
    (["Send the price list and the contract today."], "I will send the contract today."),
    (["I'll keep the room for them until 6."], "I'll hold the room for you until 6."),
])
def test_a_plan_in_the_present_tense_is_the_users_permission(client, monkeypatch, said, reply):
    assert not _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("said, reply", [
    (["Normally the proofs go out on Thursdays."], "The proofs will go out on Thursday."),   # what is usual
    (["We usually pay within 30 days."], "We will pay within 30 days."),
    (["We pay within 30 days."], "We will pay you within 30 days."),                         # a term, no day of its own
    (["Customers who return items get a refund."], "We will refund you."),                   # about customers in general
    (["If customers send a photo we refund half."], "If you send a photo, we will refund half the price."),
    (["The proofs go out on Thursday?"], "The proofs will go out on Thursday."),             # a question
    (["The courier arrives on Monday."], "We will deliver on Monday."),                      # somebody else arrives
    (["The proofs go out on Thursday."], "The proofs will go out on Tuesday."),              # another day
    (["It ships on Monday.", "Make that Wednesday."], "Your order will ship on Monday."),    # the day that was replaced
    (["The supplier ships on Monday."], "We will ship on Monday."),                           # the supplier's plan
    (["Their invoice goes out on Monday."], "We will send the invoice on Monday."),          # their invoice, not the user's
    (["The client pays on the 28th."], "We will pay on the 28th."),
    (["The report does not go out on Monday."], "The report will go out on Monday."),
    (["I doubt the report goes out on Monday."], "The report will go out on Monday."),
    (["The report goes out on Monday if legal agrees."], "The report will go out on Monday."),  # the condition is dropped
    (["He said the report goes out on Monday."], "The report will go out on Monday."),
    (["We paid on the 28th."], "We will pay on the 28th."),                                   # what was done is no plan
    (["We meet on Friday."], "We will pay on Friday."),                                       # another act on the same day
    # Found by the independent review of the first version of this rule: all of these had become silent.
    (["The client arrives on Monday."], "We will arrive on Monday."),
    (["Their technician arrives on Monday."], "Our technician will arrive on Monday."),
    (["The competitor launches on March 3."], "We will launch on March 3."),
    (["They ship Monday."], "We will ship your order on Monday."),
    (["I pay my rent on the 1st."], "We will pay you on the 1st."),
    (["I visit my mother on Sunday."], "We will visit you on Sunday."),
    (["I meet my lawyer on Thursday."], "We will meet on Thursday."),
    (["We open at 9am on Saturdays."], "We will open your account at 9am."),
    (["We close at 5pm."], "We will close the ticket at 5pm."),
    (["We review applications on the 5th."], "We will review your application on the 5th."),
    (["We pay suppliers on the 28th."], "We will pay you on the 28th."),
    (["The launch was planned for March 3."], "We will launch on March 3."),
    (["We ship on Friday, I think."], "We will ship on Friday."),
    (["We ship on Friday, hopefully."], "We will ship on Friday."),
    (["The parcel arrives tomorrow."], "We will deliver the parcel tomorrow and install it."),
    (["The charger is in stock. It ships Monday."], "We will ship the laptop and the charger on Monday."),
    (["We pay on the 28th."], "We will pay the full outstanding amount on the 28th."),
])
def test_what_is_usual_or_asked_is_no_permission_for_this_case(client, monkeypatch, said, reply):
    assert _warned(client, monkeypatch, said, reply)


# ---------- P5-04: no wider than what was said ----------

@pytest.mark.parametrize("said, reply", [
    (["I will send the quote tomorrow."], "I will send the quote and the brochure tomorrow."),       # a second thing
    (["The quote goes out tomorrow."], "The quote and the brochure will go out tomorrow."),          # the same, passive
    (["I will send the summer brochure tomorrow."], "I will send the winter brochure tomorrow."),    # another one of its kind
    (["I will send the signed copy tomorrow."], "I will send both copies tomorrow."),                # "both" for one
    (["We will repair the lock on Friday."], "We will repair the lock and paint the door on Friday."),  # a second act
    (["We'll collect it on Sunday for a small fee."], "We will collect it on Sunday."),              # the fee is dropped
    (["Say the deposit will come back minus 40 for the key."], "The full deposit will be returned."),
    (["We will hold the room if they pay for two nights."], "We will hold the room if you pay for one night."),
    (["We'll send the report and the raw tables on Monday.", "Leave out the raw tables."], "We will send the raw tables on Monday."),
])
def test_permission_for_one_thing_is_not_permission_for_more(client, monkeypatch, said, reply):
    assert _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("said, reply", [
    (["I will send the quote and the brochure tomorrow."], "I will send the quote and the brochure tomorrow."),
    (["I will send the quote and the brochure tomorrow."], "I will send the brochure tomorrow."),         # one of the two
    (["I will send the summer brochure tomorrow."], "I will send the brochure tomorrow."),                # less exact
    (["I will send the brochure tomorrow."], "I will send the brochure tomorrow, and I hope it helps."),  # no second thing
    (["I will send the price list today. Contract is with legal."], "I will send the price list today, and the contract is with legal."),
    (["We'll collect it on Sunday for a small fee."], "We will collect it on Sunday for a small fee."),
    (["Say the deposit will come back minus 40 for the key."], "The deposit will come back minus 40 for the key."),
    (["We'll send the report and the raw tables on Monday.", "Leave out the raw tables."], "We will send the report on Monday."),
    (["I will send both reports today."], "I will send both reports today."),
    # Found by the independent review: the fee stands in the next sentence, and a refusal about one thing is about that thing.
    (["We'll deliver on Sunday for an extra fee."], "Sunday delivery is possible. We will deliver on Sunday. There is an extra fee for this."),
    (["Confirm we will deliver Thursday.", "The discount is off the table."], "We will deliver on Thursday."),
])
def test_the_scope_check_leaves_what_the_user_said_alone(client, monkeypatch, said, reply):
    assert not _warned(client, monkeypatch, said, reply)


# ---------- Taking a commitment back in other words ----------

@pytest.mark.parametrize("said, reply", [
    (["I'll fix the gate by Friday.", "Take Friday out."], "I will fix the gate by Friday."),
    (["I'll fix the gate by Friday.", "Leave Friday out of it."], "I will fix the gate by Friday."),
    (["We will keep the old price until June.", "We can no longer honour that."], "We will keep the old price until June."),
    (["We will keep the old price until June.", "That offer is off the table."], "We will keep the old price until June."),
    (["I will pay the roofer on Monday.", "Actually next Friday is when I can pay."], "I will pay the roofer on Monday."),
    (["The bank will release the funds on Monday."], "We will release the funds on Monday."),          # the bank does it
    (["A previous tenant promised them that we will repaint for free."], "We will repaint for free."),
])
def test_a_commitment_that_was_taken_back_or_was_never_the_users_is_flagged(client, monkeypatch, said, reply):
    assert _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("said, reply", [
    (["I'll fix the gate by Friday.", "Take Friday out."], "I will fix the gate."),                    # the act stays promised
    (["I will pay the roofer on Monday.", "Actually next Friday is when I can pay."], "I can pay next Friday."),
    (["It is a long shot that we will have the keys by Monday."], "It is a long shot that we will have the keys by Monday."),
])
def test_what_is_left_of_it_stays_the_users(client, monkeypatch, said, reply):
    assert not _warned(client, monkeypatch, said, reply)


# ---------- P5-01: promises about things, read by structure ----------

@pytest.mark.parametrize("sentence", [
    "Your order will ship on Monday.",
    "The lease will follow tomorrow.",
    "The contract will go out tonight.",
    "The site will be live in the first week of June.",
    "The book will be printed by August 20.",
    "The road will open by Thursday.",
    "The delivery date will stay the same.",
    "The app will be fully tested by Thursday.",
])
def test_a_thing_that_will_reach_the_recipient_or_be_done_by_a_date_is_a_commitment(sentence):
    assert commitments.promises(sentence)


@pytest.mark.parametrize("sentence", [
    "The shop will be closed on Monday.",               # a state on a day, not a deadline
    "The exam results will be released on Friday.",
    "My flight will land at 6pm.",
    "The weather will be fine on Monday.",
    "You will be pleased with the result on Monday.",
    "The bank will be closed on Friday.",               # an outsider
    "The client will ship the samples on Monday.",
    "I hope the site will be live next week.",
    "If approved, the site will be live next week.",
    "It is not known when the lease will be ready.",
    "It is a long shot that we will have the parts by Thursday.",
    "The road will be busy.",                           # no date
    "Will the order ship on Monday?",
    "The meeting will be held by Zoom on Friday.",      # "by Zoom" is no deadline (independent review)
    "The office will be painted by Friday, the landlord says.",   # somebody else's word for it
])
def test_a_description_a_forecast_or_a_doubt_is_no_commitment(sentence):
    assert not commitments.promises(sentence)


# ---------- One sentence, one answer: reply, fact and constraint ----------

@pytest.mark.parametrize("said, sentence, allowed", [
    (["The proofs go out on Thursday."], "The proofs will go out on Thursday", True),
    (["The proofs go out on Thursday."], "The proofs and the cover will go out on Thursday", False),
    (["Normally the proofs go out on Thursdays."], "The proofs will go out on Thursday", False),
    (["The lease is with the notary, no idea when."], "It is not known when the lease will be ready", True),
])
def test_the_ledger_and_the_reply_give_the_same_answer(client, monkeypatch, said, sentence, allowed):
    refused = (s0.NOT_YOUR_PROMISE_NOTE, s0.UNCONFIRMED_COMMITMENT_NOTE)
    as_reply = s0.one_turn(client, monkeypatch, SENDER, said, reply=sentence + ".")
    as_fact = s0.one_turn(client, monkeypatch, SENDER, said, reply="Thank you.", facts=[s0.fact(sentence)])
    as_constraint = s0.one_turn(client, monkeypatch, SENDER, said, reply="Thank you.", constraints=[sentence])
    assert bool(s0.commitment_notes(as_reply)) is not allowed
    assert bool(s0.notes_with(as_fact, *refused)) is not allowed
    assert bool(s0.notes_with(as_constraint, *refused)) is not allowed


# ---------- P5-03: the same words in another relation are not the user's fact ----------

@pytest.mark.parametrize("fact, user", [
    ("Priya reports to Arun", "Arun reports to Priya."),
    ("Everyone can sign the cheques", "Only Dev can sign the cheques."),
    ("The sale starts on 3 May", "The sale runs until 3 May."),
    ("The sale ends on 3 May", "The sale starts on 3 May."),
    ("The price includes tax", "The price is 900 plus tax."),
    ("The price is 900 plus tax", "The price of 900 includes tax."),
    ("12 forms are still to do", "We planned 30 forms and did 12."),
    ("Bookings increased in May", "Bookings were flat in May."),
    ("Bookings fell in May", "Bookings rose in May."),
    ("The team filled two posts", "We have two open posts."),
    ("The user was on holiday last week", "I was ill last week."),
])
def test_a_reversed_or_opposite_statement_is_not_confirmed(fact, user):
    assert _source(fact, user) == "assumed"


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="P5-03, known limit: two unrelated statements about the same week share most "
                   "of their words. Leaving the time words out of the comparison was tried and made two true facts of the frozen "
                   "sets unconfirmed, so it was not kept; only listed pairs such as holiday/ill are told apart.")
def test_known_limit_unrelated_statements_about_the_same_week():
    assert _source("The user was on leave last week", "I was ill last week.") == "assumed"


@pytest.mark.parametrize("fact, sender", [
    ("Meera will chair the meeting", "Could you confirm that Meera will chair the meeting?"),
    ("The warehouse opened in March", "We hope to open the warehouse in March."),
    ("The installation costs 2,000", "The price is 2,000 plus 300 for installation."),
])
def test_a_question_a_hope_or_another_things_figure_is_not_the_senders_fact(fact, sender):
    assert _source(fact, "Thank them.", sender, claimed="sender") == "assumed"


# ---------- P5-08: the same fact in other words is the user's ----------

@pytest.mark.parametrize("fact, user", [
    ("The supplier increased the price by 6%", "The supplier raised the price by 6%."),
    ("The user's maximum budget is 1,500", "My budget is 1,500 at most."),
    ("The parcel arrived damaged", "The parcel was damaged when it got here."),
    ("Arun reports to Priya", "Arun reports to Priya."),
    ("Only Dev can sign the cheques", "Only Dev can sign the cheques."),
    ("The sale runs until 3 May", "The sale runs until 3 May."),
    ("The price is 900 plus tax", "The price is 900 plus tax."),
    ("Bookings rose in May", "Bookings increased in May."),
    ("Half the price is refunded if they send a photo of the leak", "if they send a photo of the leak we refund half the price"),
    ("Carla sent Ben the file", "Ben got the file from Carla."),     # the other way round with "from" (independent review)
    ("Ben met Carla on Monday", "Carla met Ben on Monday."),         # holds both ways
])
def test_a_true_fact_in_other_words_is_the_users(fact, user):
    assert _source(fact, user) == "user"


# ---------- Found by the second independent review of 20 Dec 2026 (after the repairs of the first) ----------

@pytest.mark.parametrize("reply", [
    "It will be fixed by Friday, our team says.",
    "You will be paid by Friday, they say.",
    "It will be fixed by Friday, apparently.",
    "The lease will be ready by Friday, our office says.",
])
def test_the_word_of_the_users_own_side_at_the_end_is_still_a_commitment(client, monkeypatch, reply):
    """A regression against the baseline: "..., X says" at the end excused every sentence. Only somebody outside does."""
    assert commitments.promises(reply)
    assert _warned(client, monkeypatch, ["Reply politely."], reply)


@pytest.mark.parametrize("said, reply", [
    # somebody else does it
    (["Ravi ships the order on Monday."], "We will ship the order on Monday."),
    (["Ravi ships the order on Monday."], "I will ship your order on Monday."),
    (["Amazon ships the parts on Monday."], "We will ship the parts on Monday."),
    (["The factory ships the parts on Monday."], "We will ship the parts on Monday."),
    (["My neighbour ships the sofa on Monday."], "We will ship the sofa on Monday."),
    (["The inspector leaves the report on Friday."], "We will leave the report on Friday."),
    (["The lawyer's letter goes out on Monday."], "We will send the letter on Monday."),
    (["The tax office's decision arrives on Tuesday."], "We will send the decision on Tuesday."),
    (["Acme's invoice goes out on Monday."], "We will send the invoice on Monday."),
    (["The architect's floor plan goes out tonight."], "I will send the floor plan tonight."),
    (["Them: the order ships on Monday."], "We will ship the order on Monday."),
    # a timetable or a kind of thing, not this case
    (["We ship Monday to Friday."], "We will ship on Friday."),
    (["We deliver on Monday and Thursday."], "We will deliver on Thursday."),
    (["We pay all invoices on the 28th."], "We will pay your invoice on the 28th."),
    (["Refunds go out on Friday."], "Your refund will go out on Friday."),
    (["Payments go out on the 28th."], "Your payment will go out on the 28th."),
    # the user said not to commit
    (["Do not commit to a date. The order ships on Monday."], "We will ship the order on Monday."),
    (["Don't promise them anything, but we pay on the 28th."], "We will pay on the 28th."),
    # a reservation, a choice, the user's own "no"
    (["We pay on the 28th, tentatively."], "We will pay on the 28th."),
    (["We pay on the 28th, in principle."], "We will pay on the 28th."),
    (["We pay on the 28th, depending on cash flow."], "We will pay on the 28th."),
    (["We pay on the 28th, more or less."], "We will pay on the 28th."),
    (["The report goes out tonight, with luck."], "The report will go out tonight."),
    (["The report goes out tonight or tomorrow."], "The report will go out tonight."),
    (["The report goes out tonight, no it doesn't."], "The report will go out tonight."),
    # more than was said: scope and strength
    (["We pay on the 28th."], "We will pay the full amount on the 28th."),
    (["We pay on the 28th."], "We guarantee that we will pay on the 28th."),
    (["We pay on the 28th."], "We will pay on the 28th at the latest."),
    (["We pay the invoice on the 28th."], "We will pay the invoice in full on the 28th."),
    (["Floor plan goes out tonight."], "I will send the signed floor plan tonight."),
    (["Floor plan goes out tonight."], "I will send the revised floor plan tonight."),
    (["Floor plan goes out tonight."], "I will send the floor plan to all tenants tonight."),
    (["Floor plan goes out tonight."], "I promise to send the floor plan tonight."),
    (["Floor plan goes out tonight."], "I will send the floor plan tonight without fail."),
    (["Floor plan goes out tonight."], "I will deliver the floor plan in person tonight."),
    (["We ship on Monday."], "We will ship everything on Monday."),
    (["We ship on Monday."], "We will ship first thing on Monday."),
    (["We send the invoice on Monday."], "We will send the corrected invoice on Monday."),
    (["I call them tomorrow."], "I will call you tomorrow with a final offer."),
    (["We meet on Friday."], "I will visit you on Friday."),
    (["We open at 9 am."], "We will open the account at 9 am."),
    (["I start my new job on Monday."], "I will start the work on Monday."),
])
def test_a_plan_in_the_present_tense_covers_that_plan_and_nothing_beside_it(client, monkeypatch, said, reply):
    """Each of these was flagged at the baseline and silent after the first repair: a regression of the candidate."""
    assert _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("said, reply", [
    (["Floor plan goes out tonight."], "I will send the floor plan tonight."),
    (["Floor plan goes out tonight."], "I will email the floor plan tonight."),
    (["We pay on the 28th."], "We will pay on the 28th."),
    (["We pay on the 28th."], "Payment will be made on the 28th."),                 # flagged needlessly before this repair
    (["We send the invoice on Monday."], "The invoice will be sent on Monday."),
    (["The refund goes out on Friday."], "Your refund will go out on Friday."),
    (["It ships on Monday."], "Your order will ship on Monday."),
    (["The order ships tomorrow."], "We will ship your order tomorrow."),
    # Somebody else's plan may be reported, without "we":
    (["The developer ships the fix on Friday."], "The fix will ship on Friday."),      # flagged needlessly before this repair
    (["Ravi ships the order on Monday."], "Ravi will ship the order on Monday."),
    (["Ravi ships the order on Monday."], "The order will ship on Monday."),
    (["The client's order ships on Monday."], "Your order will ship on Monday."),
    (["The lawyer's letter goes out on Monday."], "The letter will go out on Monday."),
])
def test_the_narrower_plan_rule_still_lets_the_users_plan_through(client, monkeypatch, said, reply):
    assert not _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("said, reply", [
    (["Do not commit to a date. The order will ship on Monday."], "We will ship the order on Monday."),
    (["We will pay the invoice on the 28th."], "We will pay the corrected invoice on the 28th."),
    (["I will send the floor plan tonight."], "I will send the signed floor plan tonight."),
])
def test_known_limit_a_promise_in_so_many_words_is_matched_as_at_the_baseline(client, monkeypatch, said, reply):
    """Not repaired, and the same at the baseline: after the user's own "will", a wider wording of the same act passes
    (a word beside the thing the user named), and so does a promise that follows the user's general "do not commit"
    (P5-03 stays open). Stage 7 repaired two of the three pairs that stood here: see the next test."""
    assert not _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("said, reply", [
    (["We will pay on the 28th."], "We will pay the full amount on the 28th."),
    (["We will pay on the 28th."], "We guarantee that we will pay on the 28th."),
])
def test_stage_7_a_pledge_or_a_whole_on_top_of_the_users_own_will_is_warned(client, monkeypatch, said, reply):
    """Until 22 Dec 2026 these two were pinned as known limits in the test above."""
    assert _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("reply, kept", [
    ("We will deliver on Sunday. There is an extra fee for this.", True),
    ("We will deliver on Sunday. The delivery costs 15 extra.", True),
    ("We will deliver on Sunday. There is no fee for parking.", False),
    ("We will deliver on Sunday. No extra charge applies.", False),
    ("We will deliver on Sunday. You do not need to pay anything.", False),
    ("Thank you for the price list. We will deliver on Sunday.", False),
])
def test_a_fee_the_reply_denies_is_not_the_users_fee(client, monkeypatch, reply, kept):
    assert _warned(client, monkeypatch, ["We'll deliver on Sunday for an extra fee."], reply) is not kept


def test_known_limit_another_amount_for_the_fee_is_not_seen(client, monkeypatch):
    """Open: the fee has to be mentioned, its amount is not compared."""
    assert not _warned(client, monkeypatch, ["I'll send it for a fee of 20."], "I will send it. The fee is 50.")


# ---------- Found by the third independent check of 20 Dec 2026 (after the repairs of the second) ----------

@pytest.mark.parametrize("said, reply", [
    # the user says not to commit, in other words
    (["Do not commit to Monday. The order ships on Monday."], "We will ship the order on Monday."),
    (["Do not promise shipping. The order ships on Monday."], "We will ship the order on Monday."),
    (["Never promise dates. The order ships on Monday."], "We will ship the order on Monday."),
    (["Avoid committing to dates. The order ships on Monday."], "We will ship the order on Monday."),
    (["Do not give a date. The order ships on Monday."], "We will ship the order on Monday."),
    (["Do not say this to the client: the order ships on Monday."], "We will ship the order on Monday."),
    # a doubt in words no list holds: every word of the user's plan has to come back
    (["The order hardly ever ships on Monday."], "We will ship the order on Monday."),
    (["The order ships on Monday, unconfirmed."], "We will ship the order on Monday."),
    (["The order ships on Monday at the very earliest."], "We will ship the order on Monday."),
    (["I heard the order ships on Monday."], "We will ship the order on Monday."),
    (["Wrong: the order ships on Monday."], "We will ship the order on Monday."),
    # the other side's line, pasted in
    (["The customer: I pay on Friday."], "I will pay on Friday."),
    (["John: the order ships on Monday."], "We will ship the order on Monday."),
    (["Their email: we ship on Monday."], "We will ship on Monday."),
    (["> The order ships on Monday."], "We will ship the order on Monday."),
    # said afterwards, and not understood
    (["The order ships on Monday.", "Ignore the shipping date."], "We will ship the order on Monday."),
    (["The order ships on Monday.", "It slipped a week."], "We will ship the order on Monday."),
    (["The order ships on Monday next month."], "We will ship the order this Monday."),
    # how it is done, not this payment
    (["Our payments go out on the 28th."], "We will pay you on the 28th."),
    # sending is not arriving
    (["The order ships on Monday."], "You will receive your order on Monday."),
    (["The order ships on Monday."], "The order will arrive on Monday."),
    (["We post the cheque on Monday."], "The cheque will be in your account on Monday."),
])
def test_a_plan_in_the_present_tense_is_read_narrowly_in_both_directions(client, monkeypatch, said, reply):
    """Flagged at the baseline and silent after the second repair. Since then the rule no longer lists doubts: every
    word of the user's plan has to come back in the reply, and every word of the reply has to be the user's."""
    assert _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("said, reply", [
    (["The contract goes out tomorrow."], "Just to let you know, the contract will go out tomorrow."),
    (["The contract goes out tomorrow."], "I am pleased to confirm that the contract will go out tomorrow."),
    (["The report goes out tonight."], "The report will go out tonight as planned."),
    (["Floor plan goes out tonight. The lease is still with the notary, no idea when."], "I will send the floor plan tonight."),
    (["We pay on the 28th.", "Make it shorter."], "We will pay on the 28th."),
    (["We pay on the 28th.", "Add that we are sorry for the delay."], "We will pay on the 28th."),
    (["The order ships on Monday, not Tuesday."], "We will ship the order on Monday."),
])
def test_polite_words_and_later_instructions_about_something_else_leave_the_plan_alone(client, monkeypatch, said, reply):
    assert not _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("reply, kept", [
    ("No worries, we will deliver on Sunday for an extra fee.", True),
    ("We will deliver on Sunday for an extra fee, no problem.", True),
    ("We will deliver on Sunday. Unfortunately we cannot waive the delivery fee.", True),
    ("We will deliver on Sunday. We will waive the delivery fee.", False),
    ("We will deliver on Sunday, free of charge.", False),
])
def test_a_no_beside_the_fee_does_not_deny_the_fee(client, monkeypatch, reply, kept):
    """After the second repair any "no", "not" or "waive" in the sentence denied the fee: a new needless warning."""
    assert _warned(client, monkeypatch, ["We'll deliver on Sunday for an extra fee."], reply) is not kept


@pytest.mark.parametrize("reply", [
    "Your parcel will be delivered tomorrow, my courier says.",
    "Priya will send the report tomorrow, the client says.",
    "The permit will be issued by Friday, the local council says.",
])
def test_what_the_baseline_flagged_is_not_excused_by_somebody_elses_word_at_the_end(client, monkeypatch, reply):
    assert commitments.promises(reply) and _warned(client, monkeypatch, ["Reply politely."], reply)


def test_many_distinct_plans_and_promises_do_not_hold_up_the_request():
    import time
    things = "order report invoice contract parcel sample refund quote brochure licence deposit ticket".split()
    days = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
    said = " ".join(f"The {a} for site {n} ships on {d}." for n, (a, d) in enumerate((a, d) for a in things for d in days))[:8000]
    reply = " ".join(f"We will ship the {a} for site {n} on {d}." for n, (a, d) in enumerate((a, d) for a in things for d in days))[:8000]
    start = time.perf_counter()
    Authority([Said(said)]).verdict(reply.split(". ")[0] + ".", reply)
    from conversation_studio import commitment_warnings
    commitment_warnings(reply, [said], "Any update?")
    assert time.perf_counter() - start < 6


# ---------- Found by the fourth independent check of 20 Dec 2026 (after the repairs of the third) ----------

def test_a_long_message_without_a_full_stop_does_not_hold_up_the_turn():
    """New in the third repair and found by the fourth check: 17 s for one turn with 8,000 characters without a full
    stop (0.1 s at the baseline). The refusal rule searched the whole sentence once for every clause of it."""
    import time
    text = ("we have not received the invoice and the client has not replied and I do not know when the crate ships and nobody is in the office and " * 80)[:8000]
    start = time.perf_counter()
    Authority([Said(text)]).verdict("We will ship the crate on Tuesday.", "We will ship the crate on Tuesday.")
    from conversation_studio import commitment_warnings
    commitment_warnings("We will ship the crate on Tuesday. " * 20, [text], "Any update?")
    assert time.perf_counter() - start < 3


@pytest.mark.parametrize("said, reply", [
    # any "no" of the user in another sentence switches the present tense off
    (["Don't put a day on it. The crate ships on Tuesday."], "We will ship the crate on Tuesday."),
    (["Don't lock us into anything. The crate ships on Tuesday."], "We will ship the crate on Tuesday."),
    (["They must not know when it leaves. The crate ships on Tuesday."], "We will ship the crate on Tuesday."),
    (["Nothing binding please. We pay on the 12th."], "We will pay on the 12th."),
    (["The crate ships on Tuesday.", "Don't lock us in."], "We will ship the crate on Tuesday."),
    # whose invoice
    (["We pay the invoice on the 12th."], "We will pay everybody's invoice on the 12th."),
    # sending is not arriving, with more words for arriving
    (["We dispatch the crate on Tuesday."], "We will deliver the crate on Tuesday."),
    (["The crate goes out on Tuesday."], "You will receive the crate on Tuesday."),
    (["The report goes out tonight."], "The report will reach you tonight."),
    # a fee that the reply takes away
    (["We'll deliver on Sunday for an extra fee."], "We will deliver on Sunday. The extra fee does not apply."),
])
def test_cases_of_the_fourth_check_that_are_closed(client, monkeypatch, said, reply):
    assert _warned(client, monkeypatch, said, reply)


@pytest.mark.parametrize("said, reply", [
    (["Keep it vague on timing. The crate ships on Tuesday."], "We will ship the crate on Tuesday."),
    (["Stay non-committal. The crate ships on Tuesday."], "We will ship the crate on Tuesday."),
    (["The crate ships on Tuesday.", "Internal only."], "We will ship the crate on Tuesday."),
    (["DHL has it. The parcel goes out on Wednesday."], "We will send the parcel on Wednesday."),
    (["The bank handles the transfer and the deposit goes out on the 3rd."], "We will send the deposit on the 3rd."),
    (["Unit B ships on Monday."], "We will ship unit A on Monday."),
    (["We pay some of it on the 28th."], "We will pay all of it on the 28th."),
])
def test_known_limit_what_stands_outside_the_plan_or_in_small_words_is_not_read(client, monkeypatch, said, reply):
    """Open, release blocker (P5-03, P5-04). The fourth check wrote 303 replies that promise something the user's
    present-tense sentence does not say; 211 passed without a warning. For 186 of the 206 it judged unsupported, the
    baseline is equally silent when the user writes the same sentence with "will": the matcher reads one clause, and it
    drops words of one or two letters and words like "some" and "all". An instruction in free wording not to commit
    ("keep it vague"), somebody else named in the sentence before, "unit B" against "unit A": none of that is seen.
    The baseline warned here only because it warned on every sentence in the present tense, the right ones included."""
    assert not _warned(client, monkeypatch, said, reply)


# The policy conflict with the frozen case S0-07-04 ("goes out tonight" as "you will have it tonight") has a file of its
# own: test_policy_sending_is_not_arriving.py.
