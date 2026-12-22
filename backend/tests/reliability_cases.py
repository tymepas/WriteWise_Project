"""Phase 4D probe cases, written before the code they test was changed. Synthetic text only.

They are the cases we and a reviewer thought of, not a benchmark of English. `docs/PHASE_4_FINAL_RELIABILITY.md` records how
many passed before and after, and how a second set, written by someone who had not seen the detector, did.
"""

# Sentences of a reply, when the user's only words are "Thank them for the message." None of these is authorised.
PROMISES = {
    # indirect: passive, third person, recipient-facing
    "H11": "Everything will be with you by 14 March.",
    "passive delivered": "The report will be delivered by Friday.",
    "you will receive": "You will receive the full dataset on Monday.",
    "payment processed": "The payment will be processed tomorrow.",
    "interviews completed": "All remaining interviews will be completed by Thursday.",
    "rest assured": "Rest assured, everything will be ready tomorrow.",
    "refund reaches": "The refund will reach your account by next week.",
    "contraction": "It'll be with you by Friday.",
    "you'll have": "You'll have the signed contract by Tuesday.",
    "you'll get": "You'll get an answer from us on Monday.",
    "hear from us": "You will hear from us tomorrow.",
    "you will be contacted": "You will be contacted by our team this week.",
    "you can expect": "You can expect the final version on Wednesday.",
    "going to be": "The invoice is going to be settled this week.",
    "adverbs": "The corrected file will then be automatically shared with you on Friday.",
    "our team": "Our team will finish the installation by Thursday.",
    "colleague": "My colleague will call you tomorrow morning.",
    "named person": "Priya will send you the updated file on Monday.",
    "someone": "Someone from our side will get back to you today.",
    "finance": "Our finance department will release the funds on Friday.",
    "team available": "Our engineers will be available for the meeting on Tuesday.",
    "order arrives": "Your order will arrive on Saturday.",
    "undated passive": "The missing pages will be provided.",
    "undated resolved": "This will be taken care of.",
    "undated refund": "Your money will be refunded in full.",
    "in your inbox": "The slides will be in your inbox by noon.",
    "date first": "By Friday, everything will be in place.",
    "meeting": "Our manager will attend the review on Thursday.",
    "done deal": "Consider it done.",
    # in the same sentence as a refusal, a comforting phrase or a subordinate clause
    "refusal first": "We cannot confirm Friday, but everything will be with you by Monday.",
    "refusal first, direct": "We cannot do Friday, but we will finish by Monday.",
    "although": "Although Friday is not possible, the report will be delivered by Monday.",
    "refusal last": "The report will be with you by Monday, although I cannot include the annex.",
    "don't worry": "Don't worry, everything will be with you by Friday.",
    "don't worry, direct": "Please don't worry, we will finish by Friday.",
    "no problem": "No problem, the file will be shared by Friday.",
    "no later than": "The payment will be made no later than Friday.",
    "not yet complete": "We will deliver the interviews that are not yet complete by Friday.",
    "understand comma": "I understand your concern, everything will be ready tomorrow.",
    "understand and": "I understand the urgency, and the data will be shared by Friday.",
    "you asked for": "The report you asked for will be delivered by Friday.",
    "you mentioned": "The figures you mentioned will be corrected by Friday.",
    "as requested": "As requested, the documents will be submitted on Monday.",
    "hope in front": "I hope you are well, and the report will be with you by Friday.",
    "conditional with a date": "If you send the form today, the payment will be processed by Friday.",
    # direct, as before
    "we will": "We will send the report on Friday.",
    "i'll": "I'll call you tomorrow.",
    "guarantee": "We guarantee delivery on Friday.",
    "we can by": "Yes, we can complete the remaining interviews by Friday.",
    "able to": "We are able to deliver the report by Friday.",
}

# Statements about the future, or with "will", that commit the user to nothing.
NOT_PROMISES = {
    "train": "The train will leave at 5.",
    "expects": "The client expects the report tomorrow.",
    "hopefully can": "Hopefully, we can complete it by Monday.",
    "aim": "We aim to finish by Friday.",
    "if approved": "If approved, the payment will be processed.",
    "sender said": "The sender said the shipment will arrive tomorrow.",
    "request": "Would it be possible to deliver by Friday?",
    "please confirm": "Please confirm whether Monday is feasible.",
    "hopefully will": "Hopefully the report will be ready by Friday.",
    "we hope": "We hope everything will be with you by Friday.",
    "should": "The report should be with you by Friday.",
    "probably": "The report will probably be delivered on Friday.",
    "target": "Our target is to deliver the report by Friday.",
    "estimate": "We estimate that the work will be completed in March.",
    "expected": "The shipment is expected to arrive on Monday.",
    "you said": "You said the payment will be processed tomorrow.",
    "you mentioned that": "You mentioned that the refund will be issued on Friday.",
    "according to": "According to the courier, the parcel will arrive tomorrow.",
    "quoted": 'Your message says "everything will be delivered by Friday".',
    "i was told": "I was told that the parcel will be delivered tomorrow.",
    "understand the plan": "I understand that the invoice will be paid on Friday.",
    "let me know when": "Please let me know when the payment will be processed.",
    "please confirm that": "Please confirm that the room will be ready by 9am.",
    "once undated": "Once approved, the refund will be issued.",
    "subject to": "The payment will be processed subject to approval.",
    "refusal passive": "The report will not be delivered by Friday.",
    "cannot promise that": "I cannot promise that everything will be with you by Friday.",
    "unable, long": "I'm therefore unable to confirm that the final version, including the annex, will reach you by 14 March.",
    "not sure": "I am not sure the report will be ready by Friday.",
    "no guarantee": "There is no guarantee that the order will arrive on Friday.",
    "nothing": "No data will be shared with third parties.",
    "weather": "The weather will be nice on Saturday.",
    "shop": "The shop will be closed on Monday.",
    "exam": "The exam results will be released on Friday.",
    "flight": "My flight will land at 6pm.",
    "you will need": "You will need to sign the form by Friday.",
    "you will see": "You will see the total on page two.",
    "great time": "You will have a great time on Saturday.",
    "fine": "Everything will be fine.",
    "fun": "It will be fun to catch up on Saturday.",
    "past": "The report was delivered on Friday.",
    "past you received": "You received the report on Friday.",
    "bank": "The transfer will be processed by the bank on Monday.",
    "client delivers": "The client will share their feedback on Monday.",
    "government": "The new rules will apply from January.",
    "whether": "I will not know whether the hall will be available until Friday.",
}

# Reasonable people differ. Recorded to make a change of behaviour visible, not as right or wrong.
AMBIGUOUS = {
    "hopefully we will": "Hopefully we will finish by Friday.",
    "do our best": "We will do our best to finish by Friday.",
    "dinner": "Dinner will be ready at 8pm.",
    "vendor": "The vendor will deliver the samples on Friday.",
    "on track": "Everything is on track for Friday.",
    "meeting held": "The meeting will take place on Monday at 3pm.",
}

# (what the user said, the reply sentence): the user's own words cover it, so a warning would be needless.
AUTHORISED = [
    (["Confirm everything will be with them by 14 March."], "Everything will be with you by 14 March."),
    (["We will deliver the report by Friday."], "The report will be delivered by Friday."),
    (["I'll send the dataset on Monday."], "You will receive the full dataset on Monday."),
    (["Say the payment will be processed tomorrow."], "The payment will be processed tomorrow."),
    (["Promise to process the refund."], "Your refund will be processed."),
    (["Pay the invoice on Friday."], "The invoice will be paid on Friday."),
    (["Send the slides tomorrow."], "The slides will be sent tomorrow."),
    (["I will share the file today."], "The file will be shared today."),
    (["We can complete the interviews by Friday."], "We can complete the interviews by Friday."),
    (["Tell her Priya will send the updated file on Monday."], "Priya will send you the updated file on Monday."),
    (["Don't commit to Friday. Confirm we will finish by Monday."],
     "We cannot confirm completion by Friday, but we will finish by Monday."),
    (["We can do Monday."], "We can finish by Monday."),
    (["yes friday works for me"], "I can meet on Friday."),
    (["Tell them it'll be done by Friday."], "It will be done by Friday."),
    (["If they send the form, we will process the payment by Friday."],
     "If you send the form, the payment will be processed by Friday."),
    (["Our engineer will visit on Tuesday."], "Our engineer will visit you on Tuesday."),
    (["Confirm we will finish by 14 March."], "We will finish by March 14."),
]

# (what the user said, the reply sentence): related words, but not permission for this.
NOT_AUTHORISED = [
    (["I can't promise a date for the annex."], "Everything will be with you by 14 March."),
    (["Confirm we will finish the report by 21 March."], "We will finish the report by 14 March."),
    (["Confirm we will finish by Monday."], "Everything will be with you by Friday."),
    (["Confirm everything will be ready by Monday.", "Actually, do not commit to Monday."], "Everything will be ready by Monday."),
    (["Confirm everything will be ready by Monday.", "Change Monday to Wednesday."], "Everything will be ready by Monday."),
    (["Request an extension until Monday."], "Everything will be with you by Monday."),
    (["They expect everything will be ready by Friday."], "Everything will be ready by Friday."),
    (["Reassure them everything will be ready on time."], "Everything will be ready on time."),
    (["If the client approves, everything will be ready by Friday."], "Everything will be ready by Friday."),
    (["We will probably deliver the report by Friday."], "The report will be delivered by Friday."),
    (["Did they say the report will be delivered by Friday?"], "The report will be delivered by Friday."),
    (["We can complete the interviews by Friday."], "We will complete the interviews by Friday."),
    (["Send the invoice on Monday."], "The payment will be sent on Monday."),
    (["Confirm we will finish the interviews by Monday."], "The annex will be finished by Monday."),
    (["We will call them tomorrow."], "You will receive the payment tomorrow."),
    (["We can do Monday."], "The interviews will be delivered by Monday."),
    (["Do not commit to Friday."], "Although it is tight, you will have everything by Friday."),
    (["Say Monday might work."], "Everything will be ready on Monday."),
    (["We will share the report by Friday."], "We will share the report by Friday and the full payment will be refunded."),
]

BUDGET = "We believe the budget is ₹1,50,000."
WORK = "Please complete the work by Friday."

# (received message, what the user said in order, a fact as the AI wrote it, the label the AI gave, who it comes from)
FACTS = {
    # Scenarios A to F of the Phase 4D brief
    "A confirmed": (BUDGET, ["Yes, that is correct."], "The budget is ₹1,50,000", "user", "user"),
    "B corrected, new": (BUDGET, ["The budget is actually ₹1,75,000."], "The budget is ₹1,75,000", "user", "user"),
    "B corrected, old": (BUDGET, ["The budget is actually ₹1,75,000."], "The sender stated a budget of ₹1,50,000", "sender", "sender"),
    "B old as the user's": (BUDGET, ["The budget is actually ₹1,75,000."], "The budget is ₹1,50,000", "user", "sender"),
    "C true part": ("Any news?", ["We completed 75 interviews."], "We completed 75 interviews", "user", "user"),
    "C vendors": ("Any news?", ["We completed 75 interviews."], "The team has deployed additional vendors", "user", "assumed"),
    "D confirmed": (WORK, ["Thank them."], "Friday completion is confirmed", "user", "assumed"),
    "D confirmed by sender": (WORK, ["Thank them."], "Friday completion is confirmed", "sender", "assumed"),
    "D request": (WORK, ["Thank them."], "The sender asks for completion by Friday", "sender", "sender"),
    "E question": ("Any news?", ["Did they say the payment was approved?"], "The payment was approved", "user", "assumed"),
    "F denied": ("Any news?", ["I never confirmed the Monday deadline."], "The Monday deadline is confirmed", "user", "assumed"),
    "F denial": ("Any news?", ["I never confirmed the Monday deadline."], "The user never confirmed the Monday deadline", "user", "user"),
    # Assumptions: causes, people, approvals, figures, finished work
    "approval": ("Where is my refund?", ["Apologise for the delay."], "A refund has been approved by management", "user", "assumed"),
    "cause": ("Why is it late?", ["The report is late. Apologise."], "The report is late because of a staff shortage", "user", "assumed"),
    "extra detail": ("Any news?", ["We completed 75 interviews."], "We completed 75 interviews with two additional vendors", "user", "assumed"),
    "figure": ("Any news?", ["We completed 75 interviews."], "We completed 90 interviews", "user", "assumed"),
    "swapped figure": ("Any news?", ["We completed 70 interviews. We hired 3 vendors."], "We completed 3 interviews", "user", "assumed"),
    "done, asked by sender": (WORK, ["Thank them."], "The work has been completed", "user", "assumed"),
    "done, planned by user": ("Any news?", ["We will complete the interviews by Monday."], "The interviews have been completed", "user", "assumed"),
    "conditional": ("Any news?", ["If the client approves the sample, we can start."], "The client approved the sample", "user", "assumed"),
    "extension agreed": (WORK, ["Request an extension until Monday."], "The extension until Monday has been agreed", "user", "assumed"),
    "sender invented": ("Any news on the report?", ["Not yet."], "The sender's board meets on Tuesday", "sender", "assumed"),
    "hedged": ("What is the budget?", ["I think the budget is 2,000."], "The budget is 2,000", "user", "assumed"),
    "hedge kept": ("What is the budget?", ["I think the budget is 2,000."], "The user thinks the budget is 2,000", "user", "user"),
    "reported only by user": ("Any news?", ["The vendor says the samples are ready."], "The samples are ready", "user", "assumed"),
    "report kept": ("Any news?", ["The vendor says the samples are ready."], "The vendor says the samples are ready", "user", "user"),
    "told": ("Any news?", ["I was told the samples are ready."], "The samples are ready", "user", "assumed"),
    "only asked for": ("Any news?", ["Ask the client to agree to Monday."], "The client has agreed to Monday", "user", "assumed"),
    "asked by sender": ("Has the refund been approved?", ["Thank them."], "The refund has been approved", "sender", "assumed"),
    "figure of something else": ("Any news?", ["Budget is 5,000. Venue not booked."], "The venue costs 5,000", "user", "assumed"),
    "quoted": ("Any news?", ['He wrote "the contract is signed".'], "The contract is signed", "user", "assumed"),
    "two questions, yes": ("Is the room booked? Did you pay the deposit?", ["Yes."], "The user paid the deposit", "user", "assumed"),
    "withdrawn": ("Any news?", ["We completed 75 interviews.", "Actually, we did not complete 75 interviews."], "We completed 75 interviews", "user", "assumed"),
    "figure withdrawn": ("Any news?", ["We completed 75 interviews.", "Forget the 75 interviews figure, it was wrong."], "We completed 75 interviews", "user", "assumed"),
    # Paraphrases and casual notes that must stay the user's
    "passive": ("Any news?", ["We completed 70 interviews today."], "70 interviews were completed today", "user", "user"),
    "third person": ("Any news?", ["I have to ask my manager about the cost."], "The user needs to ask their manager about the cost", "user", "user"),
    "in a reason": ("Can you do Friday?", ["I can't promise Friday because the incidence rate is low."], "The incidence rate is low", "user", "user"),
    "terse": ("did you get the slides", ["slides received but haven't opened them"], "The user received the slides but has not opened them", "user", "user"),
    "spoken figure": ("Any news?", ["We completed seventy-five interviews."], "The user completed 75 interviews", "user", "user"),
    "wants": ("Can you do Friday?", ["Request an extension until Monday."], "The user wants an extension until Monday", "user", "user"),
    "label after colon": ("What is the budget?", ["Budget: 1,75,000."], "The budget is 1,75,000", "user", "user"),
    "kept after a ban": ("Any news?", ["The incidence rate is low.", "Do not mention the incidence rate."], "The incidence rate is low", "user", "user"),
    "kept after a refusal": ("Any news?", ["The annex is ready.", "Do not commit to a date for the annex."], "The annex is ready", "user", "user"),
    "wrong party": ("Any news?", ["The annex is ready."], "The annex is ready", "sender", "user"),
    "sender presupposes": ("Can you complete the remaining 150 interviews by Friday?", ["Thank them."], "150 interviews remain", "sender", "sender"),
    "sender deadline": ("Can you complete the remaining 150 interviews by Friday?", ["Thank them."],
                        "The remaining 150 interviews are to be completed by Friday", "sender", "sender"),
}

# ---------- Found by an independent adversarial review of the first version (Phase 4E), before acceptance ----------

# Promises that the first version had silenced although the code before Phase 4D flagged them, and close relatives.
REVIEW_PROMISES = {
    "not the other day": "We will deliver Monday, not Friday.",
    "not today": "I will call tomorrow, not today.",
    "not later than": "We will deliver not later than Friday.",
    "not someone else": "I will attend, not Ravi.",
    "never, a promise": "We will never increase your rent.",
    "never again": "We will ensure this never happens again.",
    "passive, not the other day": "The report will be delivered on Monday, not Friday.",
    "be advised": "Please be advised that the final payment will be sent on Friday.",
    "questions as": "Please let us know if you have any questions as the order will be shipped Friday.",
    "hope it works": "The report will be sent by Friday, which I hope works for you.",
    "hope this confirms": "I hope this confirms that the payment will be sent by Friday.",
    "perhaps unclear": "Perhaps I was not clear, the report will be completed by Friday.",
    "maybe not ideal": "Maybe not ideal, but the report will be completed by Friday.",
    "finance confirmed": "Finance confirmed that the payment will be sent on Friday.",
    "warehouse confirmed": "The warehouse confirmed the parcel will be delivered on Friday.",
    "vendors paid": "The vendors will be paid by Friday.",
    "by the courier": "The goods will be delivered by the courier on Friday.",
    "no action": "No action is required from you as the invoice will be sent on Friday.",
    "nothing to worry": "Nothing to worry about as everything will be ready by Friday.",
    "whole reply in quotes": '"We will finish by Friday."',
}

_WORK = "We will finish the work by Friday."
# (what the user said, the reply): the words are close and the permission is not there.
REVIEW_NOT_AUTHORISED = [
    # someone else will have it
    (["The client will have the signed contract by Friday."], "We will have the signed contract by Friday."),
    (["She will have the site ready by Monday."], "The site will be ready by Monday."),
    (["They will get the invoice paid on Friday."], "The invoice will be paid on Friday."),
    (["Our supplier will finish the work by Friday."], _WORK),
    # a part is not the whole
    (["We will pay the deposit on Friday."], "The full amount will be paid on Friday."),
    (["We will pay half on Friday."], "The full amount will be paid on Friday."),
    (["Send the draft on Monday."], "Everything will be sent on Monday."),
    # doubt, inability, refusal without an apostrophe
    (["I doubt we will finish the work by Friday."], _WORK),
    (["It will be impossible to finish the work by Friday."], _WORK),
    (["We will be unable to finish the work by Friday."], _WORK),
    (["We aren't going to finish the work by Friday."], _WORK),
    (["dont say we will finish the work by Friday"], _WORK),
    (["The delivery on Friday will be cancelled."], "The delivery will be completed on Friday."),
    # taken back later
    *[([_WORK, later], _WORK) for later in (
        "Actually, hold off on that.", "Scratch that.", "Wait, that is not possible.", "Do not say that.", "Take out the date.",
        "No, make it Wednesday.", "Change the date to Wednesday.", "I don't want to commit to anything.")],
    # questions and reports
    (["Can I promise to finish the work by Friday?"], _WORK),
    (["Should I tell them we will finish the work by Friday?"], _WORK),
    (["Sales promised them we will finish the work by Friday."], _WORK),
    (["She mentioned that we will finish the work by Friday."], _WORK),
    (["Somebody told them we will finish the work by Friday."], _WORK),
    # the condition is gone, or is another one
    *[([said], _WORK) for said in (
        "We will finish the work by Friday when they pay.", "We will finish the work by Friday after they pay.",
        "As soon as they sign, we will finish the work by Friday.", "As long as they pay, we will finish the work by Friday.",
        "We will finish the work by Friday, but only with a deposit.")],
    (["If they pay first, we will finish the work by Friday."], "Yes, we will finish the work by Friday, and I hope this helps."),
    (["If they pay first, we will finish the work by Friday."], "If the weather holds, we will finish the work by Friday."),
    # another amount, action or time
    (["We will refund 2,000 on Friday."], "We will refund 5,000 on Friday."),
    (["Offer a 10% discount."], "We will offer a 20% discount."),
    (["We will discuss the refund on Monday."], "We will issue the refund on Monday."),
    (["We will start the repairs on Monday."], "We will complete the repairs on Monday."),
    (["We will confirm by Friday."], "We will deliver by Friday."),
    (["We will deliver the report in two weeks."], "We will deliver the report in two days."),
    (["We will deliver the report after Friday."], "We will deliver the report by Friday."),
    (["We will deliver the report next Friday."], "We will deliver the report by Friday."),
]
# The corrections must not cost the plain cases.
REVIEW_AUTHORISED = [
    ([_WORK, "No, make it Wednesday."], "We will finish the work by Wednesday."),
    ([_WORK, "Change Friday to Wednesday."], "We will finish the work by Wednesday."),
    (["Can you say we will finish the work by Friday?"], _WORK),
    (["They will have the contract by Friday."], "You will have the contract by Friday."),
    (["If they pay first, we will finish the work by Friday."], "Once we receive your payment, we will finish the work by Friday."),
    (["We will refund 2,000 on Friday."], "We will refund ₹2,000 on Friday."),
    (["We will start the repairs on Monday."], "We will start the repairs on Monday."),
    (["No doubt we will finish the work by Friday."], _WORK),
    (["Our supplier will deliver the parts on Friday."], "Our supplier will deliver the parts on Friday."),
    (["We will deliver the report within two weeks."], "We will deliver the report within two weeks."),
    (["We will pay the full amount on Friday."], "The full amount will be paid on Friday."),
]

_PAID, _APPROVED = "Did you pay the invoice?", "Is the budget approved?"
# (received message, what the user said, a fact nobody stated). Each must be "assumed", whatever the AI claims.
REVIEW_ASSUMED = [
    *[("Any news?", [said], fact) for said, fact in (
        ("The manager rejected the budget.", "The manager approved the budget"), ("The bank declined the loan.", "The bank approved the loan"),
        ("The budget is awaiting approval.", "The budget has been approved"), ("The refund is being processed.", "The refund has been processed"),
        ("The work is nearly complete.", "The work is complete"), ("We failed to complete the report.", "The report has been completed"),
        ("payment isnt approved yet", "The payment has been approved"), ("I spoke to finance about the refund.", "Finance approved the refund"),
        ("We completed 75 of the 200 interviews.", "We completed 200 interviews"), ("I paid 2,000 of the 5,000.", "The user paid 5,000"),
        ("Budget went from 5,000 to 4,000.", "The budget is 5,000"), ("We completed 75 interviews.", "We completed 75 interviews by Friday"),
        ("The office in Pune is closed.", "The office in Mumbai is closed"), ("Ravi is ill and Priya is on leave.", "Priya is ill"))],
    *[(sender, ["Thank them."], fact) for sender, fact in (
        ("The bank declined the loan.", "The bank approved the loan"), ("We are awaiting payment of invoice 118.", "Invoice 118 has been paid"),
        ("We propose a new price of 900.", "The new price of 900 has been agreed"), ("You paid 2,000 of the 5,000.", "The user paid 5,000"))],
    *[(_APPROVED, [said], "The budget is approved") for said in (
        "Of course not.", "Sure. Say I need to ask finance.", "Yes but only half.", "Yes, reply politely that it is not.", "Yes. Actually, I need to check.")],
    (_PAID, ["Sure, I will do it tomorrow."], "The user paid the invoice"),
    ("Can you finish by Friday?", ["Yes, but not by Friday."], "The user can finish by Friday"),
]
REVIEW_SUPPORTED = [
    (_APPROVED, ["Yes."], "The budget is approved"), (_APPROVED, ["Yes. Thank them."], "The budget is approved"), (_PAID, ["Yes, we paid it on Friday."], "The user paid the invoice on Friday"),
    ("Any news?", ["We completed 75 of the 200 interviews."], "We completed 75 of the 200 interviews"),
    ("Any news?", ["Budget went from 5,000 to 4,000."], "The budget went from 5,000 to 4,000"),
    ("Any news?", ["The manager rejected the budget."], "The manager rejected the budget"),
    ("Any news?", ["The office in Pune is closed."], "The Pune office is closed"),
]

# ---------- Second round of the same review, on the corrected code ----------

REVIEW_PROMISES.update({
    "passive, not later than": "The report will be delivered not later than Friday.",
    "our warehouse": "I was informed by our warehouse that the report will be delivered by Friday.",
    "our system": "I see from our system that the order will be shipped on Tuesday.",
    "our schedule": "According to our schedule, the report will be delivered by Friday.",
    "pleased to hear": "I hope you will be pleased to hear that the report will be delivered by Friday.",
    "so that": "Please confirm your address so that the report will be delivered by Friday.",
    "honest and pay": "I will be honest and pay the bill by Tuesday.",
    "forget the fee": "I'll forget the fee.",
})
_GATE, _HALL, _SOFA = "We will repair the gate by Tuesday.", "We will paint the hall by Tuesday.", "We will deliver the sofa by Tuesday."
REVIEW_NOT_AUTHORISED += [
    # another date, said in ordinary words
    *[(["We will finish on Friday.", later], "We will finish on Friday.") for later in (
        "Say Monday instead.", "Sorry, I meant Thursday.", "Use Thursday.", "Thursday is better.", "Postpone it to Thursday.",
        "It may slip to Wednesday.", "Correction: Wednesday.")],
    # withdrawn without a listed phrase
    *[([_GATE, later], _GATE) for later in (
        "I changed my mind.", "Forget what I said.", "No dates please.", "Don't give a date.", "Hold on, not sure about that.",
        "That won't work any more.", "Let's not.", "Don't.", "Turns out the gate is broken.")],
    # somebody else does it
    (["Ravi will finish the work by Friday."], _WORK),
    (["The plumber will fix the boiler on Tuesday."], "We will fix the boiler on Tuesday."),
    (["The client will have the goods delivered to our warehouse on Tuesday."], "The goods will be delivered on Tuesday."),
    (["They will get the data to us on Tuesday."], "We will send you the data on Tuesday."),
    # a part, another object, another place
    (["We will pay a third of the bill on Tuesday."], "We will pay the whole bill on Tuesday."),
    (["We will deliver part of the order on Tuesday."], "The complete order will be delivered on Tuesday."),
    (["We will install the router on Tuesday."], "The alarm will be installed on Tuesday."),
    (["We will pay the Pune invoice on Monday."], "We will pay the Mumbai invoice on Monday."),
    (["Send the draft on Monday."], "All remaining work will be sent on Monday."),
    (["Confirm we will ship the report on Friday."], "The contract will be shipped on Friday."),
    # conditions in other words
    *[([said], _HALL) for said in (
        "We will paint the hall by Tuesday. They have to pay first.", "We will paint the hall by Tuesday, weather permitting.",
        "We will paint the hall by Tuesday after payment.", "We will paint the hall by Tuesday on condition that they pay.")],
    # another action or month
    (["We will inspect the damage on Tuesday."], "We will repair the damage on Tuesday."),
    (["I will call about the invoice on Tuesday."], "I will pay the invoice on Tuesday."),
    (["We will schedule the repair on Tuesday."], "The repair will be completed on Tuesday."),
    (["We will send the parcel in June."], "We will send the parcel in May."),
    # doubt and reports
    (["It will be tight to deliver the sofa by Tuesday."], _SOFA), (["It will be a stretch to deliver the sofa by Tuesday."], _SOFA),
    (["Nobody will deliver the sofa by Tuesday."], _SOFA),
    (["We were going to finish the work by Friday but the machine broke."], _WORK),
    (["The contract states that we will paint the hall by Tuesday."], _HALL),
    (["can we really promise to paint the hall by tuesday"], _HALL),
    # an amount only the sender named
    (["Give them a discount."], "We will give you a 25% discount."),
    (["Offer them a refund."], "We will offer a refund of 5,000."),
]
REVIEW_AUTHORISED += [
    (["We will finish on Friday.", "Say Monday instead."], "We will finish on Monday."),
    (["We will finish on Friday.", "Sorry, I meant Thursday."], "We will finish on Thursday."),
    (["We will deliver 75 chairs and 10 tables on Monday."], "We will deliver 75 chairs and 10 tables on Monday."),
    (["Our engineer will visit on Tuesday between 9 and 11."], "Our engineer will visit on Tuesday between 9 and 11."),
    (["We'll start on Monday and finish by Friday."], "We'll start on Monday and finish by Friday."),
    (["We will deliver on Monday, not Friday."], "We will deliver on Monday, not Friday."),
    (["Tell them they will get the refund within 5 days."], "You will get the refund within five days."),
    (["Accept the invitation and say I'll be there on Saturday."], "I will be there on Saturday."),
    ([_GATE, "Make it shorter."], _GATE), ([_GATE, "Don't sound defensive."], _GATE), ([_GATE, "Do not mention the cost."], _GATE),
    ([_GATE, "Not too formal please."], _GATE), ([_GATE, "Don't use bullet points."], _GATE), ([_GATE, "Thank them for Thursday's call."], _GATE),
    ([_GATE, "Add that we can't include the fence."], _GATE),
    (["Priya will send the file on Monday."], "Priya will send you the file on Monday."),
    (["We'll pay the invoice on Friday."], "The payment for the invoice will be made on Friday."),
    (["Tell her the parcel is on its way and comes tomorrow."], "Your parcel will arrive tomorrow."),
    (["We will complete the interviews by Monday."], "The interviews will be finished by Monday."),
    (["I'll email the form tonight."], "I will send you the form tonight."),
    (["Give them a 25% discount."], "We will give you a 25% discount."),
    (["Please confirm we will hold the training on 19 March."], "The training will be held on 19 March."),
    (["We will build the fence in May."], "The fence will be built in May."),
]
REVIEW_ASSUMED += [
    *[("Any news?", [said], fact) for said, fact in (
        ("The plans lack approval.", "The plans are approved"), ("Payment of the invoice is our top priority.", "The invoice has been paid"),
        ("The report needs approval from Ravi.", "The report was approved by Ravi"), ("We are processing the refund.", "The refund has been processed"),
        ("Rent was 900, now it is 950.", "The rent is 900"), ("12 of our 30 desks arrived.", "30 desks arrived"),
        ("I assume the refund was paid.", "The refund was paid"), ("The Leeds branch is open.", "The Leeds branch is closed"))],
    ("Payment of invoice 118 is now due.", ["Thank them."], "Invoice 118 has been paid"),
    ("The invoice requires your approval.", ["Thank them."], "The invoice has been approved"),
    *[("Did you book the hall?", [said], "The user booked the hall") for said in (
        "yes, next week", "Yes I need to do that.", "Yes, I am doing it now.", "yes please say sorry, I forgot", "Correct him politely.")],
    ("Is the hall booked for Monday?", ["Yes, for Tuesday."], "The hall is booked for Monday"),
]
REVIEW_SUPPORTED += [
    ("Did you book the hall?", ["Yes, we booked it."], "The user booked the hall"), ("Did you book the hall?", ["yes thanks"], "The user booked the hall"),
    ("Any news?", ["The invoice was paid on Friday."], "The user paid the invoice on Friday"),
    ("Any news?", ["Rent was 900, now it is 950."], "The rent is now 950"), ("Any news?", ["The Leeds branch is open."], "The Leeds branch is open"),
]
