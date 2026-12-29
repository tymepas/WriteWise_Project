# Smart Dictation

Speak instead of typing, review the text, then put it into the field. Built after the hackathon in the WriteWise Companion repository (branch `feature/post-hackathon-improvements`, Phase 2, 15 to 16 December 2026) and brought into WriteWise on 22 December 2026. It was not part of the Build Day submission.

**Update, 23 December 2026: released.** Smart Dictation is live in production with cleanup, under the database-free configuration of [SECURITY.md](../SECURITY.md), section 8: a key of its own, the audio counted on the server before anything is sent, the platform firewall rule and the provider's spend limit. Sections below that describe it as local-only or not deployed record the state before the release; the table and the notes marked with that date are current. Older reports this document links to are in the Companion repository.

**Status (be precise):**

| | |
|---|---|
| Implemented | Yes, record-and-transcribe MVP in all four primary fields |
| Mock-tested | Yes: backend (fake SDK clients), Jest component tests (fake microphone), Playwright |
| Browser-tested | Yes: Microsoft Edge (Chromium) with Chromium's built-in fake microphone; real `getUserMedia` and `MediaRecorder`, mocked API |
| Physical microphone tested | **Yes.** Stage A (16 Dec 2026): two recordings by the user, one browser and microphone (not recorded which). **23 Dec 2026:** Microsoft Edge, two recordings (10.3 and 14.9 seconds; the server's count equalled the browser's timestamps) and one cleanup against the release build locally, then a transcription (1.57 s) and a cleanup (3.38 s) in production. Chrome, Firefox and Safari are not verified with a real microphone |
| Live provider tested | **Stages A and B (16 Dec 2026):** 10 `gpt-transcribe` transcriptions and 4 cleanups with Anthropic's `claude-fable-5-2`, about $0.185 in total. Results: [stage A](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/dictation-evaluation/stage-a-results-2026-12-16.json), [stage B](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/dictation-evaluation/stage-b-results-2026-12-16.json) |
| Cleanup provider | **OpenAI since Phase 3** (`OPENAI_DICTATION_CLEANUP_MODEL`, candidate `gpt-6-luna`): implemented, mock-tested, and live-tested on 10 transcripts in Phase 3.6 (8 recorded, 2 synthetic): no meaning changes, better readability than Claude, but no review notes in any case. Stage A and B cleanup evidence is from Claude. See [PROVIDER_MIGRATION_OPENAI.md](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/PROVIDER_MIGRATION_OPENAI.md) |
| Recorded-result replay | The live Stage A transcript and cleanup, replayed without any AI service: `frontend/e2e/stage-a-live.json`, used by tests and the preview (`?mock-dictation=stageA2-replay`) |
| Reviewed | Phase 2.1 technical review (16 Dec 2026); fixes listed under "Phase 2.1 review" below |
| Hindi and Hinglish quality | **Limited evidence** (Stage B, one speaker): facts and negations kept; Hinglish came back in Devanagari script; language hints not tested live |
| Deployed | **Yes, since 23 Dec 2026** (https://write-wise-project.vercel.app). On a deployed server live dictation needs `DICTATION_ALLOW_REMOTE=1`, a key of its own and the owner's declaration of the platform controls; without them it stays closed and hidden |

It is **not** live word-by-word transcription. The user records a clip (up to 90 seconds), stops, and then chooses to transcribe it.

## User flow

1. Click the microphone beside a field. Before the first recording on a page, a short privacy notice is shown and the user chooses **Start recording**. After that, the microphone button itself starts recording.
2. While recording: a timer (`0:12 / 1:30`), **Stop recording** and **Cancel**. Pauses are fine.
3. After stopping: the recording is kept in memory and **nothing has been sent**. The user chooses **Transcribe**, **Record again** or **Discard**, and can change the spoken language.
4. Review (mandatory): an editable transcript, the character count and the space left in the field, warnings to check numbers, names, dates, negations, deadlines and commitments, and any possible spoken self-corrections.
5. Optional **Clean up transcript** (reworked in Phase 4C, see [PHASE_4C_DICTATION_CORRECTIONS.md](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/PHASE_4C_DICTATION_CORRECTIONS.md)): a cleaned version with routine changes only (filler sounds, punctuation, capitals), and suggested corrections that the user accepts or rejects one by one. The user chooses a version and can edit it.
6. **Use transcript** puts the confirmed text into the field. Nothing is generated, applied or sent.

Cancel, Escape and the close button discard the session without touching the field.

## Supported fields

| Field | Component | Limit | Notes |
|---|---|---|---|
| Writing Studio: Your text | `App.jsx`, `#main-input` | 12,000 | Control in `.editor-meta`, before the counter and Clear |
| Writing Studio: Additional context | `App.jsx`, `#context-input` | 2,000 | Single line: line breaks become spaces (shown in review) |
| Conversation Studio: What you want to say | `ConversationStudio.jsx`, `#cs-intent` | 2,000 | Possible spoken corrections must be confirmed before use |
| Conversation Studio: Refinement instruction | `ConversationStudio.jsx`, `#cs-instruction` | 1,000 | Control between the box and Apply. Never presses Enter or Apply. Corrections must be confirmed |

Not included: the received-message field (usually pasted). A possible future enhancement.

## Architecture

```
frontend/src/lib/dictation/
  recorder.js        getUserMedia + MediaRecorder session: format choice, limits, release, permission race
  state.js           the state machine (phases, allowed transitions, stale-action protection)
  insertion.js       cursor-aware insertion plan; never truncates
  cleanup.js         local whitespace normalisation, spoken-correction hints, word diff with risk marks, forbidden changes
  corrections.js     suggested corrections: placing, accepting, rejecting, following the user's edits (Phase 4C)
  transcription.js   API calls (status, transcribe, cleanup) and safe error messages
frontend/src/components/dictation/
  DictationProvider.jsx   owns the single session, lifecycle guards, focus handling
  DictationDialog.jsx     privacy notice, recording, recorded, transcribing and error steps
  TranscriptReview.jsx    editable review, capacity, cleanup comparison, confirmation
  DictationControl.jsx    the microphone button for one field
  Dictation.css
backend/
  dictation.py              routes, configuration, feature and access gates, bounded upload, container check
  transcription_provider.py OpenAI transcription (one request, no retries, no fallback)
  transcript_cleanup.py     cleanup prompt, schema, validation, deterministic risk checks, labelled mock
  transcript_safety.py      rebuilds the cleaned text from the spoken words, places suggestions (Phase 4C)
```

`server.py` only registers the router, adds one validation label and closes the transcription client on shutdown. The existing generation and conversation code, and every existing prompt, are unchanged. Cleanup calls `openai_structured.generate_json` (Phase 3; before that, Anthropic through `anthropic_provider.generate_json`) with its own model, effort, token cap, timeout and retry count; Conversation Studio passes its own values, so neither feature's settings affect the other (a test checks this).

A different speech engine (on-device, streaming, another provider) can replace `transcription_provider.py` and the `transcribe()` call in `transcription.js` without changing the UI.

### States

`idle` (dialog open, ready) -> `requesting_permission` -> `recording` -> `recorded` -> `transcribing` -> `reviewing` <-> `cleaning`, plus `error` and `cancelled`. The allowed transitions are a table in `state.js`. Every action carries its session id and every request its request id; anything from an older session or request is ignored.

## Microphone lifecycle and safeguards

- Microphone access is requested only after a click, audio only (`video: false`). Echo cancellation, noise suppression and automatic gain control are requested as best-effort browser features.
- One session for the whole app. While a dialog is open, every other microphone button is disabled and a second start is ignored.
- Tracks are stopped the moment recording stops or is cancelled. If the user cancels while the browser's permission prompt is open and permission arrives later, the returned tracks are stopped immediately.
- Recording **stops and is kept** (never uploaded) when: the user stops it, the 90 s limit is reached, it approaches the 3 MB limit (90%), the studio changes, the page is hidden, the field becomes disabled (a generation or refinement started), or the browser ends the microphone track (disconnected device).
- The session is **cancelled and discarded** when: the user cancels or presses Escape, the conversation is reset, the field is removed while recording, or the app unmounts.
- A pending permission request is cancelled by the same events.
- Requests use `AbortController`. Cancelling stops WriteWise waiting; it does not undo processing or billing at the provider. There are no automatic retries anywhere in the dictation path.
- **N2 safeguards.** [N2 reached Production](https://github.com/tymepas/WriteWise_Project/pull/11) on 29 December 2026 after independent review. Production checks verified both studios and the availability endpoints. The first-use privacy notice opened and was cancelled without recording. The refinement control was confirmed in the served code only. Production checks did not exercise transcription, cleanup or generation. N2 checks with real microphones, physical mobile devices, Firefox, Safari and screen readers remain outstanding. In local synthetic Edge tests on 28 December, focus moved to a status or error message after recording stopped, during transcription and after a retryable failure. The microphone button, **Start recording**, **Record again**, **Transcribe** and **Transcribe again** ignored repeats from a held Enter or Space. Fresh presses, clicks and taps worked normally. A synchronous guard allowed only one active request through the tested browser transcription path. It cannot guarantee exactly-once processing or billing by the provider.

## Recording format

The browser's own encoder is used. `MediaRecorder.isTypeSupported` picks the first of: `audio/webm;codecs=opus`, `audio/webm`, `audio/mp4;codecs=mp4a.40.2`, `audio/mp4`, `audio/ogg;codecs=opus`, `audio/ogg`. The recorder's actual `mimeType` is sent as the upload's `Content-Type`. The bitrate is requested at 64 kbit/s (about 0.7 MB for 90 s).

Expected: Chrome and Edge record WebM/Opus; Firefox WebM/Opus or Ogg/Opus; Safari MP4/AAC. Only Edge (Chromium) has been exercised, with a fake device.

## API

### `GET /api/dictation/status`

```json
{ "available": true, "cleanup_available": true, "mock": false,
  "max_audio_bytes": 3000000, "max_seconds": 90, "max_transcript_chars": 5000,
  "languages": ["auto", "en", "hi", "hi-en"] }
```

Booleans and limits only. No key, model name or provider detail. When `available` is false the frontend renders no microphone buttons, so the existing layout is unchanged.

`available` (transcription) and `cleanup_available` are independent (fixed in Phase 2.2.2). Before that, the status computed `cleanup_available = available and cleanup_ready`, and the browser dropped the whole status when `available` was false. So a spent transcription cap, a missing OpenAI key or a missing transcription model also switched cleanup off; Stage A showed this. Now each depends only on its own configuration, key and cap, plus the shared feature flag and local-only gate. An open review dialog also stays on screen whatever the status says, so a transcript under review is never discarded because a provider or allowance became unavailable. Insertion never depends on cleanup.

### `POST /api/dictation/transcribe?language=auto|en|hi|hi-en`

- Body: the raw recording bytes. `Content-Type`: the recording's MIME type (parameters such as `;codecs=opus` are allowed).
- Accepted types: `audio/webm`, `audio/ogg`, `audio/mp4`, `audio/m4a`, `audio/x-m4a`, `audio/mpeg`, `audio/wav`, `audio/x-wav`, `audio/wave`, `audio/flac`.
- Response: `{"transcript": "...", "language": "auto", "detected_languages": ["en"], "mock": false}`.

Why a raw body: no multipart dependency (`python-multipart` is not installed), no base64 inflation, and the bytes can be counted as they arrive.

| Status | When |
|---|---|
| 400 | Empty body, unknown language, invalid `Content-Length` |
| 403 | Live dictation from a request that is not local (see "Local-only gate") without `DICTATION_ALLOW_REMOTE` |
| 413 | Declared or actual body over 3,000,000 bytes (reading stops at the limit) |
| 415 | MIME type not allowed, or the bytes are not the declared container (magic-byte check) |
| 422 | Provider rejected the audio, no speech was recognised, or the transcript is over 5,000 characters (rejected whole, never cut) |
| 429 | Provider rate limit (temporary), or this process's `DICTATION_MAX_TRANSCRIPTIONS` was reached (nothing sent; body adds `"limit_reached": "transcription"`) |
| 500, 502, 504 | Credentials or model configuration; unexpected response; timeout |
| 503 | Dictation disabled, provider unreachable, or the OpenAI key or `OPENAI_TRANSCRIPTION_MODEL` is missing |

In the browser, "Transcribe again" (which would send and bill the same audio again) is offered only after a temporary failure: a server, network or timeout failure, or a provider rate limit. Rejections and over-long transcripts offer "Record again". A spent session cap offers neither (see [Request limits in the interface](#request-limits-in-the-interface-phase-231)).

### `POST /api/dictation/cleanup`

- Request: `{"transcript": "..."}` (1 to 5,000 characters; unknown fields rejected).
- Response:

```json
{ "cleaned_transcript": "...",
  "review_notes": ["..."],
  "possible_corrections": [{ "id": "c1", "original": "...", "proposed": "...", "reason": "...", "category": "number", "also_removes": [],
                            "anchors": { "cleaned": { "start": 0, "end": 5 }, "original": { "start": 3, "end": 8 } } }],
  "risk_flags": [{ "kind": "rejected|left_out|unknown|sentence|numbers|negation|commitment|uncertainty|dates", "message": "..." }],
  "secrets_redacted": null, "mock": false }
```

Every error message ends with "Your original transcript is unchanged." `risk_flags` are computed on the server by comparing the two versions; they are prompts to review, not proof that the meaning is unchanged. The cleaned transcript is never shortened (an over-long answer is an error). Review notes and corrections are bounded (300 characters each, 5 notes, 8 corrections), but anything shortened ends with "…" and anything left out is announced in a note, so a correction is never dropped silently. A reached `DICTATION_MAX_CLEANUPS` returns 429 with `"limit_reached": "cleanup"`, without calling the provider. A provider rate limit is a plain 429, without that field.

## Configuration (`backend/.env`)

| Variable | Default | Meaning |
|---|---|---|
| `DICTATION_ENABLED` | off | Master switch. Off: status says unavailable, endpoints return 503 |
| `DICTATION_MOCK` | off | Synthetic, labelled transcripts and cleanup. No provider is called. Local use only |
| `DICTATION_CLEANUP_ENABLED` | off | Enables the optional AI cleanup |
| `DICTATION_ALLOW_REMOTE` | off | The public switch: lets requests that are not local use **live** dictation. On a deployed server it opens dictation only together with `OPENAI_DICTATION_API_KEY` and `GUARD_PLATFORM_CONTROLS=firewall,spend-limit` (SECURITY.md, sections 2 and 8) |
| `OPENAI_DICTATION_API_KEY` | none | Smart Dictation's own key, for transcription and cleanup. Required on a deployed server, where it must differ from `OPENAI_API_KEY` and `OPENAI_CONVERSATION_API_KEY`; a repeated key closes dictation. Locally the shared key is used when this is unset |
| `OPENAI_TRANSCRIPTION_MODEL` | **none: required** | Use `gpt-transcribe`. Separate from `OPENAI_MODEL`. Deprecated models (`whisper-1`, `gpt-4o-transcribe`, `gpt-4o-mini-transcribe`, `gpt-4o-transcribe-diarize`) are rejected. Unset: live dictation is unavailable |
| `OPENAI_DICTATION_CLEANUP_MODEL` | **none: required** | Recommended `gpt-6-luna` ($0.10 / $0.50 per million tokens; about $0.00013 per cleanup in Phase 3.6). Never inherited from `OPENAI_MODEL` or `OPENAI_CONVERSATION_MODEL`, so changing another feature's model cannot change cleanup. Must be a valid OpenAI id (a `claude-...` value is rejected). Unset: cleanup is unavailable, transcription unaffected. Replaces `DICTATION_CLEANUP_MODEL` (Phase 2, Anthropic), which is now ignored |
| `DICTATION_MAX_TRANSCRIPTIONS` | no cap | Optional. Live transcription requests this server process may send. Counted just before sending (failures count); in memory, reset on restart |
| `DICTATION_MAX_CLEANUPS` | no cap | Optional. The same for cleanup requests |

Flags accept `1/0`, `true/false`, `yes/no`, `on/off`; caps accept a whole number. Anything else is a configuration error (dictation reports unavailable). Credentials: locally `OPENAI_DICTATION_API_KEY` when set, otherwise `OPENAI_API_KEY`, for both transcription and cleanup; on a deployed server only the dictation key. A missing model only makes that operation unavailable; a missing key makes both unavailable; both studios report their own configuration errors. Mock mode needs neither keys nor models.

Provider settings that are fixed in code: transcription timeout 60 s and **0 retries**; cleanup effort `low`, `max_tokens` 6,000 (includes thinking), timeout 60 s and **0 retries** (Conversation Studio's own client keeps its 1 retry). No fallback model for either. The backend logs the model name (not a secret) when the transcription client is created and on each cleanup request, so the operator can see what is billed.

### Local-only gate

Live (paid) requests are answered only when **all** of these hold (`local_request_problem` in `dictation.py`):

- `VERCEL` is not set (on Vercel no request is ever local);
- the TCP peer is a loopback address;
- no forwarding headers (`Forwarded`, `X-Forwarded-For`, `X-Real-IP`, `CF-Connecting-IP` and similar). uvicorn trusts `X-Forwarded-For` from loopback peers by default, so a local proxy or tunnel could otherwise relay remote traffic as local. Start the live backend with `--no-proxy-headers` as well;
- the `Host` header is `localhost`, `127.0.0.1` or `[::1]` (blocks DNS-rebinding pages);
- an `Origin` header, if present, is a local page (blocks other websites from using the user's browser to spend credits). Origin only narrows access; it is never treated as proof of anything.

Client-supplied model names, provider URLs, keys or prompts are ignored or rejected. This gate is a development safeguard, **not authentication or abuse protection**: any program on the same machine can use it. Mock mode is free and is not gated.

## Limits

- Duration: 90 s, enforced in the browser. **The server does not measure duration** (that would need audio decoding, which this phase deliberately avoids). The server-side bound is the byte limit, plus the local-only access gate.
- Upload: 3,000,000 bytes, enforced in the browser (stop at 90%) and on the server (bounded read). Chosen to stay well under Vercel's 4.5 MB request body limit for functions; OpenAI accepts up to 25 MB.
- Transcript: 5,000 characters (server), measured after whitespace normalisation. A longer answer is **rejected whole** with an explicit 422; no part of it is returned, so a shortened transcript can never lose its last sentence, a deadline or a correction. 90 seconds of speech is far below this limit, so reaching it points to a provider problem. Nothing is inserted and the field is unchanged.
- Cleanup output: at most 1.5 x the input + 200 characters (otherwise an error), 5 notes, 8 corrections (anything left out is announced).

### Request limits in the interface (Phase 2.3.1)

In Stage B the cap messages were clear, but after the cleanup cap was spent the interface still offered **Clean up transcript**, and after the transcription cap the microphones still opened. Both actions could only fail. The status endpoint is read once per page load, so it could not reflect a cap spent later.

When the server reports a spent cap, its 429 body now carries `limit_reached` (`"transcription"` or `"cleanup"`). The browser (`limitReached()` in `src/lib/dictation/transcription.js`) uses only that field, so it never infers a cap from wording, and it handles the two operations separately:

| Event | What the user sees | What keeps working |
|---|---|---|
| Transcription cap spent | The error message and **Close**, with neither "Transcribe again" nor "Record again". Every microphone button is then disabled. Its tooltip and accessible name say "Dictation limit reached for this server session" | Typing, the existing field text, and cleanup of a transcript already under review |
| Cleanup cap spent | The cleanup error. **Clean up transcript** is replaced by "Cleanup is unavailable: the cleanup limit for this server session has been reached. You can still edit and use the transcript." | Review, editing, **Use transcript**, **Cancel**, and new dictations (without cleanup) |
| Provider rate limit (429 without `limit_reached`) | "…busy right now…" and **Transcribe again**, or the cleanup button stays available | Everything; it is temporary |
| Network failure or timeout | As before: retry offered | Everything |

The disabled state lasts until the page is reloaded. That matches the cap, which lasts until the backend restarts. The backend reports a spent cap the same way whether it is found by the early check or just before sending.

## Text insertion and limits

- The field and its cursor or selection are captured when dictation starts. The cursor is used only if the user had been in the field; otherwise the text is appended.
- Insertion adds a space next to existing words where needed and never removes text. A selection is replaced only if the user ticks "Replace the text you selected".
- If the field changed while dictating, the transcript is appended at the end and the review says so.
- Before inserting, the review checks that the field still exists, its studio is active, it is not disabled, and the result fits.
- **Nothing is ever truncated.** Over the limit, the full transcript stays in review, the exact overage is shown, and **Use transcript** is disabled until the user shortens it. Cancelling leaves the field unchanged.
- Counting uses `String.length`, the same unit as the fields' `maxLength` and counters. The value is set through React state only after this check, so `maxLength` is never bypassed.

## Spoken self-corrections

Phrases such as "actually", "no sorry", "I mean", "scratch that", "matlab", and in Devanagari "मतलब", "नहीं नहीं", "असल में", are pointed out in review with the surrounding words (up to four excerpts; any more are counted, never hidden silently). In Conversation Studio's intention and refinement fields, the user's own words count as authority for commitments, so a possible correction must be confirmed with a checkbox before the text can be used. This is a heuristic: it can flag a harmless "actually" and miss a correction phrased another way.

### Conflicting commitments (added after the Stage A live test)

In Stage A, the speaker said "We will finish by Friday. No, wait, we cannot commit to Friday." The recogniser returned "We will finish this by Friday. **I know it.** We cannot commit to the Friday." The correction phrase was gone, so no warning appeared and the text silently contained both a Friday commitment and its refusal.

`src/lib/dictation/contradictions.js` now also checks meaning, without any AI call. It reports a deadline (a weekday, today, tomorrow, end of day/week/month, a date such as "March 4" or "the 20th", or a clock time), or an object of guarantee/promise/confirm/commit, when:

- one clause commits to it (will, can, finish, deliver, guarantee, confirm and similar), and
- another clause rules it out (not, cannot, won't, do not, nahi, नहीं and similar).

To avoid false alarms, clauses with requests, extensions, conditions ("if"), hedges (maybe, might, try) or questions never count as commitments, and different deadlines are never compared. "We cannot deliver by Friday, but we can deliver by Monday" and "request an extension until Monday; do not guarantee Monday" are not conflicts. Clauses are split at sentences, at "but/however/although", and at self-correction phrases.

The review lists each conflict with both excerpts ("Friday: 'We will finish this by Friday.' but 'We cannot commit to the Friday.'").

In Conversation Studio's intention and refinement fields the two kinds of warning are handled differently (Phase 2.2.2):

| | What it is | What the user must do before **Use transcript** works |
|---|---|---|
| A. Possible spoken correction | A phrase such as "actually" or "no, wait" | Acknowledge it: "I have checked the possible corrections" |
| B. Conflicting commitment | One clause commits to what another rules out | Resolve it **in the text**: delete the statement that was not meant, or say how the statements relate (for example "The client expects Friday, but we cannot commit to Friday"). No checkbox or button can resolve it |

(Update, Phase 4A.1: the check now follows the latest clear statement, so this transcript, whose refusal comes last, is flagged. The same contradiction in the other order still authorises the promise, so the rule below stands.) Why B can only be resolved in the text (Phase 2.3): Conversation Studio's commitment check accepts any promise the user's own words support. With the Stage A transcript as the intention, a reply promising Friday produced **no** warning; with the conflict edited away, the same reply was flagged. A backend test pins this. The Phase 2.2.2 checkbox "Both statements are intended as written" left the contradictory text in place, so it effectively authorised the promise. It was removed.

To make editing easy, each conflict has "Select 'commits' statement" and "Select 'rules out' statement" buttons. They select that statement in the transcript box so it can be deleted or reworded; they never change the text. Reported speech ("the client expects", "they said", "the sender wants") is not treated as the user's commitment, so attributing a statement resolves the conflict and also avoids false alarms.

Both kinds are re-evaluated on every edit, including switching between the original and cleaned versions. The acknowledgement for A covers exactly the corrections shown. A line under the warnings explains why **Use transcript** is disabled. Nothing is chosen, edited or removed automatically, and the recognised transcript stays available under "Transcript as recognised". In Writing Studio both kinds are shown as warnings only, because Writing Studio does not treat the text as the user's commitments.

Contradiction detection is a heuristic: no warning does not mean there is no conflict.

This is a heuristic. It can miss conflicts phrased in other ways (double negatives, different wording for the same deadline, most Hindi phrasing), and it cannot tell which part the speaker meant.

Since Phase 4C the cleanup never applies a self-correction. The prompt asks the model to suggest the clear ones and to describe the ambiguous ones in a note; the server puts back anything it changed itself. (Until then, the prompt let the model apply clear ones.)

## Privacy

Shown before the first recording on each page load (wording revised in Phase 2.1 to avoid absolute claims):

- The microphone turns on only when the user starts recording and is released when they stop or cancel.
- **Transcribe** sends the recording to OpenAI's speech-to-text service. This is cloud transcription, not on this device.
- Optional cleanup sends the transcript text, not the audio, to OpenAI (Anthropic until Phase 3).
- The user reviews, and can edit, the text before anything is inserted.
- WriteWise does not intentionally save recordings or transcripts; they are held in the tab's memory while in use. OpenAI handles what it receives under its own data-use and retention policies and the settings of the account WriteWise uses.
- Text redaction cannot protect audio. Avoid recording passwords, keys or other sensitive information.

In demo mode the notice adds: "recordings go only to this demo server, which discards them. No speech or AI service is called."

In code: no audio or transcript is written to `localStorage`, disk or logs; backend logs carry only types, status codes, request ids, model names and byte or character counts. No analytics or telemetry. The recording blob is dropped once a transcript exists, and all session data is cleared on insert or cancel. This describes what WriteWise's code does; it is not a guarantee about the browser, the operating system or the providers.

## Languages

The selector offers Detect automatically (no hint), English (`en`), Hindi (`hi`) and Hindi and English mixed (`hi` + `en`, experimental). These are ISO 639-1 codes in `gpt-transcribe`'s `languages` list; browser locales are never passed through. Speech is never translated. Hindi, Hinglish and Indian English accuracy has **not** been evaluated; see `docs/dictation-evaluation/`. Only words are transcribed; acoustic tone or emotion is not recognised.

## Mock mode and the preview

- Backend: `DICTATION_ENABLED=1 DICTATION_MOCK=1` (add `DICTATION_CLEANUP_ENABLED=1` for cleanup). Transcripts start with `[Demo transcript]`, cleanup notes say "Demo data", responses carry `mock: true`, and the dialog shows a **Demo data** badge.
- Frontend preview without a backend: `npm run build`, then `npm run preview:mock` (http://127.0.0.1:4180). Add `?mock-dictation=<scenario>` to the page URL: `correction` (default), `filler`, `term`, `conflict`, `multiple`, `hinglish-correction`, `ambiguous`, `hindi`, `hinglish`, `long`, `refinement`, `empty`, `failure`, `timeout`, `slow`, `risky`, `cleanup-fail`, and `stageA2-replay` (alias `stageA2`): the recorded Stage A transcript with the lost "No, wait" and the recorded Claude cleanup, each marked with a "[Replay of a recorded live result...]" line. The preview uses your real microphone if you allow it, but the audio is only counted and discarded; transcripts are labelled `[Preview mock]`.

## Tests

| Suite | File | Count |
|---|---|---|
| Backend | `backend/tests/test_dictation.py` | 136 |
| Unit | `frontend/src/lib/dictation/*.test.js` (including `contradictions.test.js`) | 86 |
| Component | `frontend/src/components/dictation/Dictation.test.js` | 58 |
| Browser | `frontend/e2e/dictation.spec.js` | 34 |

The conflict and replay tests use the exact Stage A live results (`frontend/e2e/stage-a-live.json`) as mocked responses. The 7 Stage B transcripts are replayed through the detectors in `contradictions.test.js`. Request-limit handling (spent transcription cap, spent cleanup cap, provider rate limit, temporary cleanup failure) is covered at the backend, unit, component and browser levels, with mocks only.

The gate tests send requests through the real ASGI app with a chosen TCP peer, `Host` and `Origin` (`httpx2.ASGITransport`), not through a stand-in object.

Browser tests launch Edge with `--use-fake-ui-for-media-stream --use-fake-device-for-media-stream`, so real `getUserMedia` and `MediaRecorder` produce real compressed audio from a synthetic tone. Permission denial is simulated in the page, because the fake device always grants. Set `DICTATION_SCREENSHOT_DIR` to a folder outside the repository to save review screenshots.

### N2 local validation, 28 December 2026

The earlier table gives per-file counts. These whole-application results cover N2, N2-1 and N2-2.

| Suite | Passed |
|---|---:|
| Jest | 326 |
| Mocked Edge | 191 |
| Integrated workflows with scripted providers | 9 |
| **Application total** | **526** |
| Lint regression, counted separately | 4 |

The application suites had zero unexpected failures, skips or retries. Before the fix, six new tests failed as expected and reproduced unintended microphone starts.

The counts below are cumulative within each controlled synthetic scenario. They count intercepted uploads and requests to a synthetic microphone. No real microphone or live provider was used.

| Scenario | Before | After |
|---|---:|---:|
| Unintended transcription after Stop | 1 upload | 0 uploads |
| Unintended transcription retry | 2 uploads | 1 upload |
| Concurrent duplicate transcription | 2 uploads | 1 upload |
| Path A. Recording rejected | 2 microphone requests | 1 microphone request |
| Path B. Opening Dictation | 1 microphone request | 0 microphone requests |
| Path C. Closing Dictation | 2 microphone requests | 1 microphone request |

Mutation testing succeeded. Temporarily removing the Space protection caused two browser tests and one component test to fail. The source was restored byte for byte before final validation.

An independent reviewer approved the implementation and verified 25 recorded hashes for 6 source files, 4 build files and 15 evidence files. This confirmed file consistency. The reviewer did not rerun the tests. Evidence identifier `phase20-n2/20261228-002846`.

Testing was local, with mocked or scripted providers and a synthetic microphone in Microsoft Edge (Chromium). N2 has not been checked with a real microphone, a physical mobile device, Firefox, Safari or a screen reader.

On 28 December 2026, owner acceptance of the six tooling advisories was pending for N2. Phase 19 acceptance did not cover N2. On 29 December, the owner accepted the residual risk for the [N2 release](https://github.com/tymepas/WriteWise_Project/pull/11) through 15 January 2027.

## Known limitations

- Live testing so far: 9 usable recordings from one speaker, one microphone and one browser (7 English, 1 Hindi, 1 Hinglish), plus 4 cleanups (Stages A and B). Language hints, other browsers and other speakers are untested live.
- A false alarm in Conversation Studio has to be reworded (for example by attributing the statement) before it can be inserted. That is deliberate: no checkbox can stand in for the text Conversation Studio will act on. Stage A showed real recognition errors ("incidence" as "incident", "No, wait" as "I know it"): the review step is what catches them.
- Spoken-correction and conflict detection are heuristics; a lost correction phrased in an unusual way can still pass without a warning.
- Duration **is** verified on the server since 22 Dec 2026: the length is counted from the audio itself and from its timestamps, and a recording over 90 seconds (5 seconds grace) or one that cannot be counted completely is refused before any provider request (`audio_validation.py`).
- No authentication and no per-user limit. In production the protection is the platform firewall rule (per address and region), the provider's hard spend limit, the dictation key of its own and the counted audio; these bound the cost and do not identify users. The local-only gate and the per-process request caps remain development safeguards.
- The request caps are in memory: restarting the backend resets them, and several worker processes would each have their own.
- Between about 385 and 425 px wide, the "Additional context (optional)" label wraps to a second line once the microphone is beside it, moving that field down by one line. Nothing overlaps or is clipped.
- Spoken-correction detection and risk checks are English-centred heuristics with a few Hindi and Hinglish words.
- Cancelling a request does not cancel provider processing or billing.
- Not streaming: no partial text while speaking.

## Phase 2.1 review (16 Dec 2026)

A targeted review of the Phase 2 code against its report found and fixed:

| Finding | Fix |
|---|---|
| A transcript over 5,000 characters returned "unexpected response, please try again", inviting a second billed request | Explicit 422, rejected whole, and the browser offers "Record again" rather than re-sending |
| The local-only gate checked only the TCP peer. A local proxy or tunnel, a DNS-rebinding page, or another website (with `CORS_ORIGINS` unset, which allows any origin) could reach paid dictation through it | Forwarding headers, non-local `Host` and non-local `Origin` are refused; `--no-proxy-headers` in the live command |
| Cleanup silently inherited `ANTHROPIC_MODEL`; transcription silently defaulted to `gpt-transcribe` | Both models must be set explicitly |
| No code-level request bound for a validation session | `DICTATION_MAX_TRANSCRIPTIONS` and `DICTATION_MAX_CLEANUPS` |
| Review notes and corrections were cut at 300 characters and 8 items without any marker | Visible "…" and an explicit note about items not listed |
| A missing Anthropic key during cleanup reported "Conversation Studio is not configured" | Cleanup-specific message |
| Cleanup readiness required a valid `ANTHROPIC_EFFORT`, which cleanup does not use | Removed |
| Two Start calls in the same tick could request the microphone twice | Ignored while a request or recording is in progress (test verified by temporarily removing the guard) |
| Privacy wording implied nothing is stored | Revised (see Privacy) |
| Test configuration removed some variables, which `load_dotenv` could then fill from a developer's `.env` | Every dictation variable is pinned in `conftest.py` |
| The pre-existing flaky header-order test was attributed to font loading without proof | Reproduced (14 of 40 runs failed under 8 workers): the web-font swap re-centres the studio switch between two separate measurements. Waiting for `document.fonts.ready` fixed it (40 of 40) without changing the assertions |

## Stage A live validation and fix (Phase 2.2 and 2.2.1, 16 Dec 2026)

- Two real transcriptions with the user's microphone, both successful in about 2.1 s, 16 s and 23 s of audio, about $0.003 in total. No cleanup or generation request reached a provider. Details: [dictation-evaluation/stage-a-results-2026-12-16.json](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/dictation-evaluation/stage-a-results-2026-12-16.json).
- Numbers, the corrected figure, negations and the Monday restriction were preserved. Recognition errors: "incidence rate" → "incident rate", "fieldwork" → "field", and "No, wait" → "I know it".
- Defect: the lost correction left a Friday commitment and its refusal side by side with no warning. Fixed by the conflict check above, with regression tests built from the real transcript.
- Cleanup (Phase 2.2.2, one request, 10.3 s, 1,547 input and 902 output tokens, about $0.048). `claude-fable-5-2` kept every fact, negation and the Monday restriction. It added no promise, kept both Friday statements as spoken, and flagged the conflict, the probable lost "no wait" and the garbled phrase for the user rather than resolving them. The readability gain was small. Verdict: **conditional pass**; the text still needs the user's resolution, which the conflict check now enforces on the cleaned version too.
- Stage A total: 3 provider requests, about $0.051 against a $0.30 planning estimate. Zero generation requests reached a provider.
- Also fixed in Phase 2.2.2: independent transcription and cleanup availability, and conflicts requiring resolution rather than a general acknowledgement (both described above).

## Stage B live validation (Phase 2.3 and 2.3.1, 16 Dec 2026)

- 8 transcriptions and 3 cleanups, about $0.134 (about $0.185 with Stage A). The allowances were spent and two further requests were refused by the caps. No generation reached a provider. Details: [dictation-evaluation/stage-b-results-2026-12-16.json](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/dictation-evaluation/stage-b-results-2026-12-16.json). The scenario table is in Part 7 of the plan.
- Recognition: English (5), Hindi (1) and Hinglish (1) kept every number, date, negation and restriction that was spoken, including 1,50,000 and 1,75,000 rupees in Indian digit grouping. Every request used automatic detection. Recurring error: "incidence rate" was transcribed as "incident rate". Hinglish was returned entirely in Devanagari, with English words transliterated.
- Cleanup (`claude-fable-5-2`, 4.4 to 9.5 s, about $0.025 to $0.051 per call) changed no text in any of the 3 calls. It flagged the right things for review: a retraction, the terminology issue and the scope of a tax condition. It applied no correction that would change a commitment or an amount. Categories: 2 ambiguous requiring review, 1 safe but limited, 0 failures.
- Safeguards behaved as designed: the Thursday conflict, correction warnings, a full single-line insertion (proven by the character count), and no Apply after refinement dictation.
- Not established: B7 (Hinglish with a hint) and any effect of a language hint; insertion in B1, B3, B6 and B8 (the server does not log insertions).
- One accidental, near-empty recording was sent and billed. The 1-second recording returned "No speech was recognised". It counted against the cap as designed.

### Issue classification (Phase 2.3.1)

| Issue | Class | Reasoning |
|---|---|---|
| Interface kept offering spent operations | **Fixed** (was the only blocker) | See [Request limits in the interface](#request-limits-in-the-interface-phase-231) |
| Conservative cleanup (no edits in 3 of 3) | Future enhancement | Safe, and the notes were useful, but the readability gain was nil at about $0.04 per call. Revisit with the OpenAI migration evaluation; prompt and model unchanged in this phase |
| "incidence" heard as "incident" | Minor defect (provider recognition), mitigated | Seen in both stages. The review step and a cleanup note caught it. A possible fix is a keyword A/B evaluation (future work), not a hard-coded replacement |
| Additional context is one line, so the end of the inserted text is out of view | Minor defect (presentation) | The whole text is in the field (B4 count: 178 = 12 + 1 + 165) and the review showed it in full. The field simply scrolls |
| Limited multilingual evidence | Unverified | One Hindi and one Hinglish recording, both with automatic detection. No hint tested; B7 not run |
| Contradiction detection is a heuristic | Future enhancement (documented limitation) | It worked on every Stage B transcript (replayed in tests). Conversation Studio's own commitment check is the second safeguard |
| Long review dialog on small screens | Minor defect | Automated layout checks from 320 px pass, with no overflow or clipping, but the dialog needs scrolling with warnings and comparison open. Not checked on a physical phone |

## Future work

- Evaluate `keywords` (and possibly `prompt`) for domain vocabulary. `gpt-transcribe` supports both (official API reference). The guide warns that keyword hints can make unspoken terms appear, so they need an A/B evaluation on the same recordings before use, with a small server-side list (never client-supplied).

- Streaming transcription (`gpt-transcribe` file streaming, or Realtime transcription with `gpt-live-transcribe`) for text while speaking.
- Server-side duration check: done (22 Dec 2026, `audio_validation.py`).
- Dictation for the received-message field.
- Further live evaluation: language hints (Hindi, Hinglish), more speakers and browsers. Re-run the cleanup scenarios on the OpenAI model chosen for the migration.
- **Phase 4E:** dictation was checked together with both studios (`npm run test:integrated`, fake microphone and providers) and in three more live text-only cleanups; behaviour unchanged. See [PHASE_4_FINAL_RELIABILITY.md](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/PHASE_4_FINAL_RELIABILITY.md).
- **After the Phase 4C live evaluation** (24 requests, 17 pass, 7 conditional, 0 fail; [results](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/PHASE_4C_DICTATION_CORRECTIONS.md)): review notes that are not dependable (3 of 5, target 4), filler phrases and misheard terms not always suggested. Suggestions that drop an unrelated word and the label of date corrections were corrected afterwards (Phase 4C.2, mock-tested only).
- **Cleanup review notes (after Phase 3.6; improved, not solved, in Phase 4C):** `gpt-6-luna` kept meaning and improved readability but returned no review notes and missed misrecognitions ("incident" for "incidence", "I know it" for "No, wait"). Improving this (prompt or model) needs its own capped evaluation. Results: [openai-migration-evaluation/phase-3-6-results-2026-12-16.json](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/openai-migration-evaluation/phase-3-6-results-2026-12-16.json).

## Production prerequisites

**Status, 23 Dec 2026: released without sign-in, by the owner's decision.** What was put in place instead of authentication and per-user limits: the platform firewall rule, the provider's hard spend limit, a key of its own for dictation, and the server-side count of every recording. What was verified and what was not is in [SECURITY.md](../SECURITY.md), sections 8 and 10. Still open: real-microphone tests in Chrome, Firefox and Safari, more evidence for Hindi and Hinglish, and monitoring of request volume. The earlier plan for a live validation is in the Companion repository ([LIVE_VALIDATION_PLAN.md](https://github.com/tymepas/WriteWise_Companion/blob/companion-final/docs/dictation-evaluation/LIVE_VALIDATION_PLAN.md)).

## Integrating into the original WriteWise application

**Done on 22 December 2026** (pull request 2 of this repository). The paragraph below is the instruction that was followed.

Copy, do not merge. Backend: `dictation.py`, `transcription_provider.py`, `transcript_cleanup.py`, the router registration and shutdown line in `server.py`, the `transcript` label, and `openai_structured.py` (only needed for cleanup; shared with Conversation Studio). Frontend: `src/lib/dictation/`, `src/components/dictation/`, the `DictationProvider` wrapper in `App.jsx`, and one `DictationControl` per field. No new npm or Python dependencies. Keep `DICTATION_ENABLED` off in production until the prerequisites above are met.
