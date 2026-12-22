# WriteWise security and privacy

What protects the application, how to configure it, what it does not protect against, and what to check before a
preview or a production release.

**Architecture: database-free.** WriteWise has no login, stores no communication of its users, and runs without an
application database. Rate limiting is the platform firewall's; the cap on spending is the provider's hard spend
limit; everything else is checked inside each request. A shared counter store (Redis) is implemented and tested but
unused: it is an optional upgrade (section 11), dormant unless its two variables are set.

**Status: implemented and tested offline only.** Nothing here has run on a deployment or with a real microphone.

## 1. Controls

| Area | Control | Where |
|---|---|---|
| Rate limiting | Per address, by the platform firewall rule on every AI request | Vercel Firewall (section 6) |
| Spending | A hard monthly spend limit per API key and per project at the provider. Writing Studio and Conversation Studio use different keys, so one cannot spend the other's limit | OpenAI (section 7), `usage_guard.py`, `openai_structured.py` |
| Cost of one request | Fixed ceilings: characters in, tokens out, provider calls per request | `server.py`, `conversation_studio.py`, `transcript_cleanup.py` |
| Fail-closed features | On a deployed server Conversation Studio opens only with an explicit declaration and a key of its own (section 2). Smart Dictation is closed (section 8). Demo flags switch a feature off there. The interface shows Conversation Studio only when the server confirms it | `usage_guard.py`, `dictation.py`, `server.py`, `App.js` |
| Credentials | Keys are read on the server only. No endpoint returns a key, a model name or a setting | `server.py`, tests |
| Secret redaction | Obvious keys, tokens and passwords are replaced before any text goes to OpenAI, in every feature and mode | `secret_redaction.py` |
| Provider retention | Every text request is sent with `store: false` | `server.py`, `openai_structured.py` |
| Logging | No log line holds a traceback's text, a user's text or an obvious secret | `request_security.py` |
| Audio | Container sniffed, at most 3 MB, length read on the server and refused above 90 seconds (limit 5 below) | `audio_validation.py`, `dictation.py` |
| Request size and time | A byte limit and a time limit per route, below the platform's | `request_security.py` |
| CORS | Exact origins only, never `*`, never credentials. Unset on a deployed server: no other website | `request_security.py` |
| Headers | Security headers on every API answer; for pages a Content-Security-Policy without inline-script permission and `Permissions-Policy: microphone=(self)` | `request_security.py`, `vercel.json` |

## 2. Configuration of a database-free deployment

Server variables. Values are the owner's; none is in the repository.

| Variable | Meaning |
|---|---|
| `OPENAI_API_KEY` | Writing Studio's key |
| `OPENAI_CONVERSATION_API_KEY` | Conversation Studio's own key, with its own hard spend limit. **Must differ from `OPENAI_API_KEY`** |
| `OPENAI_CONVERSATION_MODEL` | Conversation Studio's model; no default |
| `GUARD_PLATFORM_CONTROLS` | The owner's declaration that the firewall rule and the provider's hard spend limit are in place. The only accepted value is `firewall,spend-limit` |
| `CORS_ORIGINS` | Exact origins that may call the API from another site |

The application cannot see a firewall rule or a spend limit. So on a deployed server (Vercel, or `WRITEWISE_DEPLOYED=1`)
**Conversation Studio answers 503 and is not shown** unless all of this holds:

1. `GUARD_PLATFORM_CONTROLS` is exactly `firewall,spend-limit`. Unset, or any other value such as `1` or `firewall`: closed.
2. `OPENAI_CONVERSATION_API_KEY` is set and is not the Writing Studio key. **It never falls back to the Writing Studio
   key**: without a key of its own there is no client and no request.
3. `OPENAI_CONVERSATION_MODEL` is set.
4. No `GUARD_*` count limit is set. Those belong to the optional store; without one nothing would enforce them, so
   their presence is treated as a mistake.
5. `CONVERSATION_STUDIO_MOCK` is not set.

Writing Studio needs none of these and works as before. Off a deployed server (local development) one key is enough,
as before.

## 3. Limits of this architecture

Stated plainly, because they are the price of running without a store.

1. **Firewall rate limiting is regional and per address.** Vercel counts a rate limit per region: a client that
   reaches several regions gets the limit in each. The key is the address (or a TLS fingerprint), the window is at
   most 10 minutes, and on the Hobby plan there is one rate-limit rule for all AI endpoints together. There is no
   daily limit, no limit for all clients together and no limit on requests running at once. Someone who changes
   addresses is not held by it. The platform sends no alert when the rule refuses requests.
2. **The provider's spend limit is enforced with a delay.** The provider says: "Enforcement is not instantaneous, so
   recorded spend can slightly exceed the configured amount." It gives no figure for the delay. Requests already
   running finish. The limit is monthly; there is no daily limit. A spend alert only notifies.
3. **A limit can be used up quickly, and then the feature is off.** One address staying inside 10 requests a minute
   can spend a $25 limit in about 15 minutes with maximum-size requests, or in about 10 hours with typical ones. The
   feature then answers "busy" until the owner raises the limit or the month ends. Separate keys keep this to the one
   feature.
4. **The application cannot verify the dashboards.** The declaration in section 2 is the owner's word. A rule that
   is missing or wrong is found only by testing on a preview (section 9).
5. **A recording's length is read from the timestamps the file declares.** A forged file can understate it, and the
   3 MB size limit does not bound the length. So the cost of one transcription is not bounded for a hostile client.
   This is why Smart Dictation is closed on deployed servers (section 8).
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

**The only thing that stops spending at an amount is the provider's hard spend limit**, and it can be slightly
exceeded (limit 2). In a month the exposure is the sum of the keys' hard limits plus that overshoot. In a day it can
be the same amount: nothing in this architecture spreads a month's limit over its days.

Prices read on 22 Dec 2026 from the provider's pricing page, Standard tier, per million tokens: `gpt-5.6-terra` $2.00
input and $12.00 output; `gpt-6.1-terra` $1.00 and $5.00; `gpt-6-luna` $0.10 and $0.50; `gpt-transcribe` an estimated
$0.0045 per minute of audio. The Fast tier costs twice as much. **Check the prices again before relying on these.**

| Feature | Seen in development | Full-size request, every retry billed | Hard ceiling of one request |
|---|---|---|---|
| Writing Studio | about $0.004 | $0.17 | $0.93 |
| Conversation Studio | about $0.002 | $0.11 | $0.42 |
| Transcript cleanup | not measured | $0.004 | $0.005 |
| Transcription | about $0.002 | $0.007 (95 seconds) | not bounded by the application (limit 5) |

*Full-size:* every field at its limit in English, full output, both attempts billed. *Hard ceiling:* the largest
request the application can send, every byte counted as a token, full output, every provider call billed (2 for
Writing Studio, 4 in Prompt mode, 2 for Conversation Studio, 1 for cleanup).

With example limits of $25 for the Writing Studio key and $10 for the Conversation Studio key, a month's exposure is
about $35 plus the overshoot, whatever the traffic. How many requests that is: about 6,000 typical or 150 full-size
Writing Studio requests, and about 5,000 typical or 90 full-size Conversation Studio turns.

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
| Hard spend limits exist per organization, per project and per API key, monthly; at the limit requests get 429 | OpenAI documentation |

**Not verifiable without the dashboards:** the Vercel plan, whether Fluid compute is on, the firewall rule as it is
today, which variables exist in Preview and Production, the Deployment Protection setting, and how Bot Protection's
challenge treats the application's own background requests.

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

Must not exist in either environment: `UPSTASH_*`, `KV_REST_*`, any `GUARD_*` other than `GUARD_PLATFORM_CONTROLS`,
`CONVERSATION_STUDIO_MOCK`, `DICTATION_*`. The production `OPENAI_API_KEY` must not be ticked for Preview.

## 7. OpenAI dashboard configuration (owner-operated)

Labels as in OpenAI's documentation on 22 Dec 2026; where a label was not documented, the step is described.

1. **Two projects:** one for production, one for preview. Create them in the dashboard.
2. **Project hard limit.** Project settings, **Limits**, in **Spend** select **Edit spend limit**, enter the **Monthly
   spend limit**, turn on **Enforce a hard limit**, **Save**. Without that switch the limit only notifies. Example:
   $40 for production, $5 for preview.
3. **Two API keys in each project**, named for their feature. Their full value is shown when they are created.
4. **Key hard limits.** API keys page, edit the key, under **Monthly spend limit** select **Set hard limit**, enter
   the amount, **Save**. Example: $25 for the Writing Studio key and $10 for the Conversation Studio key in
   production; $3 each in preview. The project limit should not be below their sum, or it stops both first.
5. **Permissions.** If the key form offers a restricted scope, choose the narrowest one that still allows creating
   responses. Its labels were not in the documentation I could read.
6. **Spend alert.** **Alerts** in the project or organization settings, the spend alert under **Default alerts**: set
   a percentage of the monthly limit, for example 50, add the recipients, save.
7. Put each key into Vercel as in section 6 E, and nowhere else.

When a key's limit is reached the provider answers 429 with `api_key_spend_limit_exceeded`, and that feature shows
"busy" until the limit is raised or the month ends. The other key keeps working.

## 8. Smart Dictation: closed publicly for now, not local-only by design

Smart Dictation is complete and works locally: recording, transcript review, selective corrections, all four fields.
On a deployed server it is closed, and the database-free declaration deliberately does not open it. It is meant to be
released. The minimum that is still missing, none of which needs Redis:

1. **Reliable audio validation.** Measure the length from the audio frames themselves instead of the timestamps a file
   declares, and refuse any recording that cannot be measured that way. That bounds one transcription at about 95
   seconds, about $0.007 at today's price, and closes limit 5.
2. **Keys of its own.** A key for transcription and cleanup with its own hard spend limit, never the Writing Studio
   or Conversation Studio key. Today cleanup shares Conversation Studio's client; that has to be separated.
3. **The same fail-closed declaration, extended to dictation**, replacing `DICTATION_ALLOW_REMOTE` as the way it is
   opened on a deployed server.
4. **A test with real microphones** in the browsers to be supported, Safari included (it records another format), under
   the page's security headers.
5. **The firewall rule already covers its requests** (`POST /api/dictation/...`). Bot Protection's challenge has to be
   checked with an audio upload.

Until then: `DICTATION_ENABLED` stays unset in every deployment.

## 9. Checklist: protected Preview deployment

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

## 10. Checklist: production readiness

- [ ] Sections 6 and 7 are done for Production: the rule on `POST /api/`, both keys with hard limits, the project
      limit enforced, a spend alert.
- [ ] `GUARD_PLATFORM_CONTROLS` was set only after those were verified on a preview.
- [ ] `CORS_ORIGINS` is the production origin only. No `*_MOCK` and no `DICTATION_*` variable exists.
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
