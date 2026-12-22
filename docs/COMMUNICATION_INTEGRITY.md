# Keeping the user's meaning: how it works today, and what to build

18 Dec 2026. An assessment, **decided by the owner on 18 Dec 2026** ([decision](#owners-decision-18-dec-2026)). **Nothing proposed here is built,** and no Communication Integrity Engine exists.

| Label | Means |
|---|---|
| **Today** | read in the code at `cfe4a4c` |
| **Observed** | measured in Phase 5 |
| **Tried** | throwaway patches in a copy outside the repository; none of it is kept in the application. Written by the development agent and run on sets it knows. **Weak evidence:** an independent review then found a side effect in every one within a short time, because the sets hold no near misses |
| **Proposed** | needs the owner's yes |

## Owner's decision, 18 Dec 2026

| | Decided |
|---|---|
| Way of working | **Targeted repairs inside the existing modules.** Existing utility functions are reused only where a demonstrated need justifies it |
| Engine | **No separate Communication Integrity Engine now.** It is neither built nor rejected for good. The question is reopened if targeted repairs repeatedly fail the regression and semantic validation requirements of the [roadmap](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/RELIABILITY_ROADMAP.md#when-a-stage-is-done-proposed) |
| Aim | Communication integrity stays a core product objective |
| Second model | Model-assisted secondary verification (option C) is **deferred** until the targeted repairs and the prompt improvements have been evaluated. Its cost and waiting figures below are planning estimates, not measurements of a built verifier |
| Trials | The [trials](#what-the-trials-say) are experiments in scratch copies: not tested repository code and not accepted fixes. **The P5-07 trial did not repair the live L5-07 failure.** The side effects the independent reviewer found become regression cases in stage 0 |

What follows was written before the decision and is kept as written, apart from this section and the notes marked "owner".

## Recommendation

**Do not build an engine. Repair each feature where the fault is, and share only a few existing text functions.** (Option A, with a small part of B.)

1. The three features fail for three different reasons, so one engine would not fix them: Writing Studio has no check, Conversation Studio misreads, cleanup has one wrong exit.
2. The causes lie in single places and can be named. But the repairs are **not** as small as the causes: every first patch did harm somewhere else ([trials](#what-the-trials-say)). That speaks for small steps with near misses tested first, not for moving everything at once.
3. What can be shared already is: the figure, date and promise functions are pure and can simply be imported.
4. The one gap that rules cannot close, invented content in Writing Studio, calls for **a better prompt first,** then perhaps a second model for that feature alone. Neither has been tried. Not for an engine.

**How sure is this?** The code gives a clear picture, and nothing found speaks for an engine. That repairs in place will hold is **not shown yet:** stage 0 of the [roadmap](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/RELIABILITY_ROADMAP.md) and the stages after it have to show it. Look at the question again if they repeatedly do not (owner, 18 Dec 2026), or when a second feature really needs the same new check.

## How a text travels today

| | Writing Studio | Conversation Studio | Cleanup |
|---|---|---|---|
| Entry | `server.generate_text` (`server.py:629`) | `conversation_studio.run_turn` (`:970`) | `transcript_cleanup.cleanup` (`:417`), called by `dictation.py` |
| Secrets removed | **only in Prompt mode** (`:585`) | yes (`:511`) | yes |
| Prompt | `build_mode_task` (`:218`), `build_prompt` (`:366`) | `SYSTEM_PROMPT`, `build_user_content` (`:477`) | `SYSTEM_PROMPT` (`:131`) |
| Answer | free JSON, `request_model` (`:529`), without `store: false` | strict schema, `openai_structured`, `store: false` | the same |
| **Check of the meaning** | **none.** Only invented placeholder lines go (`:484`); Prompt mode checks links | `merge_ledger` (`:727`), then `commitment_warnings` (`:628`), then length and topics | `validate` (`:307`): `rebuild`, `place_corrections`, then `risk_flags` |
| What the user sees | text, scores, one "suggestion", for job applications "why you fit". **The answer has no field for a warning** | reply, facts by person, constraints, changes, warnings (`check` or `model`) | text, suggestions to accept or reject, notes, flags |
| Last check in the browser | none | shows warnings before copying | a second word check (`cleanup.js`), positions again (`corrections.js`), conflicts (`contradictions.js`) |

**The user's words are the only permission** in Conversation Studio (`user_said`, `:574`). Text from a suggestion, the sender, a draft or the ledger never counts. That is right and must stay. Dictated text that is inserted and sent counts as the user's own: so a fault in cleanup can become a permission.

## The safeguards, and where they fail

All are word patterns without a model, except the notes the models write. About 180 compiled patterns and word lists in the four conversation modules and some 25 in the transcript modules.

| Safeguard | Reads, gives | Known faults | Tests | Use elsewhere |
|---|---|---|---|---|
| **Is it a promise?** `promises` (`conversation_commitments.py:292`) | a sentence; its promising parts | silent on things ("the chairs will ship on Monday"): P5-01 | 47 reliability, 127 labelled sentences | **Writing Studio** (added promises) |
| **Did the user allow it?** `Authority.verdict` (`conversation_authority.py:441`) | the user's words and a sentence; authorised, refused, changed ... | `_GRANTS` (`:85`) knows "will", not "goes out tonight" or "we refund": P5-07. Any shared object is enough (`matches`, `:396`): P5-04. Commas in conditions: P5-06 | 45 authority tests | none: only here does a user give permission |
| **May it stand in the ledger?** `_unconfirmed_promise` (`conversation_studio.py:717`) | a ledger entry | uses another trigger (`FUTURE`) than the reply check, so **one sentence is refused here and accepted there** (L5-07). Reads "not known when ... will" as a promise: P5-19 | ledger tests | none |
| **Whose fact is it?** `Provenance.source_of` (`conversation_facts.py:303`) | a fact and both people's words; user, sender, assumed | needs 65% of the words, so true facts in other words are unconfirmed: P5-08. Word order and many opposites unseen: P5-03 | 55 new and 190 older facts | no: Writing Studio has one source |
| **Did the user ask for this change?** `supports_change` (`conversation_instructions.py:712`) | an instruction and an entry | removes "Actually" as an opening word (`:194`) and then looks for "actually" as a sign of a correction; "ignore" is not on the list (`:701`): **the whole cause of L5-04**, P5-02 | 66 Phase 4 tests | none |
| **Was it already done?** `_DONE` (`conversation_studio.py:544`) | a reply | does not see "No" before "has been made": P5-20 | some | Writing Studio, later |
| **Only the spoken words** `rebuild` (`transcript_safety.py:218`) | transcript and proposal; the transcript's words again | a full stop that cuts a condition passes, unless it stands directly beside one of the listed words (`_choose_gap`, `:341`): P5-22 | 24 + 80 tests, 49 damaged answers | **no.** Writing Studio has to reword |
| **May this be offered?** `problem_with`, `place_corrections` (`:516`, `:544`) | a suggestion | undone damage is offered; unsaid names pass: P5-21 | the same | no |
| Secrets `redact_secrets` | any text | basic | API tests | **all of Writing Studio** |
| Positions `utf16`, `corrections.js` | text and position | none known | unit and browser tests | no |

### Repeated, and is that bad?

| | Where | Judgement |
|---|---|---|
| "Not" | five lists in Python (`conversation_instructions.py:28`, `_authority:61`, `_commitments:115`, `_facts:43`, `transcript_safety.py:39`), two in JavaScript | **mixed.** Inside Conversation Studio the lists differ by accident: one knows "nobody", another does not. One function for "is this statement denied?" would help there. The transcript needs a list of words, not of statements, in two languages: leave it |
| Dates | `times` (conversation), `DATES` (transcript), two in JavaScript | different jobs: normalised dates to compare, words to protect. Leave |
| Figures | `amounts` (conversation), `_details` (transcript) | the same reasons. `amounts` already equates "1.75 lakh" and "1,75,000" |
| Server and browser word lists for cleanup | `transcript_safety.py`, `cleanup.js` | **meant as two independent checks,** but copied by hand and no longer equal: the browser misses the Hindi words for days, today and tomorrow in Devanagari, the Hindi day names in Latin script, "nahee" and "promises". A small test that compares them is enough |
| Cutting into clauses | four different ways in the conversation modules | a risk when one is changed. Do not merge now; P5-06 needs only one of them |
| Warnings | `TurnWarning` (message, source), `RiskFlag` (kind, message) | see [contract](#one-form-for-findings) |

## Three ways to go on

| | **A: repair in place** | **B: shared functions, rules per feature** | **C: B, and a second model as reader** |
|---|---|---|---|
| Finds more | where the cause is known: yes | the same as A; no new finding by itself | probably, for invented content and turned-round relations. **Not measured** |
| False alarms | testable per rule | one change hits three features | unknown; a model can be wrong convincingly |
| Work | small steps, each with its own gain | large, before the first gain for a user | the largest, and a live evaluation |
| Upkeep | the patterns stay, 180 of them | fewer lists, but more coupling | a second prompt and model to watch |
| Testing | existing sets and tests | everything, every time | never fully repeatable |
| Waiting | under 1 ms | under 1 ms | +1.3 s as measured for `gpt-6-luna`, about 45% of a Writing Studio answer, unless it comes after the text |
| Cost per text | none | none | about $0.0002 with `gpt-6-luna` (+6%); about $0.002 to $0.004 with a terra model (+60 to 110%) |
| Privacy | nothing new | nothing new | the same text is sent a second time |
| Languages | English, some Hindi | the same | better, probably |
| Into the original WriteWise | file by file, as planned | a new module everything depends on | and a new setting, failure and bill |
| Today's behaviour | changes only where repaired | risk everywhere | stays; notes are added |

**B alone moves code and corrects nothing.** The recommended way does take its useful part: importing functions that exist. **C is the only way seen to find W5-22,** but for one feature, after the cheaper means.

## What the trials say

First patches, thrown away. "Known sets" are the development and regression sets; the side effects were found by an independent reviewer (an AI agent) and reproduced.

**Rechecked, 18 Dec 2026 (owner's request):** each trial copy was compared with the committed code and differs from it only in its patched module. Each trial was then rebuilt from a clean export of the tracked code plus that module, with no copy of the working directory, and the reviewer's probes were run again offline. Every side effect in the table reproduces: besides the two intended denials, six real claims of finished work lose their warning (P5-20); seven decoy instructions now remove a fact, and "Ignore that, I mixed it up" still does not (P5-02); "The floor plan will go out tonight" stays refused and "the raw dataset will be uploaded" is silently allowed (P5-07); spoken corrections and "cooper netties" to "Kubernetes" are no longer offered (P5-21); right full stops go and five cut conditions stay (P5-22). **These are scratch-copy results. None of them is tested repository code or an accepted fix.**

| Trial | Helps | Harms | Conclusion |
|---|---|---|---|
| **P5-20:** a "no" or "nothing" before "has been" means nothing was done | the wrong note in L5-09 goes; known sets unchanged. The fact there stays "unconfirmed" (P5-08) | **silences real false claims:** "No further action is needed as your refund has been processed" | the "no" has to belong to the subject of "has been" |
| **P5-02:** "ignore", "disregard", "scratch" as signs of taking back | L5-04 right, with the live answer too; known sets unchanged | facts may also go after "They ignore our rent reminders" or "Mention the **scratch** on the door". "Ignore that, I mixed it up" and "Sorry, it was 104 tickets" are **not** repaired | the word must be an instruction about this very fact |
| **P5-07:** read "goes out", "we refund" as "will" | L5-03 right, with the live answer too; one false alarm less (9 of 36) | **L5-07 stays wrong with the live answer:** "will go out" is still refused. Silently allowed then: "the **raw** dataset will be uploaded" (C5-038), and habits read as promises ("Normally we refund within 5 days, but check with Priya first") | **not alone, and not by swapping words.** Today the false alarm hides P5-04 |
| **P5-21:** do not offer undone damage; refuse a lost "not" or condition and unsaid words | offers from damaged answers 13 instead of 50; the 15 expected suggestions stay when the model **lists** them | when the model applies a spoken correction silently, the right offer is lost too (8 of 10). "doctor sheikh" to "Dr Shaikh" is refused. About 7 of the 13 left are still harmful ("Shaw" to "Shah") | the direction is right; spoken corrections must be recognised first |
| **P5-22:** no new full stop shortly before "only", "unless", "as long as", "in case" | three examples right; the 48 expected texts unchanged | right full stops go: "We met Priya she only speaks Hindi". Still cut: "We will pay. But not before Friday." | wider than "before only"; perhaps better **pointed out** than prevented |
| **Writing Studio by rules:** figures, dates, "not", conditions, promises, boasts about the user | on the 23 live texts 5 notes, 1 of them useful (an unasked offer, W5-07) | 3 wrong. W5-36 only through a rule made for it. **W5-22: nothing** | useful against changed figures and promises. They **do not find invented content** |
| **Notes by rule:** similar names, two days for one thing | K5-13 and K5-19; no false alarm in 48 texts | misses "Meera/Mira". K5-17 and K5-18 are out of reach | two cheap notes are possible |

**Of the 50 offers from damaged answers** (37 of 54 answers, two free sets) ten are the very correction the speaker made, and a few are harmless. About 35 are harmful by reading. So the plain number must not be used as a measure of harm.

## Rules per feature (proposed)

| | Writing Studio | Conversation Studio | Cleanup |
|---|---|---|---|
| **Stays free** | wording, order, tone; leaving out side matters in Summarize and Shorten; helpful explanation in Expand; anything the user asks for in Prompt mode | new promises, if the user gives them in any grammar | punctuation, capitals, filler sounds |
| **Must hold** | figures, dates, names, "not", conditions, who does what; nothing new about user, recipient, place, offer or procedure | the user's latest word wins, also informally; each thing needs its own permission; sender, draft and unconfirmed facts give none | every word, language and script; position of each suggestion |
| **Special** | Summarize may drop a condition only if the statement goes too. Expand may explain, not invent. Profile: no stronger than written ("Hindi" is not "fluent") | a withdrawn fact leaves the ledger and stays out of replies; an unclear withdrawal makes it unconfirmed | a lost "not", condition or name is never offered as a correction. A spoken correction ("sorry", "I mean") still is. Owner: see the [correction policy](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/RELIABILITY_ROADMAP.md#smart-dictation-corrections) |
| **Never** | word-for-word checks | treating the ledger as permission | applying something without a click |

## When to do what (proposed)

| What was found | Do | Not |
|---|---|---|
| certain: a figure, date or "not" of the source is missing or new; a lost word | **cleanup:** keep the source. **Writing:** a short note beside the text. **Conversation:** warning with the sentence | change or cut the text quietly |
| probable: a promise without a matching permission | warning that says **"This commitment could not be matched to your instructions"**, with the sentence and both readings. Owner: [warning language](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/RELIABILITY_ROADMAP.md#warning-language) | **"a promise you did not make"**, as today. A pattern that finds nothing is no proof |
| the fact is there in other words, or not clear | show it under "unconfirmed" | leave it out of the ledger, as in L5-07 |
| the user takes something back, unclear what | make the fact unconfirmed and ask once | keep it as the user's, as in L5-04 |
| a suggestion loses a "not", a condition or a name, or adds something unsaid | refuse it, unless it is the speaker's own correction or a plausible recognition correction; keep the original and say in a note that the AI read this place differently | offer it with a hint |
| contradiction or unclear reference | a note that names both sides | pick one |
| the model's answer cannot be used | a clear message; the user's text stays | a second answer of lower quality without saying so |
| nothing certain | say nothing | a note to be on the safe side. Six wrong notes in 15 turns cost trust in the right one |

**User action is needed only** for sending, for accepting a suggestion, and for settling a contradiction before dictated text becomes an intention (already so).

## Which building blocks to share

| | Used today by | Also by | Verdict |
|---|---|---|---|
| Figures `amounts`, dates `times`, `sentences` | conversation | Writing Studio | **import as they are.** Move to a neutral file only when that has proved itself |
| Promise wording `promises` | conversation | Writing Studio | **import** |
| `redact_secrets` | three places | all Writing Studio modes | **use it there** |
| "Is this denied?" | four lists in conversation | Writing Studio, perhaps | **one function inside conversation** |
| Names | parts of two modules | cleanup notes, Writing Studio | small function where needed; share when the second one exists |
| Unicode normalisation | each its own | | no: transcripts need exact positions, the rest does not |
| Clauses, relations, "has the meaning changed?" | | | no: no dependable rule is known. This is where a model would come in |
| Permission, whose fact, exact positions | one feature each | | **no.** They belong to one feature |
| Severity, confidence | | | no: a pattern has no honest confidence |

## One form for findings

Two forms exist: `TurnWarning {message, source}` and `RiskFlag {kind, message}`. Writing Studio has none. **Proposed, later and only by adding:** Writing Studio gets an optional list `notes` of `{kind, message, quote}`; `TurnWarning` gets an optional `kind`, so that equal notes can be merged and counted. Old clients keep working. No common schema, no confidence value, no "recommended action" for machines: no part of the application would read them.

## Not known

- Whether a second model finds invented content dependably, and how often it is wrong. It can be tried on 93 texts that exist already (23 live answers, 34 seeded changes of meaning, 36 good ones) for about $0.02. **Deferred by the owner;** any paid comparison needs its own bounded approval.
- How often real users write in the present tense, take things back informally, or lose trust through wrong notes.
- Whether the repairs hold on new cases. The trials used known ones.
