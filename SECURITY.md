# WriteWise security and privacy

What protects the application, how to configure it, what it does not protect against, and what to check before a
preview or a production release. Written for the Phase 7 hardening of December 2026.

**Status: implemented and tested offline only.** Nothing here has run on a deployment, against a real shared store or
with a real microphone. The checklists at the end say what must be verified first.

## 1. Controls in the application

| Area | Control | Where |
|---|---|---|
| Rate limiting | Requests per client per minute and per day, across all four AI endpoints together | `backend/usage_guard.py` |
| Spending | A daily request budget per feature. With the fixed ceiling of one request (below) it bounds a day's cost | `usage_guard.py` |
| Concurrency | Requests running at once, in total and per client, as leases that expire by themselves | `usage_guard.py`, `usage_store.py` |
| Failure handling | A request is counted before it is sent, so failed and timed-out requests count. If the store cannot be asked, or a limit setting is not a number, guarded endpoints answer 503 | `usage_guard.py` |
| Fail-closed features | On a deployed server Conversation Studio and Smart Dictation answer 503 unless the shared store and that feature's daily budget are set. Demo flags switch a feature off there instead of serving demo data. The interface shows Conversation Studio only when the server confirms it | `usage_guard.py`, `dictation.py`, `server.py`, `App.js` |
| Credentials | One key, read on the server only. No endpoint returns a key, a model name or a setting | `server.py`, tests |
| Secret redaction | Obvious keys, tokens and passwords are replaced before any text goes to OpenAI: every Writing Studio mode and field, Conversation Studio, transcript cleanup | `secret_redaction.py` |
| Provider retention | Every text request is sent with `store: false` | `server.py`, `openai_structured.py` |
| Logging | No log line holds a traceback's text or an obvious secret; errors are logged as kind and place. Text of users is never logged | `request_security.py` |
| Audio | Container sniffed, at most 3 MB, length measured on the server and refused above 90 seconds (5 seconds grace). On a deployed server a recording whose length cannot be read is refused | `audio_validation.py`, `dictation.py` |
| Request size | A byte limit per route, checked before the body is parsed, also for bodies without a declared length | `request_security.py` |
| Request time | A time limit per route below the platform's limit, answered with a clear 504 | `request_security.py` |
| CORS | Exact origins only, never `*`, never credentials. Unset on a deployed server: no other website | `request_security.py` |
| API headers | `nosniff`, `no-store`, `no-referrer`, `X-Frame-Options: DENY`, a `default-src 'none'` policy on every API answer | `request_security.py` |
| Page headers | Content-Security-Policy without `unsafe-inline` scripts, `Permissions-Policy: microphone=(self)` with camera, location and others off, `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Cross-Origin-Opener-Policy` | `vercel.json` |

How the counting behaves when many requests arrive at once, and when one is interrupted:

- **A count is one atomic operation in the store** (`INCR`), and the number it returns decides. However many requests
  arrive together, exactly as many as a limit allows are let through; the rest are refused. Tested with 40 parallel
  requests against a budget of 7.
- **A concurrency lease is added before the leases are counted**, so the requests running at once never number more
  than the limit. Under a burst a request may be refused that could just have fitted. Tested with 30 parallel requests.
- **The commands of one request are not one transaction.** The only consequence is that a refused request has still
  been counted against the other limits. Nothing is ever counted too low.
- **Interrupted requests.** A request that fails, or is stopped at its time limit, gives its lease back. A function
  that is killed cannot; its lease expires after 120 to 300 seconds, at least 30 seconds longer than the request could
  have run. If the store's answer is lost, the request is refused, stays counted, and its lease is taken back.
- **Clocks.** Leases and windows use each server instance's clock. The 30-second margin is also the tolerated
  difference between two instances' clocks.

### What a day can cost: an exposure estimate, not a cap

**The limits count requests. They do not cap money.** The only control that stops spending at an amount is the
provider's own hard spend limit on the project (section 3), and the provider says recorded spend can slightly exceed
even that. The figures below say what the request budgets expose at most, under stated assumptions.

Prices read on 22 Dec 2026 from the provider's pricing page, Standard tier, per million tokens: `gpt-5.6-terra` $2.00
input and $12.00 output; `gpt-6.1-terra` $1.00 and $5.00; `gpt-6-luna` $0.10 and $0.50; `gpt-transcribe` an estimated
$0.0045 per minute of audio. The Fast tier costs twice as much; which tier a project uses is a provider setting.
**Check the prices again before relying on these figures.**

| Feature | Seen in development | Full-size request, every retry billed | Hard ceiling of one request |
|---|---|---|---|
| Writing Studio | about $0.004 | $0.17 | $0.93 |
| Conversation Studio | about $0.002 | $0.11 | $0.42 |
| Transcript cleanup | not measured | $0.004 | $0.005 |
| Transcription | about $0.002 | $0.007 (95 seconds) | **not bounded by the application** (limit 4) |

- *Full-size request:* every field at its character limit in English, the full output limit, and both attempts billed.
- *Hard ceiling:* the largest request the application can send (measured: 80 KB for Writing Studio, 170 KB for
  Conversation Studio), every byte counted as a token, the full output limit, and every provider call billed: 2 for
  Writing Studio, 4 in Prompt mode, 2 for Conversation Studio, 1 for cleanup. All stay under the provider's
  272,000-token threshold for dearer long-context prices.
- **Double every figure on the Fast tier.**

A day's exposure is each feature's daily budget multiplied by one of these columns:

| Daily budgets | Seen in development | Full-size requests | Hard ceiling |
|---|---|---|---|
| Preview: 50 Writing, 50 Conversation | $0.30 | $14 | $68 |
| Production, first weeks: 500 Writing, 200 Conversation | $2.40 | $106 | $549 |
| One client at 100 requests a day, all Writing Studio | $0.40 | $17 | $93 |

Without `GUARD_DAILY_WRITING`, Writing Studio has no daily budget at all and its exposure is not bounded by a count.
Smart Dictation's exposure is zero while it is off.

## 2. Configuration

Server variables. Values are the owner's; none is in the repository.

| Variable | Meaning | Default |
|---|---|---|
| `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN` | The shared store (a Redis database with the Upstash-compatible REST API). `KV_REST_API_URL` and `KV_REST_API_TOKEN` are read as well | none |
| `GUARD_DAILY_CONVERSATION`, `GUARD_DAILY_TRANSCRIPTION`, `GUARD_DAILY_CLEANUP` | Daily request budget of each new feature. **Required on a deployed server**, or the feature stays closed | none |
| `GUARD_DAILY_WRITING` | Daily request budget of Writing Studio | none (no budget) |
| `GUARD_PER_MINUTE` | Requests per client per minute, all AI endpoints together | 10 when deployed with a store |
| `GUARD_PER_DAY_PER_CLIENT` | Requests per client per day | 300 when deployed with a store |
| `GUARD_CONCURRENT`, `GUARD_CONCURRENT_PER_CLIENT` | Requests running at once | 20 and 2 when deployed with a store |
| `GUARD_REQUIRE_FOR_WRITING` | `1`: Writing Studio also answers 503 without the shared store | off |
| `WRITEWISE_DEPLOYED` | `1`: treat this server as deployed. Vercel is recognised by itself | off |
| `CORS_ORIGINS` | Exact origins that may call the API from another site | none when deployed; local pages otherwise |

Off a deployed server the same limits run against a store in the process's memory when they are set. That store exists
for development and tests. **It is not a safeguard and is never used on a deployed server.** The same is true of
`DICTATION_MAX_TRANSCRIPTIONS` and `DICTATION_MAX_CLEANUPS`.

## 3. What needs the owner's approval before it exists

Nothing below was provisioned or changed.

1. **A shared store.** A Redis database reachable over the Upstash REST protocol (`POST <url>/pipeline`, bearer token).
   It receives hashed client identifiers, feature names and counts; never text, addresses or keys. Each AI request
   makes two calls with at most 16 commands in all. Setup: section 8. What it means for Writing Studio: section 9.
2. **The firewall rule.** The existing Vercel Firewall rate-limit rule covers `/api/generate`. It should cover every
   path under `/api/`. The plan in use allows one rate-limit rule; its counters are per region.
3. **A provider spend limit.** A dedicated OpenAI project and key for the deployment, with a monthly spend limit
   that has "Enforce a hard limit" switched on, and alerts below it. Without that switch the limit only notifies.
   When a hard limit is reached the provider answers 429 and every feature of that project stops until the next
   month or a higher limit: Writing Studio then shows "busy". A separate project with its own small limit for Preview.
4. **The page headers in `vercel.json`.** Approved by the owner on 22 Dec 2026. They take effect with the next deployment.
5. **Whether pushed branches build previews.** Today they do (section 5).

## 4. Known limits

1. **No sign-in.** A client is an address. People behind one address share an allowance, and someone with many
   addresses is held only by the daily budgets and the total concurrency.
2. **Counting is by fixed windows.** A burst across the edge of a window can reach about twice the per-minute figure.
   Within a window no race lets more requests through than the limit (section 1).
3. **Writing Studio without a shared store** is limited only by the platform's firewall rule.
4. **A recording's length is read from the timestamps the file declares.** A deliberately forged file can understate
   it, and the 3 MB size limit does not bound the length either: speech at a very low bitrate is about an hour, and
   near-silence far more. The provider documents a 25 MB upload limit and no limit on length. So for a hostile client
   the cost of one transcription is not bounded by the application; only the number of transcriptions is. This has to
   be settled (measure the audio frames themselves, or require sign-in) before dictation is opened to remote use.
5. **Secret redaction recognises patterns.** A secret in an unusual form or written as ordinary words is not found.
6. **`store: false`** keeps a request out of the provider's 30-day application state. It does not change abuse
   monitoring: the provider's data page (read 22 Dec 2026) says abuse-monitoring logs are kept for up to 30 days for
   text requests by default, and that Zero Data Retention needs the provider's prior approval. For audio
   transcription the same page lists no retention of either kind.
7. **A store outage closes every guarded endpoint**, Writing Studio included once a store is configured. That is the
   intended direction of failure.
8. **Client identifiers are salted hashes**, so the store holds no addresses, but they are pseudonymous, not anonymous.
9. **Styles may be inline** (`style-src 'unsafe-inline'`), which the interface's components need. Fonts come from Google.
10. `POST /api/generate` ignores unknown fields instead of rejecting them, as before.
11. The reliability limits of the product are unchanged and are listed in `README.md` and `memory/PRD.md`: results and
    replies must be read before use, and the checks on them are word rules, not a verification of meaning.

## 5. Platform facts

Read on 22 Dec 2026, without signing in to the platform and without changing anything.

| Fact | Source |
|---|---|
| A push to a branch of this repository produced a Preview deployment (6 Oct 2026, by `vercel[bot]`, for the branch of pull request 1) | GitHub's public deployment record |
| That preview answers every path, `/api/` included, with a redirect to Vercel sign-in: it is behind Vercel Authentication | one GET request |
| Production sends HSTS and no other security header for pages; the API answers a foreign origin without `Access-Control-Allow-Origin`, so `CORS_ORIGINS` is set there | two GET requests |
| Function duration with Fluid compute: default and maximum 300 seconds on Hobby; up to 800 on Pro. Fluid compute is on by default for projects created since 23 Apr 2025 | Vercel documentation |
| Request and response bodies of a function: 4.5 MB; a larger request is answered 413 by the platform | Vercel documentation |
| Rate-limit rules: 1 on Hobby, 40 on Pro; fixed window of 10 seconds to 10 minutes; counted by address, per region | Vercel documentation |
| Standard Protection covers every deployment except production domains and is the default for new projects | Vercel documentation |
| Previews for every pushed branch are the default; `git.deploymentEnabled` in `vercel.json` or an Ignored Build Step turns them off | Vercel documentation |
| The platform overwrites `X-Forwarded-For` with the client's address | Vercel documentation |

**Not verifiable without the dashboard:** the project's plan, whether Fluid compute is on, the function's configured
duration, the firewall rule as it is today, which variables exist in the Preview and Production environments, and the
Deployment Protection setting itself (only its effect on one old preview was observed).

## 6. Checklist: protected Preview deployment

**Rule for the first preview: it holds no unrestricted production OpenAI credential.** Either no `OPENAI_API_KEY` at
all in the Preview environment, or the key of a separate provider project with a hard spend limit of a few dollars.

Before the branch is pushed (the push itself builds a preview):

- [ ] **Deployment Protection** is "Standard Protection" with Vercel Authentication (Settings, Deployment Protection).
- [ ] **`OPENAI_API_KEY` is not shared with Preview.** Open the variable in Settings, Environment Variables. If
      "Preview" is ticked for the production key, untick it. A variable applies to new deployments only.
- [ ] No `*_MOCK`, `DICTATION_*` or `OPENAI_CONVERSATION_MODEL` variable exists in Preview yet.
- [ ] Fluid compute is on, or the function's maximum duration is at least 300 seconds (Settings, Functions).
- [ ] The function region is `iad1`, as observed, so the store belongs in `us-east-1`.
- [ ] Decide that this push may build a preview. To prevent it for this branch instead, use the Ignored Build Step.

Stage 1, a preview with no key and no store. Signed in to Vercel:

- [ ] `GET /api/` answers `{"message": "WriteWise API"}`.
- [ ] `GET /api/conversation/status` and `GET /api/dictation/status` answer `available: false`.
- [ ] The page shows Writing Studio only: no Conversation Studio button, no microphone.
- [ ] The response headers of the page are the six of `vercel.json`, and the browser console shows no policy
      violation in the light and the dark theme.
- [ ] Generate answers "Writing Studio is not available on this server yet" (no key), and
      `POST /api/conversation/turn` answers 503.
- [ ] Without signing in, the preview address redirects to Vercel sign-in for the page and for `/api/`.

Stage 2, a restricted key and the Preview store (sections 8 and 10), added to the Preview environment only, then redeployed:

- [ ] Writing Studio generates. A text with a made-up key in it comes back with the redaction notice.
- [ ] The eleventh Writing request within a minute is refused with "Too many requests".
- [ ] The store's data browser shows keys that start with `ww:`, holding numbers and no text.
- [ ] With `OPENAI_CONVERSATION_MODEL` and `GUARD_DAILY_CONVERSATION=3` added: the button appears, three turns work,
      the fourth is refused with the daily-limit message.
- [ ] With the store token deliberately replaced by a wrong one and redeployed: every AI request answers 503 and the
      provider's usage page shows no request. Put the right token back.
- [ ] The provider project's usage for the day is what these few requests should cost.

## 7. Checklist: production readiness

- [ ] The three approvals of section 3 that concern production are done: a production store of its own, the firewall
      rule on `/api/`, and a provider hard spend limit.
- [ ] The store was added in the order of section 9, and Writing Studio was checked within minutes of the redeploy.
- [ ] `CORS_ORIGINS` is the production origin only. No `*_MOCK` variable and no `DICTATION_ALLOW_REMOTE` exists.
- [ ] Daily budgets are set from a cost the owner accepts for one day, using the ceilings of section 1.
- [ ] Smart Dictation stays off until a real-microphone test, a decision on limit 4 and sign-in exist.
- [ ] The evaluation framework has been brought up to date for the hardened backend (it must accept five imports of
      the security modules, without loosening its network guard) and the free evaluation and the private validation
      have been run on the hardened backend, not only on the Phase 6 version.
- [ ] A person has reviewed results of each feature. The known reliability limits are accepted for the release or repaired.
- [ ] The preview checklist passed on the commit that is released.
- [ ] Monitoring: someone looks at the provider's usage and at refusals in the logs during the first days.

## 8. Setting up the shared store (owner-operated)

Not done by anyone yet. Nothing here needs code changes. Facts about Upstash and Vercel were read from their public
pages on 22 Dec 2026; check the screens as you go.

**Plan and layout**

- **Two databases:** `writewise-production` and `writewise-preview`. The application's keys carry no environment
  name, so one shared database would let preview tests spend production's budgets.
- **Plan: Pay as you go** ($0.20 per 100,000 commands on the pricing page). A free account has one database and
  500,000 commands a month, about 31,000 AI requests; when that runs out the store rejects commands and **every
  guarded endpoint, Writing Studio included, answers 503**. At 1,000 AI requests a day the cost is about $1 a month.
- **Region: AWS `us-east-1` (N. Virginia)** as primary, no read regions. The function runs in `iad1`, which is the
  same place.
- **Eviction: off** (the default). With eviction on, a full database would silently drop counters.
- **Budget:** if you set a maximum monthly budget on the production database, set it far above expected use (for
  example $10, about 300,000 AI requests). Reaching it stops the store and therefore the application.

**Create each database**

1. Sign in at the Upstash console, open **Redis**, choose **Create Database**.
2. Name it, choose the primary region above, no read regions, leave eviction unticked, choose Pay as you go.
3. On the database page find the REST connection details. Copy the REST URL and the standard REST token. **Not the
   read-only token:** the application has to write.

**Variables in Vercel** (Settings, Environment Variables; type Secret; one environment each)

| Variable | Production | Preview |
|---|---|---|
| `UPSTASH_REDIS_REST_URL` | URL of `writewise-production` | URL of `writewise-preview` |
| `UPSTASH_REDIS_REST_TOKEN` | its standard token | its standard token |
| `GUARD_PER_MINUTE` | `10` | `10` |
| `GUARD_PER_DAY_PER_CLIENT` | `100` | `50` |
| `GUARD_CONCURRENT` | `10` | `5` |
| `GUARD_CONCURRENT_PER_CLIENT` | `2` | `2` |
| `GUARD_DAILY_WRITING` | `500`, or three times your busiest day | `50` |
| `GUARD_DAILY_CONVERSATION` | `200`, only when Conversation Studio is released | `50`, at stage 2 |
| `GUARD_DAILY_TRANSCRIPTION`, `GUARD_DAILY_CLEANUP` | leave unset: dictation stays closed | leave unset |

Add the URL and the token **together**. A variable changes nothing until the next deployment. The Vercel Marketplace
integration is an alternative: it writes `KV_REST_API_URL` and `KV_REST_API_TOKEN`, which the application also reads,
but which environments it writes them to was not verified, so adding the two variables by hand is the safer way.

**Verify a database before the application uses it.** In PowerShell, with the two values set in the session only
(never paste a token into a chat or a file):

```powershell
$env:UPSTASH_REDIS_REST_URL = Read-Host "REST URL"; $env:UPSTASH_REDIS_REST_TOKEN = Read-Host "REST token"
```

```powershell
Invoke-RestMethod -Method Post -Uri "$env:UPSTASH_REDIS_REST_URL/pipeline" -Headers @{ Authorization = "Bearer $env:UPSTASH_REDIS_REST_TOKEN" } -ContentType "application/json" -Body '[["SET","ww:check","0","EX","60","NX"],["INCR","ww:check"],["ZADD","ww:checkset","1","a"],["ZCARD","ww:checkset"],["ZREM","ww:checkset","a"]]'
```

Expected: five items with `result` values `OK`, `1`, `1`, `1`, `1`. An `error` item or a 401 means the wrong token or
a read-only one. Then verify through the application with stage 2 of section 6.

## 9. Writing Studio and the shared store: avoiding an outage

Writing Studio keeps working after a release as long as the release itself adds no store variable. It was tested
in each of these states:

| Production configuration | Writing Studio |
|---|---|
| No store variable (the state right after release) | Works exactly as before, limited by the firewall rule only |
| Only one of the two store variables | Works as before; the store counts as not configured |
| Both store variables, store reachable | Works, now limited: 10 a minute and 2 at once per client by default, plus the settings above |
| Both store variables, store not reachable, wrong token, read-only token, or quota or budget used up | **Answers 503 until it is fixed** |
| A `GUARD_*` value that is not a whole number of at least 1 | **Answers 503 until it is fixed** |

**From the moment both store variables are in Production, Redis is a runtime requirement of Writing Studio.** That is
deliberate: limits that cannot be checked are treated as refused. To get there without an outage:

1. Release with no store variable. Check Writing Studio.
2. Prove the store on Preview (section 6, stage 2).
3. Add both Production variables and the `GUARD_*` values, redeploy, and within minutes send one Writing Studio request
   and look for `ww:` keys in the production database.
4. If Writing Studio answers "WriteWise cannot take this request right now": roll back to the previous deployment in
   Vercel, or remove both store variables and redeploy. Either restores the state of step 1.
5. Afterwards, watch for: a rotated or deleted token, a deleted database, a spent Upstash budget, and the provider's
   hard spend limit. Each stops Writing Studio.

## 10. A restricted key for Preview

1. In the provider's console create a project named for the preview, separate from production.
2. In its limits, set a monthly spend limit of a few dollars and switch on "Enforce a hard limit".
3. Create an API key in that project and store it as `OPENAI_API_KEY` for the **Preview** environment only, type Secret.
4. Leave `OPENAI_MODEL` as in production. Add `OPENAI_CONVERSATION_MODEL` to Preview only when stage 2 reaches it.

