# WriteWise: roadmap and improvement backlog

## Current priorities · 29 December 2026

- **Python backend maintenance, 31 December 2026:** a local candidate updates FastAPI and Starlette, makes the Production packages exact (B-8) and binds the usage guard to the endpoint. It needs an independent review, a protected Preview and the owner's decision before a release. See [SECURITY.md](../SECURITY.md#python-backend-maintenance--31-december-2026).
- After that release the evaluation framework of Phase 20.1 has to be brought together with the new `main` and qualified again. Its results belong to the earlier packages.
- Open and not part of that candidate: when several versions are asked for and the model returns one of them blank, Writing Studio passes the blank one on.
- The owner verifies invalidation of the historical Emergent credential and reviews provider usage; history treatment is a separate decision.
- Maintain the verified replacement source-only recovery backup with an independently retained, unexposed passphrase. The owner accepted the documented fixture exclusions; review a safe fixture recovery strategy before claiming full regression parity. The restored source build, nine integrated fake-provider workflows and representative backend tests passed, but two unit suites and mocked browser collection were blocked by excluded fixtures. Source-only recovery does not preserve Git history or infrastructure settings. A full-history backup remains separately deferred pending credential verification, acceptance of retained sensitive history and explicit approval.
- Reconcile provider spending configuration, assess remaining frontend and Python dependency exposure, and improve Python dependency reproducibility. The latest recorded frontend audit snapshot contains outstanding findings; audit counts do not establish production exploitability.
- Independent review of the [local Zod candidate](VITE_MIGRATION.md#zod-maintenance--29-december-2026) concluded on 29 December 2026 with **APPROVE WITH NONBLOCKING FOLLOW-UPS**. Track supported Jest, Istanbul and jsdom updates for the five remaining test advisories. Repeat protected Preview validation after an authorized push and obtain a separate security decision before release. The two Windows sandbox concurrency failures passed natively. Their precise cause remains open.
- Adapt the evaluation framework under E-1 before private validation or any separately authorized paid evaluation. Product reliability, conversation latency and ledger work, dictation browser/language validation and other product work can proceed under their own appropriate authorizations.
- Complete ownership, licensing and third-party review before any separately authorized licensing implementation; existing declarations remain unchanged.

### Dictation release and deferred reliability work

- **N2 · Dictation keyboard focus.** Released and verified on 29 December 2026 in [PR #11](https://github.com/tymepas/WriteWise_Project/pull/11), Production commit `9a4b35302537f40a34e464b9582ee85a92e62eae`. Production checks covered the interface and consent notice without starting recording. Repeated Enter after **Stop recording** could submit audio. N2 moves focus to a message after recording and retryable failures and guards against concurrent duplicate transcription requests. In local synthetic Edge tests, N2-1 prevented a held key from starting or restarting recording or reopening dictation after closing the dialog (Path C). N2-2 adds repeated Space coverage for **Transcribe** and **Transcribe again**. See [N2 validation results](SMART_DICTATION.md#n2-local-validation-28-december-2026).

**Deferred as of 28 December 2026**

- **N2-3. Duplicate transcript cleanup requests.** Address during provider reliability work, preferably before controlled live cleanup evaluations.
- **N2-4. Possible repeated screen-reader announcements.** Check in a manual screen-reader session.
- **N2-5. A held Enter can add blank lines to a transcript.** Revisit if users report it.

**Dependency maintenance · 29 December 2026.** At assessment, the N2 Production build used Zod 3.25.76 for Hooks lint. The fix for [GHSA-mrhx-c7xc-m3w5](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5) was implemented and validated locally with Zod 4.6.7. Any maintenance release requires separate owner approval. The N2 acceptance expires on 15 January 2027.

The dated roadmap below retains the earlier release context.

Open work after the release of 23 December 2026. Nothing here is scheduled. The order is a recommendation; each item needs its own decision.

## First: the evaluation framework

**E-1. Adapt the evaluation framework to this backend and bring it into this repository.**

The framework (free and paid evaluation with a sealed network, datasets, blind review, cost ledger) lives in [`WriteWise_Companion`](https://github.com/tymepas/WriteWise_Companion/tree/companion-final/evaluation). It can evaluate this backend from there, and its free evaluation passed on the release candidate. Its own suite does not pass against this backend: run here, 495 tests passed, 71 failed and 17 could not start. The causes are known:

- this backend sends `store: false`, and the controls for paid batches refuse a request that differs from the plan, so **a paid batch cannot be run against the released backend as things are**;
- the framework replays eight recorded result files that live under the Companion's `docs/`; three of them hold dictation transcripts, and one test depends on an answer key that must stay closed;
- the tests' placeholder recordings are refused now that the audio is counted;
- this backend writes a line to the log at start.

Until this is done, nothing in this repository measures the quality of the three features, and the private evaluation and the human review of the released backend cannot be run with it.

## Then: keep what is live dependable

| Id | Item | Why |
|---|---|---|
| B-8 | Pin the provider SDK in `api/requirements.txt` (today `openai>=3.19.2,<4`) | every build resolves the newest version; the tests ran on one version and production may run another |
| B-7 | Treat a key that contains whitespace or control characters as not configured; log the class of the underlying cause when a provider call fails | on 23 December a malformed key value passed every check, the feature reported "available", and the first request failed with an unexplained connection error |
| B-1 | Conversation Studio: refinement latency | a refinement took 107 seconds with one automatic retry (60 seconds per attempt, the route is cut off at 150); a discarded attempt may still be billed |
| B-2 | Conversation Studio: a constraint appeared twice in the Context Ledger | correctness of what the user sees; not yet reproduced |
| D-1 | `backend/.env.example` still opens with "One key serves every feature" | true locally, not on a deployed server |

## Next: Smart Dictation quality and reach

| Id | Item |
|---|---|
| B-3 | Transcription inaccuracies seen in the first real-microphone test: collect examples (sentence spoken, transcript, language setting), then decide between language hints, keywords and the prompt |
| B-4 | Real-microphone tests in Chrome, Firefox and Safari (macOS and iOS). A recording that cannot be counted is refused before any provider request, so the risk is a feature that does not work in that browser |
| B-5 | The "Additional context" and refinement fields with a real microphone, more evidence for Hindi and Hinglish, and Bot Protection with an audio upload |

## Later: platform and product

- A spend limit per key, so that one feature cannot use the whole budget.
- Bot Protection: evaluate Challenge mode. Attack Mode stays the emergency switch.
- If shared counters are ever wanted: the dormant store (SECURITY.md, section 11), with a secret salt for the client hash.
- Conversation Studio: a clear message when the provider declines a request; rename the internal prompt.
- B-6: run locally under uvicorn, the access log's formatter fails on every request because of the application's safe-logging records. Noise only.
- Product ideas from the original roadmap: generation history, download as `.txt` or `.docx`, more quick templates, sharing by link. History and sharing would need storage, which the product principles exclude today.

## Decisions that stand

- No sign-in, no stored user communication, no application database.
- Request limits are never described as spending caps.
- The distinct-key safeguard stays: each feature spends on its own key.
- Smart Dictation shows the original transcript and inserts nothing before the user has reviewed it.
