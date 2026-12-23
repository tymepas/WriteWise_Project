# WriteWise AI

**WriteWise AI** is a context-aware writing and communication companion for everyday professional and personal communication. It brings together:

- **Writing Studio** (opens first): writing improvement, refinement and generation.
- **Conversation Studio**: understanding of incoming messages, contextual replies, a Context Ledger and commitment safeguards. See [Conversation Studio](#conversation-studio).
- **Smart Dictation**: speech transcription, an editable original transcript, reviewed corrections and insertion you control. It is off by default in an unconfigured environment and enabled in the current production release. See [Smart Dictation](#smart-dictation).

The app uses React 18 (Create React App with CRACO), Python FastAPI and OpenAI. It is deployed on Vercel and runs without sign-in or an application database.

Communication integrity is a design objective, not a guarantee of perfect AI output. Always read a result before you use it.

Running locally:

```
Browser → React frontend (localhost:3000) → FastAPI backend (localhost:8001) → OpenAI API
```

**Live:** https://write-wise-project.vercel.app runs all three (Writing Studio, Conversation Studio and Smart Dictation) since December 2026, without sign-in and without a database. For the state of the project see the [development handover](docs/DEVELOPMENT_HANDOVER.md), the [roadmap](docs/ROADMAP.md) and [SECURITY.md](SECURITY.md).

---

## Features

### 10 Writing Modes

| Mode | What it does |
|------|-------------|
| **Auto** | AI detects your intent and acts on it automatically |
| **Grammar** | Fixes grammar and spelling without changing your voice |
| **Email** | Drafts professional emails and personalized job application emails |
| **Tone** | Changes how the text sounds: Professional, Casual, Friendly, Diplomatic, Formal, Confident, Persuasive, or Empathetic |
| **Rewrite** | Improves how the text is structured and expressed, with an optional goal: Clear & Concise, More Direct, More Polished, More Persuasive, Simplify, or Keep My Style |
| **Paraphrase** | Rewrites with the same meaning in 5 styles: Standard, Fluency, Formal, Simple, Creative |
| **Summarize** | Extracts key points as a short summary or bullet points |
| **Expand / Shorten** | Adds depth or trims text down to what matters |
| **Humanize** | Removes AI-like phrasing and makes text sound naturally written |
| **Prompt** | Turns a rough, natural-language message into a clear, LLM-ready request you can paste into ChatGPT, Claude or Gemini, keeping your meaning. See [Prompt Mode](#prompt-mode) |

### Smart Features

- **Personalization Panel** — Enter your experience, target role, and skills. The AI uses this to personalize outputs, especially emails and rewrites. Saved in your browser (`localStorage`) only, and opened automatically in Email mode while empty
- **Output Variations** — Generate 3 versions at once: Professional, Confident, and Friendly
- **Why You're a Good Fit** — For job postings, 2-3 bullets that connect background you supplied to the role's requirements. Only shown when you have given your background
- **AI Self-Check** — The AI's own scores for Clarity and Professionalism (1-10), plus Personalization when a profile was given, and one improvement suggestion. Scores the model does not return validly are left out, never filled in
- **Grounded job emails** — The AI only states experience, skills and qualifications you supplied; a job posting's requirements are never presented as your background, and names or placeholders like `[Your Name]` are not invented
- **Facts kept on tone changes** — Numbers, dates, deadlines, request counts and concrete requests are kept when the tone changes
- **Quick Templates** — One-click starters for Job Application, Follow-up Email, Cold Outreach, and Referral Request
- **Regenerate** — Re-run the same request for a fresh output
- **Copy to Clipboard** — One-click copy with fallback support

### UX Details

- Dynamic placeholders and context hints per mode
- Dynamic loading messages ("Paraphrasing...", "Summarizing...", "Humanizing..."...)
- Button label changes contextually ("Expand" or "Shorten")
- "Try with Example" CTA auto-fills a real job posting and switches to Email mode
- No em dashes or double hyphens in any AI output — enforced at the system prompt level
- Light, dark and system themes, chosen in the header and remembered in your browser (`localStorage`). Light is the default

### Checks on Writing Studio results

Writing Studio is instructed to work only from what you supplied and to keep your facts, figures, dates, negations, conditions and commitments. After each result, the server also compares the result with your text using word rules and lists what it noticed under the result, for example a changed figure or date, a dropped "not", a promise that was not in your text, or a bracketed placeholder.

- A finding is a pointer for you to check. The text is never changed because of a finding.
- No findings does **not** mean the meaning was verified. The rules see words, not meaning, and a reworded fact can pass unnoticed. **Always read the result before you use it.**
- If your text needed no change, it comes back as you wrote it and the result says so.

### Conversation Studio

1. Paste the **message you received** and write **what you want to say** (rough notes are fine). "Load example" fills in a fictional scenario.
2. **Generate response.** You get the sender's concerns and requests, a suggested reply with a Copy button, warnings under "Check before sending", and a **context ledger** with the facts you gave, your constraints and what the sender stated.
3. **Refine by talking**: "Make it shorter", "Do not mention the incidence rate", "Add that we will share another update tomorrow". Your facts and constraints stay unless you change them. The last change can be undone.
4. **Copy** the reply and send it yourself. Nothing is sent for you.

How it protects you:

- **Stateless.** The browser holds the session in memory and sends it with every turn. Nothing is stored, and a reload clears it.
- **Your ledger is merged on the server.** A fact or constraint can only change when your instruction supports it, and each change is shown. A sender's figure is never relabelled as something you said. A fact neither of you stated is listed as unconfirmed and is not sent back to the AI until you confirm it.
- **Commitment protection.** Only your own words authorise a commitment. The server scans every reply for promise-like sentences (guarantees, deadlines, refunds, approvals, new numbers, placeholders) and flags those your words do not support. A plan to send something is not treated as proof that it arrived.
- **Privacy.** Conversations are not stored and not logged; logs hold error types and character counts only. Text that looks like an API key, password or token is replaced before it is sent to OpenAI. The received message is passed to the model as data, and the model is told not to follow instructions inside it.

These checks are heuristics. They reduce the risk and do not remove it. **Always read the reply before you send it.**

Conversation Studio needs `OPENAI_CONVERSATION_MODEL` on the server. Without it the endpoint answers 503 and Writing Studio is unaffected.

### Smart Dictation

Speak instead of typing in Writing Studio's main editor and additional context, and in Conversation Studio's intention and refinement fields. Click the microphone, record (up to 90 seconds), stop, and choose **Transcribe**. You always review and can edit the transcript before it goes into the field. It is inserted at your cursor, never truncated and never submitted for you. Optional **Clean up transcript** proposes a tidier version; a correction that could change the meaning is a suggestion you accept or reject one by one, and a correction with a high impact asks for a second confirmation.

**Smart Dictation is off by default in an unconfigured environment and enabled in the current production release** (since 23 December 2026). When it is off, no microphone control is shown and no dictation request is made. The server counts the length of every recording from the audio itself and refuses more than 90 seconds, and anything it cannot count (it accepts WebM or Ogg with Opus, MP4 with AAC, and uncompressed WAV). On a deployed server it needs a key of its own, the platform declaration and `DICTATION_ALLOW_REMOTE=1`. The automated tests use fake providers and a fake microphone; for the release it was also tested with a real microphone, in Microsoft Edge only. Chrome, Firefox and Safari have not been verified with a real microphone, and transcription inaccuracies were observed, so review every transcript. [SECURITY.md](SECURITY.md) section 8 records what was verified and what was not. To try it locally without any AI service, see [Local test mode](#local-test-mode-no-key-no-cost).

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18, Create React App 5 + CRACO, Tailwind CSS, Shadcn UI, Lucide React |
| Backend | FastAPI, Python |
| AI | OpenAI only, via the official `openai` Python SDK. Writing Studio uses `OPENAI_MODEL` (default `gpt-5.6-terra`); Conversation Studio uses `OPENAI_CONVERSATION_MODEL`; dictation uses `OPENAI_TRANSCRIPTION_MODEL` and `OPENAI_DICTATION_CLEANUP_MODEL`. There is no fallback between them and no other provider |
| Storage | None. Requests are stateless and nothing is persisted |
| Fonts | IBM Plex Sans, JetBrains Mono |

---

## Project Structure

```
writewise/
├── api/
│   ├── index.py           # Vercel entrypoint; re-exports the FastAPI app from backend/server.py
│   └── requirements.txt   # Runtime Python dependencies (used by Vercel and by backend/requirements.txt)
├── backend/
│   ├── server.py          # FastAPI app, all writing modes, prompt construction, OpenAI call, endpoint wiring
│   ├── prompt_mode.py     # Prompt mode: its own instructions, URL protection, output cleanup
│   ├── secret_redaction.py # Removes obvious API keys, tokens and passwords
│   ├── writing_integrity.py # Word rules that compare a Writing Studio result with the user's text
│   ├── openai_structured.py # Shared client for structured calls (Conversation Studio, transcript cleanup)
│   ├── conversation_studio.py       # POST /api/conversation/turn: request, prompt, ledger merge, checks
│   ├── conversation_instructions.py # What the user's instructions say
│   ├── conversation_authority.py    # Whose words may authorise a commitment
│   ├── conversation_commitments.py  # Promise-like sentences in a reply
│   ├── conversation_facts.py        # Where each fact in the ledger comes from
│   ├── conversation_mock.py         # Canned responses for local demo mode
│   ├── dictation.py                 # /api/dictation/*: availability, access gate, limits
│   ├── transcription_provider.py    # Speech to text (OpenAI)
│   ├── transcript_cleanup.py        # Optional transcript cleanup (OpenAI)
│   ├── transcript_safety.py         # Checks that a cleanup did not change the meaning
│   ├── requirements.txt   # Runtime deps (via api/requirements.txt) + uvicorn and test tools
│   ├── tests/             # Offline tests with fake providers; tests/integration/ holds opt-in live OpenAI tests;
│   │                      # tests/evidence/ holds recorded test data; tests/integrated_server.py is the local test server
│   ├── .env.example       # Template for backend/.env
│   └── .env               # OPENAI_API_KEY, model settings, CORS_ORIGINS (not committed)
│
├── frontend/
│   ├── src/
│   │   ├── App.js                        # Shell: studio switch, Writing Studio state and mode logic
│   │   ├── App.css                       # Styles; every colour comes from theme.css
│   │   ├── theme.css                     # Colour tokens for the light and dark themes
│   │   ├── lib/theme.js                  # Theme preference (light, dark, system)
│   │   ├── lib/conversation/             # Conversation Studio helpers
│   │   ├── lib/dictation/                # Recording, transcription, cleanup review, insertion
│   │   └── components/
│   │       ├── QuickTemplates.jsx        # 4 quick-start template chips
│   │       ├── PersonalizationPanel.jsx  # Collapsible experience/role/skills inputs
│   │       ├── TabOptions.jsx            # Mode-specific sub-options (pills)
│   │       ├── OutputSection.jsx         # Output cards, scores, why-good-fit, integrity findings
│   │       ├── ConversationStudio.jsx    # Conversation Studio workspace
│   │       ├── ThemeSwitch.jsx           # Light, dark, system
│   │       └── dictation/                # Microphone control, dialog, transcript review
│   ├── e2e/               # Browser tests (Playwright) on the production build, every /api call mocked
│   ├── e2e-integrated/    # Browser workflows against the real backend with fake providers
│   ├── plugins/health-check/             # Optional dev-server health endpoints (ENABLE_HEALTH_CHECK=true)
│   ├── public/
│   │   └── images/bg-texture.png         # Background texture
│   ├── package.json
│   ├── package-lock.json
│   ├── .env.example       # Template for frontend/.env
│   └── .env               # REACT_APP_BACKEND_URL (not committed)
│
├── docs/                  # Development handover, roadmap, Smart Dictation, integrity rules, frontend testing
├── SECURITY.md            # Protection, configuration of a deployment, limits, release record
├── vercel.json            # Build, /api rewrite, page security headers, files kept out of the function
└── README.md
```

---

## Getting Started

### Prerequisites

- Node.js 20.x (tested with 20.19.4) and npm 10.x (tested with 10.8.2)
- Python 3.10+ (tested with 3.12)
- An OpenAI API key

No database is required.

### 1. Clone the repository

```bash
git clone https://github.com/tymepas/WriteWise_Project.git
cd WriteWise_Project
```

### 2. Backend setup

```bash
cd backend
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

Copy `backend/.env.example` to `backend/.env` and fill in your key:

```env
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-5.6-terra
OPENAI_CONVERSATION_MODEL=gpt-6.1-terra
CORS_ORIGINS=http://localhost:3000
```

`OPENAI_CONVERSATION_MODEL` is needed for Conversation Studio only; leave it out and that endpoint answers 503. Smart Dictation stays off unless you switch it on (see [Environment Variables](#environment-variables)).

Start the backend (from the `backend` directory):

```bash
uvicorn server:app --host 127.0.0.1 --port 8001 --reload
```

Check it is running: `http://localhost:8001/api/` should return `{"message": "WriteWise API"}`.

### 3. Frontend setup

In a second terminal:

```bash
cd frontend
npm install
```

Copy `frontend/.env.example` to `frontend/.env`:

```env
REACT_APP_BACKEND_URL=http://localhost:8001
```

Start the development server:

```bash
npm start
```

The app will be available at `http://localhost:3000`.

To create a production build in `frontend/build/`:

```bash
npm run build
```

`REACT_APP_BACKEND_URL` is baked into the bundle at build time. When it is not set, the frontend calls the API on its own origin (`/api/...`), which is how the Vercel deployment works.

### 4. Tests

With the backend virtual environment active, from the repository root:

```bash
pytest backend/tests
```

This runs the offline tests of every feature. They use fake provider clients and a closed local address (`backend/tests/conftest.py`), so they make no network calls and cost nothing. One test file starts `node` to compare the browser's cleanup rules with the server's, so Node.js must be on the path. The live tests in `backend/tests/integration/` call a running backend and the real OpenAI API, so they are skipped unless you enable them:

```bash
WRITEWISE_LIVE_TESTS=1 REACT_APP_BACKEND_URL=http://127.0.0.1:8001 pytest backend/tests/integration
```

To run only the Prompt mode tests, use `pytest backend/tests/test_prompt_mode.py` (mocked) or add `-s` to the live command with `backend/tests/integration/test_prompt_mode_live.py` to print each fictional golden input and its output for review.

Frontend tests, from `frontend/`:

```bash
npm run test:unit        # unit and component tests (Jest, React Testing Library); `npm test` watches
npm run test:e2e         # builds, then runs the browser tests (Playwright) with every /api call mocked
npm run test:integrated  # the build against the real backend with fake providers and a fake microphone
```

None of them needs an API key, and none can reach an AI provider. The browser tests use the installed Microsoft Edge by default (`PLAYWRIGHT_CHANNEL=chrome` uses Chrome). `test:integrated` needs the Python environment: it looks for `.venv` in the repository root, otherwise set `PYTHON` to your interpreter, for example `backend/.venv/Scripts/python.exe`.

### Local test mode (no key, no cost)

Two ways to use the whole interface without an API key. Both are for the local machine only and must never be set up in a deployment.

**Interface only, no backend.** Every `/api` call is answered with labelled synthetic responses, Smart Dictation included:

```bash
cd frontend
npm run build
npm run preview:mock      # http://127.0.0.1:4180
```

**Real backend with demo data.** Conversation Studio returns canned responses for the built-in example (marked with a visible **Demo data** badge), and dictation returns labelled synthetic transcripts. No AI service is called. Writing Studio has no demo mode and needs a real key to generate. From the `backend` directory:

```bash
# macOS/Linux
CONVERSATION_STUDIO_MOCK=1 DICTATION_ENABLED=1 DICTATION_MOCK=1 DICTATION_CLEANUP_ENABLED=1 uvicorn server:app --host 127.0.0.1 --port 8001
```

```powershell
# Windows PowerShell
$env:CONVERSATION_STUDIO_MOCK="1"; $env:DICTATION_ENABLED="1"; $env:DICTATION_MOCK="1"; $env:DICTATION_CLEANUP_ENABLED="1"; uvicorn server:app --host 127.0.0.1 --port 8001
```

Then start the frontend as in step 3.

---

## Deploying to Vercel

WriteWise deploys as a single Vercel project: the React build is served as static files and the FastAPI app runs as a Python function on the same domain.

```
/          → frontend/build (static React app)
/api/*     → api/index.py → FastAPI app from backend/server.py
```

1. Import the GitHub repository into Vercel and keep the **Root Directory** as the repository root. `vercel.json` sets the install command, build command, output directory and the `/api/*` rewrite, so no build settings need to be changed in the dashboard.
2. Add these **Environment Variables** in the Vercel project settings:
   - `OPENAI_API_KEY`: your OpenAI key (mark it as sensitive)
   - `OPENAI_MODEL`: `gpt-5.6-terra`
   - `CORS_ORIGINS`: your deployment URL, e.g. `https://writewise.vercel.app` (the app itself is same-origin and does not need CORS; this only limits other websites)
3. Do **not** set `REACT_APP_BACKEND_URL` on Vercel, so the frontend calls `/api` on the same domain.
4. Deploy.

The Python runtime version is pinned by `api/.python-version` (3.12), and the Python function installs only `api/requirements.txt`. The new backend modules need no additional package.

### Conversation Studio and Smart Dictation on Vercel

Both are **off** in a deployment until you add their settings, and they should stay off until the protections below exist:

- **Conversation Studio** needs `OPENAI_CONVERSATION_MODEL`, and on a deployed server also a key of its own (`OPENAI_CONVERSATION_API_KEY`, never the Writing Studio key) and the declaration `GUARD_PLATFORM_CONTROLS=firewall,spend-limit` ([SECURITY.md](SECURITY.md)); without all three it answers 503 and the interface does not show it. Once they are set, `POST /api/conversation/turn` is public and every request spends OpenAI credit. Before setting it in Production: widen the Firewall rate-limit rule below from `/api/generate` to every path under `/api/`, set a hard spend limit that is enforced at the provider (a budget or an alert alone does not stop requests), and check the function's maximum duration (a turn can take up to about two minutes in the worst case: 60 seconds, one retry). `GET /api/conversation/status` tells the interface whether to show the workspace.
- **Smart Dictation** needs `DICTATION_ENABLED=1`, `OPENAI_TRANSCRIPTION_MODEL`, a key of its own (`OPENAI_DICTATION_API_KEY`, different from both other keys), the same declaration `GUARD_PLATFORM_CONTROLS=firewall,spend-limit`, and `DICTATION_ALLOW_REMOTE=1` as the public switch; cleanup additionally needs `DICTATION_CLEANUP_ENABLED=1` and `OPENAI_DICTATION_CLEANUP_MODEL`. Without all of them it answers 503 and no microphone is shown. Every recording's length is counted on the server before it is sent (at most 90 seconds). `DICTATION_MAX_TRANSCRIPTIONS` and `DICTATION_MAX_CLEANUPS` are counted in the memory of one server process: on serverless functions they are **not** a spending or rate limit. See [SECURITY.md](SECURITY.md), section 8, and [docs/SMART_DICTATION.md](docs/SMART_DICTATION.md).
- **Never** set `CONVERSATION_STUDIO_MOCK` or `DICTATION_MOCK` in a deployment.
- Add model settings to the **Preview** environment first, and to Production only after a preview has been checked.

### Abuse and cost protection

**See [SECURITY.md](SECURITY.md).** WriteWise runs database-free: rate limiting is the Vercel Firewall rule below, and the financial safeguard is a hard spend limit at the provider. That document has the exact dashboard steps, the settings, the limits of this approach (regional rate limiting, delayed spend-limit enforcement), the status of Smart Dictation, and the checklists for a protected preview and for production. A shared counter store is implemented as an optional upgrade and is not used.

**Spending in the current production configuration** (23 December 2026):

- Writing Studio, Conversation Studio and Smart Dictation each use a dedicated OpenAI API key. All three keys belong to one OpenAI project.
- That project has one hard spend limit of USD 20 per month, shared by the three keys. No key has a limit of its own, so separate keys are not financial isolation: any feature can use the whole allowance, and reaching the limit can stop all three.
- The limit is not a guaranteed maximum bill. The provider does not enforce it instantly, so recorded spending can exceed the configured amount. There is no separate daily cap.
- The firewall rule and the application's request limits are additional safeguards, not spending caps. The application does not read or verify the provider's billing settings.

`/api/generate` is public and every request spends OpenAI credit. The same is true of `/api/conversation/turn` once `OPENAI_CONVERSATION_MODEL` is set; the rule below must then cover `/api/` as a whole. The app itself bounds the cost of a single request (the input limits above and the 6,000 output-token cap), but it does **not** rate limit: Vercel runs the API on many short-lived instances, so a counter in application memory would not be a real global limit. Use these two platform controls instead:

1. **Vercel Firewall rate limit** (available on Hobby: 1 rate-limit rule per project). In the Vercel dashboard, open the project → **Firewall** → **Configure** → **+ New Rule**:
   - Name: `Limit POST /api`
   - If: **Request Path** *starts with* `/api/` and **Method** *equals* `POST` (this covers Writing Studio, Conversation Studio and Smart Dictation; it is the rule in production)
   - Then: **Rate Limit**, **Fixed Window**, Time Window `60s`, Request Limit `10`, key **IP**, action **Default (429)**
   - **Save Rule**, then **Review Changes** → **Publish**

   You can start with the **Log** action to see real traffic first. Vercel counts rate limits per region, so a client spread across regions can exceed the limit somewhat. The frontend shows "Too many requests. Please wait a minute and try again." when this rule responds with 429.
2. **OpenAI hard spend limit.** Use a dedicated OpenAI project for WriteWise, set a monthly spend limit on it in the OpenAI dashboard and turn on **Enforce a hard limit** ([SECURITY.md](SECURITY.md), section 7). Without that switch the limit only monitors spending, and a spend alert only sends a notification: neither stops requests. Add an alert below the limit as an early warning.

---

## API Reference

### `POST /api/generate`

Generate writing output based on the selected mode.

**Request body:**

```json
{
  "mode": "email",
  "input": "Software Engineer role at TechCorp. Need 3 years React experience.",
  "context": "Friendly and direct tone",
  "experience": "4 years React developer",
  "target_role": "Frontend Engineer",
  "skills": "React, TypeScript, Node.js",
  "variations": false,
  "paraphrase_mode": "standard",
  "summary_type": "short"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `mode` | string | Yes | One of: `auto`, `grammar`, `email`, `tone`, `rewrite`, `paraphrase`, `summarize`, `expand`, `shorten`, `humanize`, `prompt` |
| `input` | string | Yes | The text to process |
| `context` | string | No | Extra instructions (e.g. "Keep it concise for a client email") |
| `experience` | string | No | User's work experience (for personalization) |
| `target_role` | string | No | Job role being targeted |
| `skills` | string | No | Comma-separated skills |
| `variations` | boolean | No | If true, returns 3 variations instead of 1 |
| `paraphrase_mode` | string | No | `standard`, `fluency`, `formal`, `simple`, `creative` |
| `summary_type` | string | No | `short` or `bullets` |
| `tone` | string | No | Tone mode only: `professional`, `casual`, `friendly`, `diplomatic`, `formal`, `confident`, `persuasive`, `empathetic`. If omitted, the tone is taken from `context` (default `professional`) |
| `rewrite_goal` | string | No | Rewrite mode only: `clear_concise`, `more_direct`, `more_polished`, `more_persuasive`, `simplify`, `keep_style`. If omitted, the default rewrite is used |

**Limits:** `input` 12,000 characters, `context` 2,000, `experience` 1,000, `target_role` 300, `skills` 1,000. Longer values are rejected, never truncated.

`paraphrase_mode`, `summary_type`, `tone` and `rewrite_goal` are case-insensitive. A missing or empty value uses the default; any other value not in the lists above is rejected with a 400.

**Response:**

```json
{
  "output": "Subject: Frontend Engineer Application...",
  "variations": null,
  "mode": "email",
  "detected_mode": null,
  "why_good_fit": [
    "4 years of React experience directly matches the job requirement",
    "TypeScript proficiency aligns with their modern frontend stack"
  ],
  "evaluation": {
    "clarity": 9,
    "professionalism": 9,
    "personalization": 8,
    "suggestion": "Consider adding a specific project or achievement to stand out."
  }
}
```

- `why_good_fit` is `null` unless the input is a job posting and the user supplied their own background.
- `evaluation` is `null` if the model did not return valid 1-10 scores. `evaluation.personalization` is `null` when no `experience`, `target_role` or `skills` were sent. `evaluation.suggestion` may be `null`.
- `detected_mode` is `email` or `rewrite` in Auto mode, otherwise `null`.
- `secrets_redacted` is the number of possible secrets (API keys, tokens, passwords) removed from the request before it was sent to OpenAI, or `null` when there were none. It applies to every mode and every text field.
- `integrity_findings` (optional; older clients can ignore it) is what the server's word rules noticed when comparing the result with the user's text. `null`: the rules did not run. An empty list: they found nothing, which does **not** mean the meaning was checked; no client may present it as "verified". Each finding has `kind` (`figure`, `date_time`, `negation`, `condition`, `commitment`, `obligation`, `uncertainty`, `profile_claim`, `evidence_claim`, `placeholder`), `severity` (`high` or `medium`), `certainty` (`confirmed_difference`, `unsupported_addition` or `possible_change`), `message`, and optionally `output_quote`, `source_quote` and `variation`.
- `unchanged` (optional) is `true` when the single result is the user's text as they wrote it, otherwise `null`.
- In `prompt` mode, `context`, `experience`, `target_role`, `skills` and `variations` are ignored, and `variations`, `why_good_fit` and `evaluation` are always `null`.

**Errors** are returned as `{"detail": "<message safe to show the user>"}`; internal error text is only logged on the server.

| Status | When |
|--------|------|
| 400 | Invalid request: empty or too-long text, unknown mode or option, malformed JSON |
| 422 | The result would be too long to generate in full (try shorter text or turn off variations), the text was declined by the AI service's filter, or the text was too long for the AI service. The last two answered 502 before the Writing Studio reliability update when the service rejected the request outright |
| 413 | The request is larger than the route allows |
| 429 | The OpenAI account is rate limited or has reached its spend limit, or the Vercel Firewall rate limit was hit. With the optional counter store: one of its limits refused the request, and a `Retry-After` header says when to try again |
| 503 | A feature is not available on this server (not configured, or its fail-closed conditions are not met) |
| 504 | The request ran into its time limit (240 seconds for Writing Studio) and was stopped |
| 500 | The API key or model is not configured correctly, or an unexpected error |
| 502 / 503 / 504 | The AI service failed, could not be reached, or timed out |

Each request to OpenAI is capped at 6,000 output tokens, with a 90 second timeout and one retry. Error messages say that the user's text has not been changed.

### `GET /api/`

Health check. Returns `{ "message": "WriteWise API" }`.

### `POST /api/conversation/turn`

Conversation Studio. The same endpoint serves the first draft and every refinement. It answers 503 until `OPENAI_CONVERSATION_MODEL` is set.

**First turn**

```json
{
  "received_message": "Please confirm whether you can complete the remaining 150 interviews by Friday.",
  "intent": "We completed 70 interviews today. I don't want to commit to Friday. Request an extension until Monday."
}
```

**Refinement** (the client sends back the ledger it was given, the current draft and the earlier instructions)

```json
{
  "received_message": "...",
  "intent": "...",
  "facts": [{ "text": "We completed 70 interviews today", "source": "user" }],
  "constraints": ["Do not commit to Friday"],
  "current_draft": "Thank you for raising this...",
  "history": [{ "instruction": "Make it shorter", "reply": "..." }],
  "instruction": "Make it more diplomatic"
}
```

| Field | Limit |
|-------|-------|
| `received_message` | 8,000 characters, required |
| `intent` | 2,000 characters, required |
| `instruction` | 1,000 characters; requires `current_draft` |
| `current_draft` | 8,000 characters |
| `facts`, `constraints` | 30 items each, 400 characters per item. A fact's `source` is `user`, `sender` or `assumed`; a fact may carry `status: "unconfirmed"` with a `reason`, and is then shown as waiting and not sent to the model |
| `history` | 10 turns |
| `earlier_instructions` | Optional: 40 older instructions, 12,000 characters. Used only to check what the user agreed to; never sent to the model |
| `suggested_text` | Optional, also on `history` items: the AI suggestion an instruction started from. Such text can change style but cannot authorise a commitment |
| Whole request | 40,000 characters |

Unknown fields are rejected, so a client cannot send a system prompt, a model name or other provider settings.

**Response:** `turn_type` (`initial` or `refinement`), `understanding` (first turn only), `reply`, `commentary`, `clarifying_question`, `facts`, `constraints`, `constraint_kinds` (one of `content`, `commitment`, `tone`, `length`, `format` per constraint), `ledger_changes`, `warnings` (each with `message` and `source`: `check` for the server's own checks, `model` for a note raised by the AI), `suggestions`, `secrets_redacted`, and `mock` (`true` only in local demo mode; it must never appear in production).

Errors use the same shape as `/api/generate` with safe messages: `400` invalid request, `422` refused or cut-off response, `429` rate limited, `500` invalid configuration, `503` key or model not configured, `502`/`503`/`504` provider problems. A failure is never answered by another provider, another model or with demo data. Known limitation: when the provider declines a message outright, the answer is a `502` with a generic text.

Each turn is capped at 8,000 output tokens, with a 60 second timeout and one retry. Requests are sent with `store: false`.

### Smart Dictation endpoints (off by default)

| Endpoint | What it does |
|----------|--------------|
| `GET /api/dictation/status` | What the browser may offer: `available`, `cleanup_available`, `mock` and the limits. No key, model name or provider detail is exposed. With dictation off it returns `available: false` |
| `POST /api/dictation/transcribe` | Raw audio as the request body (`Content-Type` is the recording's MIME type), at most 3 MB and 90 seconds of audio as counted by the server; a recording it cannot count answers 415. Returns `transcript`, `language`, `detected_languages`. Audio is held in memory for the one request and never written to disk or logged |
| `POST /api/dictation/cleanup` | `{"transcript": "..."}` (at most 5,000 characters). Returns `cleaned_transcript`, `review_notes`, `possible_corrections` (each may list `also_removes` and may be marked `high_impact`) and `risk_flags` |

With dictation off, `transcribe` and `cleanup` answer 503. A live request that is not local answers 403. A spent per-process cap answers 429 with `limit_reached`.

---

## Environment Variables

### Backend (`/backend/.env`)

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | Your OpenAI API key. Required. In local development this one key can serve every feature. On a deployed server it is Writing Studio's key, and the other two features need keys of their own (see below). Used only by the backend and never sent to the browser |
| `OPENAI_MODEL` | Writing Studio model. Optional, defaults to `gpt-5.6-terra` |
| `OPENAI_CONVERSATION_MODEL` | Conversation Studio model. No default and no fallback to `OPENAI_MODEL`: while it is unset the endpoint answers 503 and Writing Studio is unaffected |
| `OPENAI_CONVERSATION_REASONING_EFFORT` | Optional: `none`, `low` (default), `medium`, `high`, `xhigh` or `max`, if the model supports it |
| `DICTATION_ENABLED` | `1` switches Smart Dictation on. Off by default; on in the current production release |
| `DICTATION_CLEANUP_ENABLED` | `1` adds the optional transcript cleanup. Off by default |
| `OPENAI_TRANSCRIPTION_MODEL` | Required for live dictation; no default |
| `OPENAI_DICTATION_CLEANUP_MODEL` | Required for live cleanup; no default and never inherited from another model setting |
| `DICTATION_ALLOW_REMOTE` | `1` lets live dictation answer requests that are not local. Off by default; on in the current production release. In a new deployment set it last, after the protections in SECURITY.md sections 2, 6 and 7 are in place |
| `DICTATION_MAX_TRANSCRIPTIONS`, `DICTATION_MAX_CLEANUPS` | Optional caps on live provider requests, counted in the memory of one server process and reset when it restarts. Not a spending limit on serverless hosting |
| `CONVERSATION_STUDIO_MOCK`, `DICTATION_MOCK` | `1` returns labelled demo data and calls no AI service. Local use only; never set in a deployment |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated), e.g. `http://localhost:3000` |

`OPENAI_CONVERSATION_API_KEY` is Conversation Studio's own key; on a deployed server it is required and must differ from `OPENAI_API_KEY`. `OPENAI_DICTATION_API_KEY` is Smart Dictation's own key for transcription and cleanup; on a deployed server it is required and must differ from both others. `GUARD_PLATFORM_CONTROLS` is the owner's declaration that the firewall rule and the provider's hard spend limit are in place; its only accepted value is `firewall,spend-limit`. Distinct keys separate the features' usage, not their spending: in production all three share one project limit. These settings, and those of the optional counter store (`UPSTASH_REDIS_REST_*`, other `GUARD_*`, `WRITEWISE_DEPLOYED`), are described in [SECURITY.md](SECURITY.md). `CORS_ORIGINS` takes exact origins only; `*` is not accepted, and when it is unset a deployed server allows no other website while a local one allows local pages.

`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_EFFORT` and `DICTATION_CLEANUP_MODEL` are not used. If they are set, the server ignores them and logs their names, never their values.

### Frontend (`/frontend/.env`)

| Variable | Description |
|----------|-------------|
| `REACT_APP_BACKEND_URL` | Backend API base URL, e.g. `http://localhost:8001`. Do not put any API keys in the frontend `.env`: everything in it is visible in the browser |

`.env` files are git-ignored; only the `.env.example` templates are committed.

---

## Provider Migration Note

WriteWise was originally generated on the Emergent platform, where the backend called Anthropic's `claude-sonnet-4-5-20250929` through Emergent's `emergentintegrations` wrapper and logged request metadata to MongoDB. The standalone version calls OpenAI directly with the official SDK, keeps the same prompts, request/response shape and output parsing, and stores nothing. The backend asks OpenAI for JSON-mode output so the model's response always parses into the structure the frontend expects. Output wording may differ from the original model.

---

## Writing Mode Details

### Auto Mode
Detects the best mode automatically from your input. Supports detection of: grammar errors, email intent, tone requests, paraphrase needs, summarization, and humanization.

### Email Mode
If input is a job posting, generates a personalized job application email. If input is rough text, polishes it into a professional email. Always includes a subject line. Uses your experience, target role, and skills for personalization.

### Paraphrase Styles
- **Standard** — Natural rewrite with varied wording
- **Fluency** — Smooth, easy-to-read version
- **Formal** — Professional and academic register
- **Simple** — Plain language, shorter sentences
- **Creative** — Inventive rewriting with fresh phrasing

### Summarize Formats
- **Short Summary** — 2 to 3 sentence overview
- **Bullet Points** — 4 to 6 key points

### Prompt Mode

**Write naturally. Keep your meaning.** Prompt mode transforms a rough, natural-language message into a clear, concise, LLM-ready request while preserving your original intent. You type the way you think, copy the result, paste it into ChatGPT, Claude, Gemini or another assistant, and carry on the conversation. It is not a prompt-engineering tool: the result reads like a clear message from you, not a template.

Example (fictional):

> **You type:** hey i have a python script which works fine when i test it with a csv around 5000 rows but when i use around 500000 rows it becomes really slow and sometimes memory usage goes very high i already tried removing some columns but it didnt make much difference please explain what could be causing this and what should i check first
>
> **WriteWise returns:** I have a Python script that works fine with a CSV of around 5,000 rows, but with around 500,000 rows it becomes very slow and memory usage sometimes gets very high. I already tried removing some columns, but it did not make much difference. Please explain what could be causing this and what I should check first.

Core rule: **clarify and organize, never reinterpret.**
- It fixes grammar, removes filler and repetition, and orders scattered thoughts. Several distinct requests can become a short list; a simple request stays one paragraph.
- It keeps every question, fact, number, date, constraint, decision, exclusion ("don't include pricing"), what you already tried, your uncertainty, references to files, and links.
- Each part stays the same kind of sentence: a statement is never turned into a question or a belief (no added "right?" or "I believe"), and a question stays a question.
- Technically significant tokens are kept exactly as typed, character for character: code, commands, environment variables, file paths, identifiers, package names, versions, config keys and shorthand ("k8s", "gh actions", `kubectl rollout restart deploy/api-gateway`, `MAX_RETRIES=5`, `config.yaml`). They are never expanded or re-cased.
- Ordinary words and obvious brand names get normal proofreading ("antropic" → "Anthropic", "vercel" → "Vercel", "claude code" → "Claude Code", "power bi" → "Power BI"), but an abbreviation is never expanded and a term is never swapped for a more formal one.
- When you correct yourself ("no wait, first..."), only the final version is kept.
- It keeps instructions to the assistant separate from content the assistant should write for someone else.
- It never answers or performs the request, never claims to have opened a link or file, and never adds a persona ("You are an expert..."), template sections, requirements, questions or advice. Long messages are reorganized, not summarized.

How it differs from the other modes: Grammar only fixes errors, and Rewrite or Paraphrase polish text for a human reader. Prompt mode clarifies a request for an AI reader and is stricter about not adding or dropping anything. It has no style options, extra-context field or variations. In Prompt mode, **Try an example** fills the editor with a fictional rough message (a different one each click).

How it works:
- It uses its own instructions (`backend/prompt_mode.py`) with the same OpenAI client, model and error handling as the other modes.
- Links are replaced by placeholders such as `⟦URL_1: docs.example.com⟧` before the text is sent and put back where the model placed them, so every URL comes back byte for byte. The model sees only each link's website, never the path or query.
- If the model drops, repeats or invents a link placeholder, WriteWise asks once more with a correction. If that also fails, it returns an error instead of guessing where a link belongs.
- Wrappers the model sometimes adds (code fences, "Refined prompt:" labels, surrounding quotes) are removed, and an empty result is reported as an error.

Limitations:
- Intent preservation depends on the model. The golden tests (`backend/tests/prompt_mode_cases.py`, all fictional) catch clear failures, but outputs deserve a quick read before you send them.
- Links are validated deterministically (each one present once, none invented), but whether the sentence around a link describes it correctly depends on the model, which sees only the website.
- A message whose links are mishandled twice in a row returns an error; trying again usually works.

### Secret Redaction

Before a request reaches OpenAI, in every mode and for every text field, the backend replaces obvious credentials with `[REDACTED SECRET]`:
- OpenAI-style `sk-` keys, AWS access key IDs, GitHub, Google, Slack and Stripe keys, JWTs and `Bearer` tokens
- Private key blocks
- Assignments such as `OPENAI_API_KEY=...` or `password: ...` whose value contains a digit or is 16+ characters long

The UI shows a warning when something was removed. Only the number and kind of secrets are logged, never the values. Until December 2026 this applied to Prompt mode only. This is a basic safety net, not a complete secret scanner: unusual formats and secrets written as plain words are not detected, and the generic assignment rule skips text inside URLs so query strings are never altered.

---

## Design

- Light theme by default (`#FAF7F2` background) and a dark theme (`#191715`), with a header control for light, dark or system. Every colour comes from the tokens in `frontend/src/theme.css`, which are tested for WCAG AA contrast in both themes
- The WriteWise logo and favicon keep their own colours in both themes
- A shared header with the logo, the studio switch, the status chip and the theme control
- IBM Plex Sans for body text
- JetBrains Mono for labels, badges, and code-style UI
- Scrollable tab row for all 10 modes
- Minimal, distraction-free single-page layout
- Fade-in animations on output render
- Animated score bars on evaluation display

---

## Roadmap

Engineering priorities, known limitations and the improvement backlog are in [docs/ROADMAP.md](docs/ROADMAP.md). Conversation Studio and Smart Dictation were developed in [WriteWise Companion](https://github.com/tymepas/WriteWise_Companion) (hackathon submission of 15 December 2026) and brought into this repository in December 2026; their history stays there.

Product ideas:

- [ ] Generation history with saved sessions
- [ ] Word and character count on the textarea
- [ ] Download output as `.txt`
- [ ] LinkedIn message quick template
- [ ] Thank-you note template
- [ ] Export as `.docx`
- [ ] Share output via link

---

## License

MIT
