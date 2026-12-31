# WriteWise security and privacy

The [Vite release checks](docs/VITE_MIGRATION.md) require the approved six headers and two pinned inline script hashes. The build and local production server check the generated page against a reviewed shell, including the application module and stylesheet. This narrow check does not sanitize arbitrary HTML. Review changes independently before updating any pin. Verify deployment headers on each new protected Preview.

## Python backend maintenance · 31 December 2026

**A local candidate, not released.** Production still runs the earlier versions until the owner approves a release.

**Why.** `fastapi==0.110.1` allows only Starlette 0.37.2, which is affected by known advisories. Two concern addresses, and the usage guard relied on one: it recognised an AI request by `request.url.path` and let everything else pass. Starlette built that address from the `Host` header without checking it ([GHSA-86qp-5c8j-p5mr](https://github.com/Kludex/starlette/security/advisories/GHSA-86qp-5c8j-p5mr)). In a local test with the released code, such a request ran without being counted, and a Conversation Studio that was meant to be closed answered.

**What that means for Production is not shown.** Nothing was tried there. Without a store the guard counts nothing in Production; it only checks whether a feature may be open. The firewall rule and the provider's spend limit do not depend on this code, and Smart Dictation checks its own configuration a second time. Whether the platform passes such a header on is not known.

**What changed**

| | |
|---|---|
| Usage guard | An endpoint that can spend is marked with its feature (`@usage_guard.spends("writing")`). The guard reads the mark from the endpoint the router chose, never from an address. An endpoint without a valid mark can only be read; anything else is refused with 503 |
| Packages | FastAPI 0.165.2 and Starlette 1.11.2. New: `annotated-doc` and `opentelemetry-api`, which FastAPI needs. All Production packages are exact in `api/requirements.txt`. The others stay at what the earlier requirements would install on that day |
| Behaviour | JSON has to be sent with a JSON content type, otherwise the answer is 400. The interface always does. Answers carry `Vary: Origin` |

**Not reachable here, but fixed as well:** the advisories about forms, `FileResponse`, `StaticFiles` and `HTTPEndpoint`. The application uses none of them. FastAPI can export telemetry only when `FASTAPI_OTEL_AUTO_CONFIGURE` is set and an exporter is installed. Neither is the case. Leave both out.

**Keeping it so.** Exact versions no longer move by themselves. Look at the advisories of the maintainers too, not only at the global databases: on 31 December 2026 four of Starlette and one of FastAPI were missing there. A new endpoint needs its mark and an entry in `backend/tests/test_usage_guard_routes.py`.

The acceptance described below covers five findings in frontend test tooling. It does not cover this change.

## N2 and local maintenance · 29 December 2026

The [N2 Production release](https://github.com/tymepas/WriteWise_Project/pull/11) retained six unresolved development-tooling advisories. On 29 December 2026, the owner accepted that exposure for N2 under the reviewed safeguards through 15 January 2027, with no automatic renewal or transfer. Automatic dismissal does not resolve a finding.

At the 29 December 2026 pre-release assessment, the N2 Production build used Zod 3.25.76 for Hooks lint. The locally validated maintenance candidate changed only that transitive dependency to 4.6.7. [The Zod advisory](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5) no longer applied to the candidate. Five reviewed advisories remained in test tooling, one high (parse5) and four moderate (glob and minimatch). At that point the owner had neither accepted the candidate’s residual risk nor approved its release.

Review external code and execution changes before use. Keep privileged credentials out of Preview and leave external cloud identity trust unconfigured. Isolate untrusted code from secrets and private files. Reassess on a new critical or high advisory, a dependency or build configuration change (including the lockfile), runtime inclusion, untrusted tooling inputs, changed severity or exploitation conditions, a supported fix becoming available or applicable, weakened safeguards, or a changed candidate.

## Frontend dependency review · 25 December 2026

Local removal of unused Router, Recharts and direct Zod declarations reduced the Vite audit from nine advisory IDs to six. The remaining 23 affected packages (five high, 18 moderate) are confined to lint and test tooling. Lint runs during the build. Restrict configuration, patterns and markup to reviewed inputs and isolate jobs from secrets. The inspected browser bundle was unchanged. See the [dependency review](docs/VITE_MIGRATION.md#local-dependency-hardening--25-december-2026-utc) for exposure and follow-up. Production requires remediation or explicit owner acceptance with an expiry.

## Current configuration observation — 24 December 2026

The Vercel dashboard showed the enabled `WriteWise API Protection` custom rule matching `POST` requests whose path starts with `/api/`: a fixed 60-second window, 10 requests keyed by IP address, and HTTP 429 as the action. This was configuration inspection, not an enforcement test. The dashboard showed Bot Protection **inactive**; earlier references to Log mode describe historical configuration or procedures, not its current status. Preview authentication was enabled and the three provider key variables were targeted to Production in the metadata inspected; sensitive-variable classification was not independently verified. The previously recorded shared provider spending limit was not independently rechecked in this review. A rate limit is not a spending cap or application authentication; platform and provider behavior can change.

The historical Emergent credential's invalidation is unverified and requires owner action. The pre-migration npm audit reported 54 affected package entries and 79 distinct advisory URLs; these are not independent production exploit counts. Frontend exposure and Python dependencies require further review. A replacement encrypted source-only recovery snapshot has been decrypted and verified against the reviewed file checksums. Its confidentiality depends on the owner retaining an unexposed passphrase and the local access controls. Representative functional recovery was verified with accepted coverage limitations; complete regression recovery is not established. It does not preserve Git history or account settings.

The release descriptions, provider spending figures and checklists below retain the earlier documented context. Verify current platform and provider settings before relying on them.

What protects the application, how to configure it, what it does not protect against, and what to check before a
preview or a production release.

**Architecture: database-free.** WriteWise has no login, stores no communication of its users, and runs without an
application database. Rate limiting is the platform firewall's; the financial safeguard is one hard monthly spend limit
at the provider, shared by all three features; everything else is checked inside each request. A shared counter store
(Redis) is implemented and tested but unused: it is an optional upgrade (section 11), dormant unless its two variables are set.

**Status: in production.** Writing Studio has run in this configuration since 22 December 2026, Conversation Studio and
Smart Dictation since 23 December 2026 (https://write-wise-project.vercel.app, tag `release-2026-12-23`): three
separate API keys in one OpenAI project, one hard spend limit of USD 20 per month on that project, the firewall rule on
`POST /api/`, no store. No key has a spend limit of its own. What was verified before the release and what was not is
recorded in sections 8, 9 and 10.

## 1. Controls

| Area | Control | Where |
|---|---|---|
| Rate limiting | Per address, by the platform firewall rule on every AI request | Vercel Firewall (section 6) |
| Spending | One hard monthly spend limit on the production project at the provider (USD 20), shared by all three features and enforced with a delay (section 3). Writing Studio, Conversation Studio and Smart Dictation each use a key of their own. That separates their usage, not their spending: any feature can use the whole limit | OpenAI (section 7); the distinct keys: `usage_guard.py`, `openai_structured.py`, `transcription_provider.py` |
| Cost of one request | Fixed ceilings: characters in, tokens out, provider calls per request | `server.py`, `conversation_studio.py`, `transcript_cleanup.py` |
| Fail-closed features | On a deployed server Conversation Studio and Smart Dictation open only with an explicit declaration and a key of their own (section 2). Demo flags switch a feature off there. The interface shows a feature only when the server confirms it | `usage_guard.py`, `dictation.py`, `server.py`, `App.jsx` |
| Credentials | Keys are read on the server only. No endpoint returns a key, a model name or a setting | `server.py`, tests |
| Secret redaction | Obvious keys, tokens and passwords are replaced before any text goes to OpenAI, in every feature and mode | `secret_redaction.py` |
| Provider retention | Every text request is sent with `store: false` | `server.py`, `openai_structured.py` |
| Logging | No log line holds a traceback's text, a user's text or an obvious secret | `request_security.py` |
| Audio | At most 3 MB. The length is counted from the audio itself (Opus packets, AAC frames, uncompressed bytes), not from what the file declares; more than 90 seconds is refused, and so is any recording that cannot be counted completely (section 8) | `audio_validation.py`, `dictation.py` |
| Request size and time | A byte limit and a time limit per route, below the platform's | `request_security.py` |
| CORS | Exact origins only, never `*`, never credentials. Unset on a deployed server: no other website | `request_security.py` |
| Headers | Security headers on every API answer; for pages a Content-Security-Policy without inline-script permission and `Permissions-Policy: microphone=(self)` | `request_security.py`, `vercel.json` |

## 2. Configuration of a database-free deployment

Server variables. Values are the owner's; none is in the repository. This is the complete list.

| Variable | Meaning |
|---|---|
| `OPENAI_API_KEY` | Writing Studio's key |
| `OPENAI_MODEL` | Writing Studio's model (default `gpt-5.6-terra`) |
| `CORS_ORIGINS` | Exact origins that may call the API from another site |
| `GUARD_PLATFORM_CONTROLS` | The owner's declaration that the firewall rule and the provider's hard spend limit are in place. The only accepted value is `firewall,spend-limit`. Needed by Conversation Studio and by Smart Dictation |
| `OPENAI_CONVERSATION_API_KEY` | Conversation Studio's own key. It has no spend limit of its own today (section 7) |
| `OPENAI_CONVERSATION_MODEL` | Conversation Studio's model; no default |
| `OPENAI_DICTATION_API_KEY` | Smart Dictation's own key, for transcription and for transcript cleanup. It has no spend limit of its own today (section 7) |
| `DICTATION_ENABLED` | `1` switches Smart Dictation on |
| `DICTATION_ALLOW_REMOTE` | `1` lets dictation answer anyone but the machine it runs on. **The public switch.** Set in Production since 23 December 2026; in a new deployment it is set last |
| `OPENAI_TRANSCRIPTION_MODEL` | The transcription model; no default (`gpt-transcribe`) |
| `DICTATION_CLEANUP_ENABLED`, `OPENAI_DICTATION_CLEANUP_MODEL` | Optional transcript cleanup and its model; no default (`gpt-6-luna`) |

On a deployed server the three keys must be three different keys. Different keys show each feature's usage separately and
let one feature be closed alone by disabling its key. They do not give a feature a budget of its own.

The application cannot see a firewall rule or a spend limit. So on a deployed server (Vercel, or `WRITEWISE_DEPLOYED=1`)
a feature answers 503 and is not shown unless all of its conditions hold.

**Conversation Studio**

1. `GUARD_PLATFORM_CONTROLS` is exactly `firewall,spend-limit`. Unset, or any other value such as `1` or `firewall`: closed.
2. `OPENAI_CONVERSATION_API_KEY` is set and is not the Writing Studio key. **It never falls back to the Writing Studio
   key**: without a key of its own there is no client and no request.
3. `OPENAI_CONVERSATION_MODEL` is set.
4. No `GUARD_*` count limit is set. Those belong to the optional store; without one nothing would enforce them.
5. `CONVERSATION_STUDIO_MOCK` is not set.

**Smart Dictation**

1. `GUARD_PLATFORM_CONTROLS` is exactly `firewall,spend-limit`, as above.
2. `OPENAI_DICTATION_API_KEY` is set and is neither the Writing Studio key nor Conversation Studio's. **It never falls
   back to either**: transcription and cleanup have no client without it. This holds on every deployed server, with
   or without the optional store.
3. `DICTATION_ENABLED=1` and `OPENAI_TRANSCRIPTION_MODEL` are set (and the two cleanup settings, for cleanup).
4. `DICTATION_ALLOW_REMOTE=1`. Without it a deployed server answers 403 to every dictation request.
5. No `GUARD_*` count limit is set, and `DICTATION_MOCK` is not set.

Writing Studio needs none of these and works as before. Off a deployed server (local development) one key is enough
for everything, as before.

## 3. Limits of this architecture

Stated plainly, because they are the price of running without a store.

1. **Firewall rate limiting is regional and per address.** Vercel counts a rate limit per region: a client that
   reaches several regions gets the limit in each. The key is the address (or a TLS fingerprint), the window is at
   most 10 minutes, and on the Hobby plan there is one rate-limit rule for all AI endpoints together. There is no
   daily limit, no limit for all clients together and no limit on requests running at once. Someone who changes
   addresses is not held by it. The platform sends no alert when the rule refuses requests.
2. **The provider's spend limit is enforced with a delay, so it is not a guaranteed maximum bill.** The provider says:
   "Enforcement is not instantaneous." Recorded spending can exceed the configured amount; it gives no figure for the
   delay. The limit is monthly; there is no daily limit. A spend alert only notifies, and so does a spend limit without
   the switch **Enforce a hard limit**.
3. **The shared limit can be used up quickly, and then all three features can stop.** The three keys share one project
   limit of USD 20 per month, so heavy use of one feature can close the others too. *Illustrative estimate, not a
   measurement:* at the prices of 22 December 2026 (section 4), one address staying inside 10 requests a minute with
   Writing Studio requests alone would spend USD 20 in about 12 minutes with full-size requests, or in about 8 hours
   with typical ones. Full-size is not the worst case: requests nearer the hard ceiling of section 4, or several
   addresses, would be faster. The features then answer with a general "busy" message until the owner raises the limit
   or the provider's next monthly cycle begins.
4. **The application cannot verify the dashboards.** The declaration in section 2 is the owner's word: the application does
   not read the firewall or the provider's billing settings. A rule that is missing or wrong is found only by testing on
   a preview (section 9).
5. **The count of a recording's audio has not met real microphones in every browser.** It is exact for the shapes it
   accepts and refuses everything else, so an unexpected shape fails as "cannot be checked", never as an unbounded
   cost. It was verified with real recordings from Edge only; Firefox's and Safari's are built by hand in the tests
   (section 8). It relies on a decoder producing what each packet says, which the Opus and AAC formats define.
6. **No sign-in.** A client is an address. People behind one address share its allowance.
7. **Secret redaction recognises patterns.** A secret in an unusual form or written as ordinary words is not found.
8. **`store: false`** keeps a request out of the provider's 30-day application state. It does not change abuse
   monitoring: the provider's data page (read 22 Dec 2026) says abuse-monitoring logs are kept for up to 30 days for
   text requests by default, and that Zero Data Retention needs the provider's prior approval.
9. **Styles may be inline** (`style-src 'unsafe-inline'`), which the interface's components need. Fonts come from Google.
10. `POST /api/generate` ignores unknown fields instead of rejecting them, as before.
11. The reliability limits of the product are unchanged and are listed in `README.md` and `memory/PRD.md`: results and
    replies must be read before use, and the checks on them are word rules, not a verification of meaning.

## 4. What it can cost: an exposure estimate, not a cap

**The only control that acts on an amount of money is the provider's hard spend limit**, and it can be exceeded (section
3, limit 2). In a month the exposure is the production project's one limit of USD 20 plus that overshoot, for all three
features together. In a day it can be the same amount: nothing in this architecture spreads a month's limit over its
days.

Prices read on 22 Dec 2026 from the provider's pricing page, Standard tier, per million tokens: `gpt-5.6-terra` $2.00
input and $12.00 output; `gpt-6.1-terra` $1.00 and $5.00; `gpt-6-luna` $0.10 and $0.50; `gpt-transcribe` an estimated
$0.0045 per minute of audio. The Fast tier costs twice as much. **Check the prices again before relying on these.**

| Feature | Seen in development | Full-size request, every retry billed | Hard ceiling of one request |
|---|---|---|---|
| Writing Studio | about $0.004 | $0.17 | $0.93 |
| Conversation Studio | about $0.002 | $0.11 | $0.42 |
| Transcript cleanup | not measured | $0.004 | $0.005 |
| Transcription | about $0.002 | $0.007 (95 seconds) | $0.007: nothing longer than 95 seconds is sent |

*Full-size:* every field at its limit in English, full output, both attempts billed. *Hard ceiling:* the largest
request the application can send, every byte counted as a token, full output, every provider call billed (2 for
Writing Studio, 4 in Prompt mode, 2 for Conversation Studio, 1 for cleanup).

*Illustrative estimate* with the prices and request sizes above (22 December 2026) and the shared limit of USD 20: used by
one feature alone, the limit corresponds to about 5,000 typical or 120 full-size Writing Studio requests, or to about
10,000 typical or 180 full-size Conversation Studio turns. These are alternatives, not separate allowances, and requests
near the hard ceiling would reach the limit sooner.

## 5. Platform facts

Read on 22 Dec 2026, without signing in to the platform and without changing anything.

| Fact | Source |
|---|---|
| A push to a branch of this repository produced a Preview deployment (6 Oct 2026, by `vercel[bot]`) | GitHub's public deployment record |
| That preview answers every path, `/api/` included, with a redirect to Vercel sign-in | one GET request |
| Production sends HSTS and no other security header for pages; the API gives a foreign origin no CORS header | two GET requests |
| The function runs in `iad1` | response header of `GET /api/` |
| Function duration with Fluid compute: 300 seconds on Hobby. Request and response bodies: 4.5 MB | Vercel documentation |
| Hobby: 3 custom firewall rules, 1 of them a rate-limit rule. Fixed window of 10 seconds to 10 minutes. Counted per region. Conditions can be joined with AND | Vercel documentation |
| Bot Protection is available on all plans, off by default, with Log and Challenge. Attack Mode is available on all plans | Vercel documentation |
| The platform overwrites `X-Forwarded-For` with the client's address | Vercel documentation |
| Monthly hard spend limits can be set per organization, per project and, optionally, per API key; several can apply to one request. At a limit requests get 429, with the code `project_spend_limit_exceeded` for a project and `api_key_spend_limit_exceeded` for a key. What production uses is in section 7 | OpenAI documentation, read again on 23 Dec 2026: [managing projects](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform), [spend limits](https://developers.openai.com/api/docs/guides/spend-limits) |

**Not verifiable without the dashboards:** the Vercel plan, whether Fluid compute is on, the firewall rule as it is
today, the spend limits set at the provider, which variables exist in Preview and Production, the Deployment Protection
setting, and how Bot Protection's challenge treats the application's own background requests.

## 6. Vercel dashboard configuration (owner-operated)

Labels as in Vercel's documentation on 22 Dec 2026. A changed variable applies only to deployments made afterwards.

**A. Deployment Protection.** Project, then **Deployment Protection**. In **Vercel Authentication**, the toggle is on
and the protected environment is the standard one (everything except production domains). **Save**.

**B. The rate-limit rule.** Project, then **Firewall**, then **Configure**, then **+ New Rule**. On Hobby there is one
rate-limit rule, so edit the existing `/api/generate` rule into this one.

1. Name: `Limit AI requests`.
2. **If**: **Request Path**, **Starts with**, `/api/`.
3. Add a condition with **AND**: **Method**, **Equals**, `POST`.
4. **Then**: **Rate Limit**. Strategy **Fixed Window**, **Time Window** `60s`, **Request Limit** `10`, key **IP**.
5. Follow-up action: **Too Many Requests (429)**. To watch real traffic first, choose **Log**, then change it.
6. **Save Rule**, then **Review Changes**, then **Publish**.

The interface shows "Too many requests. Please wait a minute and try again." when this rule answers.

**C. Bot Protection.** **Firewall**, then **Rules**, section **Bot Management**, rule **Bot Protection**: choose **Log**.
**Review Changes**, **Publish**. After a preview has shown that generating, conversing and the status requests still
work, choose **Challenge** and publish again. If any of them stops working under Challenge, go back to **Log**.

**D. Attack Mode** is the emergency switch during an abuse run: Firewall overview, **⋯**, **Enable Attack Mode**, for
1, 6 or 24 hours.

**E. Environment variables.** Project, then **Environment Variables**, **Add New**: name, value, the environment, **Save**.
Keys as type Secret. Then redeploy.

| Variable | Production | Preview |
|---|---|---|
| `OPENAI_API_KEY` | the production Writing Studio key | the preview Writing Studio key, or none at stage 1 |
| `OPENAI_MODEL`, `CORS_ORIGINS` | as today | as needed |
| `OPENAI_CONVERSATION_API_KEY` | the production Conversation Studio key | the preview Conversation Studio key, at stage 2 |
| `OPENAI_CONVERSATION_MODEL` | `gpt-6.1-terra` | `gpt-6.1-terra`, at stage 2 |
| `GUARD_PLATFORM_CONTROLS` | `firewall,spend-limit`, only after B and section 7 are done | the same, at stage 2 |
| `OPENAI_DICTATION_API_KEY`, `DICTATION_ENABLED`, `OPENAI_TRANSCRIPTION_MODEL`, `DICTATION_CLEANUP_ENABLED`, `OPENAI_DICTATION_CLEANUP_MODEL` | set since 23 December 2026 (section 8) | only for a microphone test on a preview (section 9, stage 3) |
| `DICTATION_ALLOW_REMOTE` | `1`, set since 23 December 2026. In a new deployment it is the last step | `1`, for that test |

The Preview column is the procedure for a staged release. Today Preview holds no provider key (section 9).

Must not exist in either environment: `UPSTASH_*`, `KV_REST_*`, any `GUARD_*` other than `GUARD_PLATFORM_CONTROLS`,
`CONVERSATION_STUDIO_MOCK`, `DICTATION_MOCK`. In a new deployment no `DICTATION_*` variable is set in Production before
the owner decides to release dictation. The production `OPENAI_API_KEY` must not be ticked for Preview.

## 7. OpenAI dashboard configuration (owner-operated)

**In production today** (confirmed by the owner, 23 December 2026; the application cannot check it): one production project
with three keys, one for each feature, and one enforced hard limit of USD 20 per month on the project. No key has a limit
of its own.

The steps below set up a deployment. Labels as in OpenAI's documentation on 22 Dec 2026; where a label was not documented,
the step is described.

1. **Two projects:** one for production and, if a preview is to hold keys, one for preview. Create them in the dashboard.
2. **Project hard limit.** Project settings, **Limits**, in **Spend** select **Edit spend limit**, enter the **Monthly
   spend limit**, turn on **Enforce a hard limit**, **Save**. Without that switch the limit only monitors spending and
   requests continue. Production uses USD 20; for a preview project a small amount such as USD 5 is an example.
3. **Three API keys in each project**, named for their feature: Writing Studio, Conversation Studio, Smart Dictation.
   Their full value is shown when they are created. The dictation key can wait until section 8.
4. **Key hard limits: optional, not configured today.** A possible later improvement, so that one feature cannot use the
   whole project limit. API keys page, edit the key, under **Monthly spend limit** select **Set hard limit**, enter the
   amount, **Save**. The project limit still applies to all keys together: below the sum of the key limits, it can stop
   every feature before a key reaches its own.
5. **Permissions.** If the key form offers a restricted scope, choose the narrowest one that still allows creating
   responses. Its labels were not in the documentation I could read.
6. **Spend alert.** **Alerts** in the project or organization settings, the spend alert under **Default alerts**: set
   a percentage of the monthly limit, for example 50, add the recipients, save. An alert only notifies; it stops nothing.
7. Put each key into Vercel as in section 6 E, and nowhere else.

**When the project limit is reached**, the provider documents HTTP 429 with the code `project_spend_limit_exceeded` for
requests billed to that project, whichever key they use. (For a key limit the code would be
`api_key_spend_limit_exceeded`, and other keys could continue unless another limit applies.) It lasts until the limit is
raised or the next monthly cycle begins.

The application does not tell this apart from an ordinary provider rate limit. It answers any provider 429 with its
general message, "WriteWise is busy right now. Please try again in a moment." or "Transcription is busy right now. Please
try again in a moment." Only Writing Studio's log line includes the provider's error code; the other features log the
error type and the status. If "busy" persists, look at the project's usage and limit in the OpenAI dashboard.

## 8. Smart Dictation: released, verified in one browser

Smart Dictation is complete: recording, the original transcript for review, optional cleanup, selective corrections,
and all four input fields. It was released on 23 December 2026. Three things were missing for a database-free release and are
now implemented:

1. **The audio itself is counted.** Every Opus packet says in its first byte how much sound it holds, and a decoder
   produces exactly that; every AAC sample is one frame of fixed length; uncompressed WAV is its bytes. The server adds
   these up and also reads the declared timestamps, and refuses when either says more than 90 seconds (5 seconds
   grace). So one transcription costs at most about $0.007 at today's price, whoever sends it.
2. **Anything that cannot be counted completely is refused** with a clear message: more than one track, another
   codec, an encoded track, several frames in one block, stray or hidden bytes, a truncated file. No dependency was
   added and nothing is decoded: the parsers walk the file once, in a bounded number of steps.
3. **A key of its own and the declaration**, as in section 2.

| Browser | What it records | Counted | Verified with |
|---|---|---|---|
| Chrome, Edge | WebM with Opus | yes | real recordings from Edge in the integrated tests: the count equals the browser's own timestamps |
| Firefox | WebM or Ogg with Opus | yes | recordings built by hand in the tests |
| Safari | MP4 with AAC LC, in fragments | yes | recordings built by hand in the tests |
| any | uncompressed WAV | yes | built by hand |
| any | MP3, FLAC, compressed WAV, Opus or other codecs in MP4 | **refused** | no browser records these with this application |

**What was done before `DICTATION_ALLOW_REMOTE=1` was set in Production (23 December 2026), and what was not.**

1. **A test with a real microphone, in Microsoft Edge only**, against the release build on the owner's machine: two
   recordings (10.3 and 14.9 seconds), counted and declared length equal, transcription in about 1.9 seconds each, one
   cleanup with corrections accepted and rejected, insertion into both studios. Then in production: a transcription
   (1.57 seconds) and a cleanup (3.38 seconds). **Chrome, Firefox and Safari were not tested with a real
   microphone**; a recording that cannot be counted is refused before any provider request, so the open risk is a
   feature that does not work in that browser.
2. **The platform configuration:** the firewall rule (it covers `POST /api/dictation/...`), a dictation key of its own
   under the project's hard limit. Not done: a limit for that key alone, and Bot Protection checked with an audio
   upload.
3. **The owner's decision** to release with this evidence. Transcription inaccuracies were observed in the test; the
   review step, which shows the original transcript and inserts nothing before it is read, is the protection.

**A lesson from the release.** A key value with a line break inside it passes every configuration check and fails at the
first request with a connection error; a dictation key that repeats another feature's key closes dictation. The
start-up log line `Protection state` says which: `own_dictation_key`, `dictation_key_same_as_writing_key`,
`dictation_key_same_as_conversation_key`. Booleans only, never a value.

## 9. Checklist: protected Preview deployment

**Record of the release of December 2026:** stage 1 was run on the protected, keyless preview of the integration and
passed. Stages 2 and 3 were skipped by the owner's decision: no provider key was added to Preview, and the first
provider requests of each feature were made in Production, one feature at a time. The checklist stays as the procedure
for a release that wants it.

**Rule for the first preview: it holds no unrestricted production OpenAI credential.**

Before the branch is pushed (the push itself builds a preview):

- [ ] Section 6 A is in place.
- [ ] The production `OPENAI_API_KEY` is not ticked for Preview.
- [ ] No `*_MOCK`, `DICTATION_*`, `UPSTASH_*`, `KV_REST_*` or `GUARD_*` variable exists in Preview.
- [ ] Fluid compute is on, or the function's maximum duration is at least 300 seconds.

Stage 1, a preview with no key. Signed in to Vercel:

- [ ] `GET /api/` answers. `GET /api/conversation/status` and `GET /api/dictation/status` answer `available: false`.
- [ ] The page shows Writing Studio only: no Conversation Studio button, no microphone.
- [ ] The page's response headers are the six of `vercel.json`; no policy violation in the console in either theme.
- [ ] `POST /api/conversation/turn` answers 503.
- [ ] Without signing in, the preview address redirects to Vercel sign-in for the page and for `/api/`.

Stage 2, the preview project's two keys (section 7) and the variables of section 6 E in Preview only, then redeployed:

- [ ] Writing Studio generates. A text with a made-up key in it comes back with the redaction notice.
- [ ] With `GUARD_PLATFORM_CONTROLS` still unset: Conversation Studio is hidden and answers 503.
- [ ] With it set to `firewall,spend-limit`: the button appears and a turn works.
- [ ] With `OPENAI_CONVERSATION_API_KEY` removed and redeployed: hidden and 503 again; the provider's usage shows no
      Conversation Studio request on the Writing Studio key. Put it back.
- [ ] The firewall rule refuses the eleventh POST within a minute with 429, for Writing Studio and Conversation Studio.
- [ ] Bot Protection in **Log**, then **Challenge**: everything above still works.
- [ ] The provider shows each feature's requests on its own key.

Stage 3, Smart Dictation, in Preview only (the variables of section 6 E, a preview dictation key):

- [ ] With `OPENAI_DICTATION_API_KEY` unset: no microphone is shown and `POST /api/dictation/transcribe` answers 503.
- [ ] With it set: the microphone appears in all four fields; the real-microphone test of section 8 passes in each
      browser to be supported, and the server log shows `counted` and `declared` within a second of each other.
- [ ] A recording longer than 95 seconds is refused; the provider's usage shows no request for it.
- [ ] Dictation requests appear on the dictation key only.

## 10. Checklist: production readiness

**Record of the release of December 2026, against this list:**

| Point | State at the release |
|---|---|
| Firewall rule on `POST /api/` | in place: 10 requests per address per 60 seconds, answered 429; verified in production |
| Keys with hard limits | three separate keys under **one** project limit of USD 20 per month. No key has a limit of its own, so one feature can use the whole budget |
| `GUARD_PLATFORM_CONTROLS` set after verification on a preview | set without it (section 9) |
| `CORS_ORIGINS`, no `*_MOCK` variable | as required |
| `DICTATION_*` only after section 8 | released on the evidence recorded in section 8 |
| Limits of section 3 accepted | accepted by the owner |
| Evaluation framework up to date, free evaluation and private validation run | the framework's scan was corrected and the free evaluation passed on the release candidate. **The private validation was not run.** The framework itself still lives in the Companion repository (docs/ROADMAP.md, E-1) |
| A person has reviewed results of each feature | production smoke tests by the owner; no structured human review |
| Usage and traffic watched in the first days | the owner's task |

- [ ] Sections 6 and 7 are done for Production: the rule on `POST /api/`, a separate key for each feature, the project's
      hard limit enforced, a spend alert. Hard limits per key are optional.
- [ ] `GUARD_PLATFORM_CONTROLS` was set only after those were verified on a preview.
- [ ] `CORS_ORIGINS` is the production origin only. No `*_MOCK` variable exists.
- [ ] No `DICTATION_*` variable exists in Production, unless section 8 is complete and the owner has decided to
      release dictation.
- [ ] The limits of section 3 are accepted for the release, in particular 1, 2 and 3.
- [ ] The evaluation framework has been brought up to date for the hardened backend, without loosening its network
      guard, and the free evaluation and the private validation have been run on this backend.
- [ ] A person has reviewed results of each feature. The known reliability limits are accepted or repaired.
- [ ] Someone looks at the provider's usage and the firewall's traffic during the first days.

## 11. Optional upgrade: a shared counter store

Not used. It becomes active only if `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` (or `KV_REST_API_URL` and
`KV_REST_API_TOKEN`) are set, which needs the owner's decision: it adds an external database.

**What it adds:** requests per client per minute and per day across regions, a daily request budget per feature,
limits on requests running at once, and refusal when the limits cannot be checked. A count is one atomic operation,
so parallel requests cannot pass a limit together; interrupted requests free their slot or let it expire.

**What it would hold**, and nothing else: no text, no address, no user agent, no key.

| Key | Holds | Expires |
|---|---|---|
| `ww:m:<client>:<minute>` | a request count | 120 seconds |
| `ww:d:<client>:<UTC day>` | a request count | 48 hours |
| `ww:f:<feature>:<UTC day>` | a request count, only when that feature has a daily budget | 48 hours |
| `ww:c:all`, `ww:c:<client>` | one id per running request, removed when it ends | 3 to 6 minutes |

`<client>` is the first 24 hexadecimal characters of SHA-256 over a fixed word, the UTC day and the address. The salt
is not secret, so whoever holds the data can recover an address by trying all of them: it is address-derived personal
data. It should get a secret salt before the store is ever used.

**What it costs in return:** an external vendor, and a new way to fail. From the moment both variables are in
Production the store is a runtime requirement of Writing Studio too: unreachable, a wrong or read-only token, or a
spent quota means 503 until it is fixed.

**When to adopt it:** if limits are actually being used up by abuse, if daily budgets are wanted, or if sign-in is added.

**Settings with a store:** `GUARD_PER_MINUTE` (default 10), `GUARD_PER_DAY_PER_CLIENT` (300), `GUARD_CONCURRENT` (20),
`GUARD_CONCURRENT_PER_CLIENT` (2), `GUARD_DAILY_WRITING`, and, required for those features, `GUARD_DAILY_CONVERSATION`,
`GUARD_DAILY_TRANSCRIPTION`, `GUARD_DAILY_CLEANUP`; `GUARD_REQUIRE_FOR_WRITING=1` makes the store mandatory for
Writing Studio. Setup, if it is ever chosen: two databases (production, preview), Pay as you go, AWS `us-east-1`,
eviction off, the standard token; add both variables together; release without them first.

The memory store in the code exists for development and tests. It is not a safeguard and is never used on a deployed
server. The same is true of `DICTATION_MAX_TRANSCRIPTIONS` and `DICTATION_MAX_CLEANUPS`.
