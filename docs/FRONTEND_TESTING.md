# Frontend testing

Added after the hackathon on the `feature/post-hackathon-improvements` branch. Before this, the frontend had no automated tests.

Unit and mocked browser tests run without an application backend. Integrated tests start FastAPI on loopback with scripted providers. Neither suite requires provider credentials. (Since Phase 3 the app's only runtime provider is OpenAI; the privacy-wording tests check that the notices name OpenAI and make no absolute storage claims.)

## Layers

| Layer | Tool | Where | What it covers |
|---|---|---|---|
| Unit | Standalone Jest 30 with jsdom | `src/lib/theme.test.js`, `src/theme-contrast.test.js` | Theme preference logic (Light default, persistence, System following the OS, invalid values); WCAG AA contrast of the colour-token pairs in `theme.css`, both themes |
| Component | Jest + React Testing Library | `src/App.test.js` | Writing Studio as default and first option, studio switching and its ARIA wiring, state kept across switches, the active studio kept across theme changes, workflow guide placement and content (decorative icons hidden), theme radio group. `axios` is mocked and any unexpected call fails the test |
| Component (Conversation Studio, Phase 4A) | Jest + React Testing Library | `src/components/ConversationStudio.test.js` | The context ledger: constraints grouped by kind, empty groups hidden, every constraint sent back and nothing the server works out itself, undo and reset, a response without `constraint_kinds`. Phase 4A.1: instructions older than ten turns (bounds, dropping the oldest, undo, reset) and marking of text that came from a suggestion, through every kind of edit, dictation, clearing and restoring (Phase 4A.3) |
| Component and unit (Phase 4D) | Jest | `src/components/ConversationStudio.test.js`, `src/lib/conversation/notes.test.js` | Unconfirmed facts in a group of their own, sent back with their label, undone; a repeated AI note listed as still applying, a new one as new, automatic checks always in full; the recorded notes of the Phase 4 evaluation |
| Unit (Smart Dictation, Phase 2) | Jest | `src/lib/dictation/*.test.js` | Insertion (cursor, selection, append, spacing, single-line, Unicode and Hindi, limits without truncation), the state machine (allowed transitions, stale sessions and requests), the recorder (audio-only request, format choice, stop, cancel, late permission grant, time, size and ended-track limits), local cleanup helpers |
| Component (Smart Dictation) | Jest + React Testing Library | `src/components/dictation/Dictation.test.js` | The full flow through `App` with a fake microphone (`src/testing/fakeMedia.js`) and mocked axios: privacy notice, all four fields, cancel, Escape, permission denied, delayed grant, limits, studio switch, hidden page, disabled field, reset, unmount, late responses, retries, insertion rules, over-limit review, spoken-correction confirmation, cleanup choice and failure, unsupported browser |
| Unit (suggested corrections, Phase 4C) | Jest | `src/lib/dictation/corrections.test.js` | Placing, accepting, reversing and following edits; repeated words, Hindi, emoji; invalid positions; words a suggestion would also remove; changes a cleanup may never make |
| Browser | Playwright, against the production build | `e2e/*.spec.js` | See the list below |
| Browser with the real backend (Phase 4E) | Playwright, `npm run test:integrated` | `e2e-integrated/workflows.spec.js` | Nine workflows across dictation and both studios. See "Both features together" |

Browser test coverage:

- **Layout:**
  - header and page at 13 viewports (320×640 to 1920×1080, plus 2560×1440 ultrawide) in both studios;
  - the same workspace width and outer margins in both studios at 1280 to 2560 px, before and after generation, with the Conversation guide aligned to it and the reply kept at a reading width;
  - header order, and the studio switch centred on desktop;
  - 44 px theme and studio touch targets on phones;
  - Conversation Studio inputs aligned and Generate on screen at five laptop and desktop sizes;
  - Writing Studio Generate on screen at 900 px and taller;
  - stacked inputs on phones, and vertical textarea resizing;
  - background coverage of the scrolled page in both themes.
- **Workflow guides:** shown before generation, gone after it without leaving a gap; no entrance animation with reduced motion.
- **Navigation and themes:**
  - Writing Studio as default and first option; a refresh returns to it and stores nothing about the studio;
  - keyboard order matches the visual order;
  - text and the active studio kept across switching, theme changes and resizing;
  - Light default, Dark and Light persistence, System following the OS;
  - visible focus on desktop and phone.
- **Flows:**
  - Conversation Studio: generation, refinement, undo, copy, reset with undo, and errors;
  - Conversation Studio preferences (Phase 4A): kept across turns, replaced on request, undone, and a length note that leaves the reply as it is;
  - Conversation Studio unconfirmed facts and repeated notes (Phase 4D) at 320, 375 and 1366 px, light and dark;
  - Conversation Studio authorisation data (Phase 4A.1): a picked suggestion is marked, stays marked through real keystrokes until the box is emptied, and older instructions still reach the server;
  - Writing Studio: loading, result and missing-key states.
- **Smart Dictation** (`e2e/dictation.spec.js`, Phase 2). Edge runs with Chromium's fake microphone (`--use-fake-ui-for-media-stream --use-fake-device-for-media-stream`), so the real `getUserMedia` and `MediaRecorder` record a synthetic tone; every `/api` call is still mocked:
  - all four fields end to end, including the uploaded `Content-Type`, size and language;
  - cancel (microphone released, nothing uploaded), permission denied (simulated in the page, since the fake device always grants), studio switch while recording, late response after cancel, error and retry;
  - request limits (Phase 2.3.1). A spent transcription cap disables every microphone with a reason and keeps typed text. A spent cleanup cap removes only cleanup, while editing, insertion and new dictation keep working. A provider rate limit stays retryable;
  - over-limit review in the refinement field, no automatic generation or refinement;
  - suggested corrections (Phase 4C): accept, reject and reverse in any order, manual edits beside and inside them, separate original and cleaned versions, one cleanup request in all, a cleaned text that changed a number cannot be chosen, other words a suggestion would remove are named before it is accepted (Phase 4C.2), conflicts in Conversation Studio checked after every decision, keyboard use and fit at 320, 375 and 1280 px in both themes;
  - keyboard-only operation and focus return, Light, Dark and System themes, 44 px touch targets and the review on a phone;
  - the controls at all 13 viewports in both studios: no overflow or clipping, counters and Clear visible, the main editor does not move, Conversation Studio inputs stay aligned.

The header-order test waits for `document.fonts.ready` before measuring (Phase 2.1). Without it, the web-font swap could re-centre the studio switch between two separate measurements; this failed 14 of 40 runs under 8 parallel workers and 0 of 40 after the fix.

The recorded Stage A live results, the transcript in which "No, wait" was lost and the real Claude cleanup, are kept unchanged in `e2e/stage-a-live.json`. They are replayed as mocks, never by calling a service:

- in unit, component and browser tests (`contradictions.test.js`, `Dictation.test.js`, `dictation.spec.js`);
- in the preview as `?mock-dictation=stageA2-replay` (alias `stageA2`), each text marked as a replay. Since Phase 3.6 the labels name the provider: the transcript as OpenAI `gpt-transcribe`, the cleanup as a historical Anthropic `claude-fable-5-2` result from before the OpenAI migration.

Writing Studio's permanent OpenAI notice (`data-testid="ws-privacy"`, Phase 3.6) is checked in `App.test.js` to stay visible after a result is generated, when the workflow guide has gone.

The live `gpt-6-luna` cleanup of the Stage A transcript from Phase 3.6 (no review notes, no corrections, both Friday statements kept) is replayed in `Dictation.test.js` (Phase 3.7): the local conflict check still blocks insertion into Conversation Studio until the text resolves it, so the safeguard does not depend on AI review notes.

The 7 Stage B live transcripts (English, Hindi and Hinglish) are replayed through the correction and conflict detectors in `contradictions.test.js`, with the warnings each produced live. They are text fixtures only; no audio is kept.

The first full Playwright run in Phase 2.3.1 had one failure in the first dictation test, "Writing Studio editor: record, transcribe…" (element not found). That test was unchanged. It then passed in a full rerun, 8 of 8 times in isolation, and in the final full run (83 of 83). The cause was not identified. A likely candidate is the 300 ms window in which "Transcribing" is visible on a cold first run. Watch for a recurrence.

The tests cover independent transcription and cleanup availability, and the stricter conflict handling. An unresolved conflict blocks insertion until the text itself resolves it, by deletion or attribution; there is no checkbox override (Phase 2.3). The "Select" helpers only select text.

The ledger groups follow `constraint_kinds` from the server. The grouping corrections of Phase 4A.4 are in the backend and tested there (`test_conversation_phase4.py`); no frontend file changed, so the Phase 4A.3 runs (257 Jest, 86 Playwright) still apply.

The cleanup answers in `e2e/mocks.js` (`CLEANUPS`, `cleanupAnswer`) were compared once with the output of the real server validation for the same texts and were identical. If `transcript_safety.py` changes, compare them again.

The shared `page` fixture answers `GET /api/dictation/status` with "not available", so the older tests see the interface exactly as before; dictation tests override that route.

## Both features together (Phase 4E)

`npm run test:integrated` opens the production build in a real browser, records from the fake microphone and sends every `/api` request to the
real FastAPI application, started by `backend/tests/integrated_server.py` on 127.0.0.1:8123 with scripted fake providers. So the requests the
browser builds, the server's validation, ledger, authorisation and checks, and what the page then shows are all the real ones. Only the AI's
answers and the sound are not. The suite starts with the existing `build/`, so run `npm run build` first after a change. It needs the Python
environment (`../.venv`, or set `PYTHON`), which is why it is separate from `test:e2e`.

It covers: corrections accepted, rejected and reversed, then inserted without generating anything; a corrected figure and a refused deadline carried
into the ledger and the checks; a dictated refinement that keeps earlier preferences and counts as the user's own words; dictation into an AI
suggestion, which does not; conflicting commitments that block insertion; undo and reset; dictation switched off; and an assumption that stays
unconfirmed until the user confirms it.

## Local preview with mock responses

```bash
npm run build
npm run preview:mock   # http://127.0.0.1:4180
```

This serves the production build with synthetic `/api` responses. No backend, key or AI service is involved.

- Conversation Studio replies are marked `mock: true`, so they carry the "Demo data" badge.
- Writing Studio output starts with "[Preview mock]".
- Every response is delayed by 0.9 s, so the loading states are visible.
- Smart Dictation is available, labelled **Demo data**. Uploaded audio is counted and discarded; transcripts start with "[Preview mock]". Choose a scenario with `?mock-dictation=<name>`: `correction` (default), `filler`, `term`, `conflict`, `multiple`, `hinglish-correction`, `ambiguous`, `hindi`, `hinglish`, `long`, `refinement`, `empty`, `failure`, `timeout`, `slow`, `risky`, `cleanup-fail`, `stageA2-replay` (alias `stageA2`). The browser asks for your real microphone; nothing it records leaves the preview server.

## Running

From `frontend/`:

```bash
npm ci
node --test scripts/lint.test.cjs
npm run lint        # also enforced during build
npm run test:unit   # unit + component, single run (npm test starts watch mode)
npm run test:e2e    # npm run build, then the Playwright tests
npx playwright test # browser tests only, against the existing build/
npm run test:integrated # both features with the real backend and fake providers, against the existing build/
```

The servers require free ports and never reuse an existing process. See [Vite migration](VITE_MIGRATION.md) for the isolated setup. `e2e/vite.spec.js` checks local assets and API failure behavior, every Writing mode, profile persistence and variations.

The browser tests serve `build/` with `e2e/serve-build.js` (Node only, port 4173 or `E2E_PORT`). They use the installed Microsoft Edge by default (`channel: "msedge"`), so no browser download is needed. To use Chrome, set `PLAYWRIGHT_CHANNEL=chrome`. To use Playwright's own Chromium, run `npx playwright install chromium`, then set `PLAYWRIGHT_CHANNEL=` (empty).

The evaluation framework (`evaluation/`, Phase 5) tests the backend only. Accepting, rejecting and reversing corrections, manual edits and late answers are covered here, not there.

## Provider isolation and network scope

- **Jest:** `axios` is replaced with a mock whose `post` rejects by default.
- **Playwright** routes page requests through `e2e/fixtures.js`. The default permits loopback and Google Fonts. Set `WRITEWISE_LOCAL_ONLY=1` to use fallback fonts. Unhandled API requests fail. The integrated suite overrides the API route to call scripted FastAPI on loopback. These page routes do not cover every process or API client.
- **Release checks** in `e2e/security-headers.spec.js` mutate in-memory copies of the approved configuration and generated HTML. They exercise the policy and asset checks without editing either file.
- **Test data** includes synthetic responses and explicitly labelled historical replays.
- **Microphone:** Jest uses `src/testing/fakeMedia.js`; Playwright uses Chromium's fake device. No test uses a real microphone.

## Dependencies added (dev only)

| Package | Why |
|---|---|
| `@playwright/test` | Real-browser layout measurement at exact viewport widths, `prefers-color-scheme` emulation, and request interception for the mocked API states |
| `@testing-library/react` (v14, the React 18 line) | Rendering components in Jest |
| `@testing-library/jest-dom` | DOM assertions such as `toBeVisible` and `toHaveAttribute` |

`jest.config.cjs` maps `@/` to `src/`, transforms JSX with Babel, resets mocks and loads `src/setupTests.js`. Jest 30 resolves Axios and Radix exports directly.

## Layout checks

`.app-root` hides horizontal overflow, so the page never scrolls sideways even when something is cut off. `e2e/layout.js` therefore measures the elements themselves:

- header parts that overlap, are clipped, or sit outside the header;
- studio and theme buttons whose labels are clipped;
- any visible element that reaches past the viewport edge, except content inside an element that deliberately scrolls or clips it, such as the writing mode bar.

When run against the build from before the header fix, these checks failed at 320, 768, 1366, 1600 and 1920 px.
