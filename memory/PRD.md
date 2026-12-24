# WriteWise — AI Writing Platform PRD

## Problem Statement
WriteWise is an AI-powered writing platform for professionals and job seekers. It combines general writing tools (grammar, paraphrase, summarize, humanize) with job-focused intelligence (email generation, tone rewriting) powered by the OpenAI API.

## Architecture
- **Frontend**: React 18, Vite 8, Tailwind CSS 3, Shadcn UI, Lucide React
- **Backend**: FastAPI, Python (stateless)
- **AI**: OpenAI Responses API via the official `openai` SDK (`OPENAI_API_KEY`, `OPENAI_MODEL`, default `gpt-5.6-terra`)
- **Database**: None; per-request database logging was removed in September 2026.
- **Hosting**: Vercel static frontend and FastAPI function with same-origin `/api` requests.

## Writing Modes (FROZEN — do not modify prompts)

| Mode | Behavior |
|------|----------|
| Auto | Intent-based routing. Smart rewrite by default. Routes to email if input is job-related or email-like. |
| Grammar | Fixes errors, smooths awkward phrasing. Preserves meaning and tone. |
| Email | Professional email with Subject line. Structured: opening, body, close. Natural not templated. |
| Tone | Rewrites in specified tone. Matches register of original. |
| Rewrite | Tightens clarity and flow. Removes redundancy. Does not add ideas. |
| Paraphrase | 5 styles: Standard, Fluency, Formal, Simple, Creative. Same meaning, different shape. |
| Summarize | Short (2-3 sentences) or Bullet Points (4-6 bullets). |
| Expand | Adds useful context and detail. No filler. |
| Shorten | Cuts to core message. Preserves tone and intent. |
| Humanize | Matches original register. Professional stays professional. Casual becomes conversational. |
| Prompt | (Oct 2026) Turns a rough natural-language message into a clear, LLM-ready request, preserving intent. Clarify and organize, never reinterpret. Own instructions in backend/prompt_mode.py; URLs masked, validated and restored; secrets redacted. |

## AI Prompt Status: FROZEN (Apr 2026)
- SYSTEM_MESSAGE: tone-matching, directness, no em dashes, intent preservation
- All 10 mode prompts: finalized and stable
- Global rules: intent protection, tone-context matching, no meta-commentary
- Do not modify prompts without explicit user approval
- **Dec 2026 change, approved by the owner (integration decision D4):** the Writing Studio reliability update changed SYSTEM_MESSAGE and the mode instructions (grounding in the user's text, "return unchanged" when nothing is wrong, the stricter Expand instruction, an optional suggestion). The prompts are frozen again in that state; the rule above still applies to any further change.

## Key Features
- Personalization Panel (Experience, Target Role, Skills)
- Output Variations (3 versions: Professional, Confident, Friendly)
- Why You're a Good Fit bullets (email + job post)
- Output Evaluation scores (Clarity, Professionalism, Personalization) + suggestion
- Quick Templates: Job Application, Follow-up Email, Cold Outreach, Referral Request
- Regenerate button
- Copy to clipboard (with fallback)
- WriteWise SVG logo with gradient W icon
- Loading card with animated W icon
- Dynamic loading messages per mode

## Dec 2026: WriteWise Companion integration (local candidate, not released)

Integrated by content from `tymepas/WriteWise_Companion` at commit `418fb601a58482f7a02c8427bfa9e004f028589c` on the local branch `feature/writewise-companion-integration` (base: `main` at `0a1f35e`). Nothing of it is committed, pushed or deployed until the owner reviews it.

- **Two workspaces.** Writing Studio (opens first, all modes kept, Prompt mode included) and Conversation Studio (`POST /api/conversation/turn`; own model setting `OPENAI_CONVERSATION_MODEL`, no fallback; 503 while unset).
- **Conversation Studio safeguards:** stateless sessions; server-side ledger merge; fact provenance (`user`, `sender`, `assumed`; unconfirmed facts wait for the user); commitment detection where only the user's own words authorise a promise; secret redaction; unknown request fields rejected; no message text in logs.
- **Smart Dictation:** complete in all four fields (Writing Studio text and context, Conversation Studio intention and refinement), with transcript review, one-by-one correction suggestions and a second confirmation for high-impact corrections. **Off by default**; local test configuration uses fake providers (`DICTATION_MOCK`, `npm run preview:mock`, `npm run test:integrated`). Not validated with a real microphone.
- **Writing Studio reliability:** grounded prompts, text returned unchanged when nothing is wrong, optional suggestion, `integrity_findings` and `unchanged` in the response, clearer error texts, and 422 instead of 502 when the provider declines a text or reports it as too long.
- **Theme:** colour tokens with light (default), dark and system; the WriteWise name, logo, favicon, page title and link preview are unchanged.
- **Runtime:** OpenAI only. No new runtime or frontend runtime package; three development packages for tests.
- **Kept from the original at integration:** `vercel.json`, `api/`, the health-check plugin, the earlier design brief, and this document. The obsolete preview plugin and design brief were later removed.
- **Not transferred:** the evaluation framework, review keys, private validation sets, recordings, local results, and the Companion's name and branding.

### Known limits of the integrated candidate
- Writing Studio can still change the meaning in ways no word rule sees; findings are prompts to look, never a verification.
- Conversation Studio answers 502 with a generic text when the provider declines a message (deferred, decision D6).
- The system prompt of Conversation Studio still names "WriteWise Companion" internally (not shown to users). It was left byte for byte as validated; changing it changes the prompt digest the evidence is bound to.
- No human review, no validation on private cases and no real-microphone test of the integrated application yet.
- No sign-in, per-user limits, provider budget alerts or widened firewall rule: the new endpoints must not be public before those exist.

## Dec 2026: Phase 7 security and privacy hardening (local, not committed, not released)

Details, settings, known limits and checklists: `SECURITY.md`. **Architecture decision of the owner (22 Dec 2026): database-free**, in line with the product principle of no login, no stored user communication and no application database. Rate limiting is the Vercel Firewall rule; the cap on spending is the provider's hard spend limit, with a separate key for Conversation Studio; Conversation Studio opens on a deployed server only with the explicit declaration `GUARD_PLATFORM_CONTROLS=firewall,spend-limit` and a key of its own, never the Writing Studio key. A shared counter store (Redis) is implemented as a dormant, optional upgrade. Smart Dictation is complete and is meant to be released: the server now counts the length of a recording from the audio itself and refuses what it cannot count, and dictation has a key of its own and the same fail-closed declaration; it stays closed publicly until it has been verified with real microphones and the platform configuration exists (`SECURITY.md`, section 8). Also in this phase: demo flags refused on deployed servers; the interface shows Conversation Studio only when the server confirms it; secret redaction in every Writing Studio mode; `store: false` on every text request; safe logging; measured recording length; request size and time limits; strict CORS; security headers for API answers and, through `vercel.json`, for pages. The theme, the branding and all integrated features are unchanged, and so are the reliability limits listed above.

Open before any release: the firewall rule widened to every AI request, the provider's hard spend limits and the two keys (all owner-operated, steps in `SECURITY.md`); verification on a protected preview; the evaluation framework brought up to date for the hardened backend.

## Deployment Status
- Sep 2026: migrated off Emergent to a standalone React + FastAPI + OpenAI stack
- Historical CRA/CRACO verification used Node 20.19.4 / npm 10.8.2 and Python 3.12.
- Phase 19 local Vite checks used Node 24.20.0 / npm 11.19.0 and Python 3.12.10. Verify the deployed runtime separately.
- Keep credentials in the server environment. Local backend dotenv files are Git-ignored.

## Backlog

### P1 — Next priorities
- [ ] Generation history (store and display past results per session)
- [ ] Word / character count on textarea
- [ ] Download output as .txt

### P2 — Nice to have
- [ ] LinkedIn message quick template
- [ ] Thank-you note template
- [ ] Export as .docx
- [ ] Share output via link
