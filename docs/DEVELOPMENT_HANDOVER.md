# WriteWise: development handover

## Phase 19 frontend

[The migration guide](VITE_MIGRATION.md) describes Vite, standalone Jest, environment isolation and local evidence. The original CRA release baseline was PR #9 (`681194e`), a documentation-only merge after PR #8. Verify the deployed build and runtime separately.

## Historical checkpoint — 24 December 2026

Production at https://write-wise-project.vercel.app corresponds to `main` merge commit `c36e3fc3ef93ac3ffa94bf134a37f894205487c2` (PR #8). PR #6 removed obsolete Emergent integrations and assets from current source; PR #7 patched the affected postcss-selector-parser copies; PR #8 hardened additional frontend dependencies. These changes do not resolve historical credential or ownership questions, or all remaining dependency advisories.

WriteWise provides Writing Studio, Conversation Studio and Smart Dictation. The React 18 frontend uses CRA/CRACO and Tailwind; FastAPI runs through a Vercel Python function with direct server-side OpenAI integration. There is no application sign-in or database. Optional profile and theme preferences can persist in browser localStorage. Submitted text and audio are processed by the backend and provider; application behavior does not establish provider retention practices.

Previously reported PR #8 release checks passed: 322 frontend unit tests, 117 mocked browser tests, nine fake-provider integrated browser tests and the production build. Production smoke checked the homepage, assets, headers, status endpoints and interface entry points without live AI requests. A protected Preview without provider credentials hid Conversation and Dictation; the owner approved the merge using the available checks and prior fake-provider evidence. Full live-provider operation was not reverified after PR #8. Earlier backend evidence is a separate historical run.

The pre-migration npm audit snapshot reported 54 affected package entries (one critical, 30 high, 14 moderate and nine low) and 79 distinct advisory URLs. These are not counts of independently exploitable production vulnerabilities. The critical websocket-driver path was assessed as development tooling; remaining frontend exposure and Python dependencies need review. Historical Emergent credential invalidation remains unverified. Ownership and licensing review is outstanding; implementation of the preferred future licensing direction is deferred.

A source-only encrypted recovery artifact has been created and its 214 restored files matched the reviewed checksums. The restored build, nine integrated fake-provider workflows, nine selected studio/theme browser tests and representative backend tests passed. Some unit and mocked browser suites could not run completely because privacy-sensitive or unreviewed fixtures were excluded. The owner accepted these documented source-only coverage limitations; complete regression recovery remains unestablished. A separately encrypted replacement was decrypted and all 214 files matched the same reviewed checksums. The prior representative functional evidence applies to these matching files; backup confidentiality depends on owner passphrase handling and local access controls. Complete regression recovery remains unestablished. This snapshot does not contain Git history, provider credentials, repository or provider settings, or the excluded evaluation assets. See the [roadmap](ROADMAP.md) for recovery and modernization work.

The following sections record the earlier release and should be read as historical where their checkpoint or platform status differs from this update.

State of 23 December 2026, after the release of Conversation Studio and Smart Dictation. What to do next is in the [roadmap](ROADMAP.md); what protects the application is in [SECURITY.md](../SECURITY.md).

## 1. What is live

Production: https://write-wise-project.vercel.app , built from `main` of this repository. The release is tagged `release-2026-12-23`.

| Feature | What it does | Model setting |
|---|---|---|
| Writing Studio | ten writing modes, including Prompt mode; integrity findings; secret redaction in every mode | `OPENAI_MODEL` |
| Conversation Studio | a reply to a received message from a stated intention, with a Context Ledger and refinement | `OPENAI_CONVERSATION_MODEL` |
| Smart Dictation | record, transcribe, review the original transcript, optional cleanup with selective corrections, insert; four fields | `OPENAI_TRANSCRIPTION_MODEL`, `OPENAI_DICTATION_CLEANUP_MODEL` |

Product principles: no sign-in, no stored user communication, no application database. OpenAI is the only AI provider at run time.

## 2. Architecture

- **Frontend:** React 18 with Vite 8 and Tailwind 3 in `frontend/`. Design tokens; light, dark and system theme.
- **Backend:** FastAPI in `backend/`, served on Vercel as one Python function through `api/index.py`. Requests are stateless (`store: false`).
- **Deployment:** Vercel. A merge to `main` deploys to production. `vercel.json` sets the build, the `/api` rewrite and the page security headers (a Content-Security-Policy with two script hashes, Permissions-Policy and four more).
- **Protection in the code:** `usage_guard.py` decides which feature may run where and fails closed; `request_security.py` limits body size and time per route, sets the API headers and CORS, and keeps secrets out of logs; `audio_validation.py` counts the length of every recording from the audio itself before anything is sent, and refuses what it cannot count.
- **Protection on the platforms:** a Vercel Firewall rule (POST under `/api/`, 10 per address per 60 seconds, answered 429) and the provider's hard monthly spend limit, with a separate API key for each feature.
- **Dormant:** a shared counter store (`usage_store.py`, Upstash REST). Implemented and tested, unused; an optional upgrade described in SECURITY.md, section 11.

## 3. Production configuration (names only)

Three different keys: `OPENAI_API_KEY` (Writing Studio), `OPENAI_CONVERSATION_API_KEY`, `OPENAI_DICTATION_API_KEY`. A key that repeats another feature's key closes the feature that repeats it.

Models and switches: `OPENAI_MODEL`, `OPENAI_CONVERSATION_MODEL`, `OPENAI_TRANSCRIPTION_MODEL`, `OPENAI_DICTATION_CLEANUP_MODEL`, `GUARD_PLATFORM_CONTROLS` (`firewall,spend-limit`), `DICTATION_ENABLED`, `DICTATION_CLEANUP_ENABLED`, `DICTATION_ALLOW_REMOTE`, `CORS_ORIGINS`.

Must stay absent in a deployment: `DICTATION_MOCK`, `CONVERSATION_STUDIO_MOCK`, `GUARD_DAILY_*` and the other `GUARD_*` count limits, `UPSTASH_*`, `KV_REST_*`, `WRITEWISE_DEPLOYED`.

A variable applies only to deployments made after it was set. Preview deployments hold no provider key and sit behind Vercel Authentication.

## 4. Working on it

- **Change process.** `main` is protected: a pull request, the `Vercel` check, the branch up to date, no force push. Merge with a merge commit. Every merge deploys.
- **Tests.** Run `python -m pytest backend/tests --ignore=backend/tests/integration` in a credential-free environment. From `frontend/`, use `npm run test:unit`, `npm run test:e2e` and `npm run test:integrated`. The integrated suite starts FastAPI with scripted providers and uses a fake microphone. See [FRONTEND_TESTING.md](FRONTEND_TESTING.md).
- **Local run.** `backend/.env.example` lists every setting. Off a deployed server Smart Dictation answers local requests only.
- **Non-billable checks.** Use GET requests to `/api/`, `/api/conversation/status` and `/api/dictation/status` under the appropriate deployment authorization. Avoid submitting provider workflows.
- **Rollback.** Vercel Instant Rollback (on the Hobby plan: the previous production deployment only); a revert pull request for a lasting rollback; the Writing Studio reliability commit `3222d0f` can be reverted alone; a feature closes at once when its key is disabled at the provider.

## 5. Where the history is

| What | Where |
|---|---|
| The original WriteWise up to Prompt mode | this repository, tag `pre-companion` |
| The release with all three features | this repository, tag `release-2026-12-23` (pull requests 2 and 3) |
| The hackathon submission of 15 December 2026 (Conversation Studio) | [`WriteWise_Companion`](https://github.com/tymepas/WriteWise_Companion), tag `hackathon-submission-2026-12-15` |
| Development after the hackathon: reliability stages 1 to 7, Smart Dictation, the evaluation framework and its reports | [`WriteWise_Companion`](https://github.com/tymepas/WriteWise_Companion/tree/companion-final), tag `companion-final` |

The application code of the Companion was brought into this repository by content, without its history. The two repositories share no commits.

**The evaluation framework stays in the Companion repository for now.** It evaluates this backend from there (`python -m evaluation free --backend <path to backend>`), but its own test suite and its controls for paid batches expect the Companion's backend. Adapting it is the first item of the roadmap.

## 6. Known limitations

- **Writing Studio** can change meaning in ways no word rule sees. See [COMMUNICATION_INTEGRITY.md](COMMUNICATION_INTEGRITY.md).
- **Conversation Studio:** refinements can be slow (one took 107 seconds with an automatic retry); a constraint appeared twice in the Context Ledger once; the answer to a provider refusal is a generic error; the system prompt still names "WriteWise Companion" internally.
- **Smart Dictation:** verified with a real microphone in Edge only; transcription inaccuracies were observed; the evidence for Hindi and Hinglish is one speaker before the integration, and two of the four fields were not tested with a real microphone. See [SMART_DICTATION.md](SMART_DICTATION.md).
- **Spending:** one monthly limit is shared by the three keys and is enforced with a delay. Request limits are per address and region; they are not spending caps. There is no sign-in.
- **Evidence:** the private evaluation and the human review have not been run on the released backend.
