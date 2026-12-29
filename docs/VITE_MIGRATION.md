# Vite migration

Phase 19 replaces the CRA/CRACO frontend from PR #9 (`681194e`). Results here describe local checks. Verify the deployed version and runtime in the release record.

## Architecture

CRA 5 and CRACO 7 coupled Webpack, transpilation, linting and Jest. Vite 8.4.6 and the official React plugin 6.4.0 now serve and bundle the application. The stable 8.4 line receives regular patches. The plugin handles Fast Refresh and automatic JSX. Only the application entry and shell needed renaming to `.jsx`. Babel is scoped to Jest, which still handles JSX in `.test.js`. The package stays CommonJS with explicit module extensions for tooling. Vite, Jest and jsconfig all map `@/` to `src/`.

The supported Node range is `^22.18.0 || ^24.0.0`. Prefer Node 24 for deployment. Only Node 24.20.0 with npm 11.19.0 was tested locally. The frontend engine declaration alone does not select the Vercel runtime.

Vite and the production Browserslist intentionally replace CRA's market-share policy with explicit modern targets. They start at Chrome 111, Edge 111, Firefox 114, Safari 16.4 and iOS Safari 16.4. Older browsers may receive unsupported syntax. These are compilation targets, not a cross-browser test matrix. Firefox 114–120 lacks `:has()`, so below 360 px the Dictation field rows may retain wider gaps and wrap. Recording also depends on device and browser support.

The HTML entry moved from public to the frontend root. Public assets are copied as-is, so keep that directory limited to reviewed public files. Tailwind 3 scans the root HTML and source. PostCSS 8 and Autoprefixer continue to process the existing styles. The browser receives no frontend dotenv configuration. Both dotenv loading and public env prefixes are disabled. The former CRA URL has no effect. Do not put provider credentials in frontend files.

All requests use relative `/api` paths. The Vite development server binds to 127.0.0.1:3000 and requires a free port. Its fixed proxy forwards to 127.0.0.1:8001 without rewriting paths, including raw audio and the language query. Development uses a different origin from localhost, so existing localhost preferences stay with that origin. Production and protected Preview use the existing Vercel rewrite and server-side availability checks. Keep the installation, output directory, Python function exclusions and rewrite together. No production proxy or SPA fallback was added.

The two inline scripts still run in the head before React. Vite leaves their source intact while CRA minified it. The two corresponding CSP hashes in vercel.json were recomputed from emitted bytes. `npm run build` requires zero lint warnings and checks the emitted page after compilation. The validator independently pins the six header values, both inline script hashes and the reviewed HTML shell. Only line endings and the two Vite asset fingerprints can vary in that shell. The module and stylesheet must exist and be nonempty. Review every change to the HTML, scripts or policy independently before revising pins. This check is specific to the generated page and is not a general HTML sanitizer. Keep scripts restricted to self and approved hashes, connections to self and microphone to self. Use the security-aware local server for production checks. Development HMR does not represent deployment CSP.

## Local validation

Use a clean shell without provider credentials, live test switches or custom provider endpoints. Leave actual environment files alone. Use the root virtual environment or point `PYTHON` to the intended interpreter. The PowerShell example was checked with Python 3.12 and python-dotenv 1.2.4. It uses the same in-memory probe as the test servers and refuses to import the application if dotenv cannot be disabled. It clears the child environment and enables local demo responses for Conversation and Dictation. Writing has no backend demo mode. Use the mock preview for Writing. Check ports first and never reuse unknown services.

From the repository root in an optional separate terminal, start the isolated FastAPI demo.

```powershell
@'
import os, sys
keep = {k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
os.environ.clear()
os.environ.update(keep, PYTHON_DOTENV_DISABLED="1", CONVERSATION_STUDIO_MOCK="1",
                  DICTATION_ENABLED="1", DICTATION_MOCK="1", DICTATION_CLEANUP_ENABLED="1",
                  OPENAI_BASE_URL="http://127.0.0.1:9")
sys.path.insert(0, os.path.abspath("backend/tests"))
from dotenv_guard import disable_dotenv
disable_dotenv()
sys.path.pop(0)
sys.path.insert(0, os.path.abspath("backend"))
import server, uvicorn
if (server.usage_guard.deployed() or server.usage_guard.store_settings()
        or server.usage_guard.conversation_key() or server.usage_guard.dictation_key()
        or os.getenv("OPENAI_BASE_URL") != "http://127.0.0.1:9"):
    raise SystemExit("Unsafe demo settings")
uvicorn.run(server.app, host="127.0.0.1", port=8001, access_log=False)
'@ | .\.venv\Scripts\python.exe -I -
```

From the root in a second terminal, run the desired commands. Stop each interactive server with Ctrl+C before switching tasks.

```powershell
$env:PYTHON_DOTENV_DISABLED = "1"
$env:WRITEWISE_LOCAL_ONLY = "1"  # disable Google Fonts in the Playwright page fixture
.\.venv\Scripts\python.exe -m pytest backend/tests --ignore=backend/tests/integration -q
Set-Location frontend
npm ci
npm start                     # or npm run dev
npm run lint
node --test scripts/lint.test.cjs
npm run build
npm test                      # interactive watch
npm run test:unit -- --runInBand
npm run test:e2e -- --workers=4
npm run test:integrated
npm run preview:mock
```

Playwright uses Edge by default. The local production-build test server on port 4173 (override with E2E_PORT) refuses unexpected API requests. Integrated tests also require a free port 8123 and route requests to a scripted FastAPI application. They use the existing build. The mock preview at http://127.0.0.1:4180 uses synthetic responses without FastAPI. Keep the Python live integration directory excluded from this workflow.

## Results and limits

| Local check | CRA | Vite |
| --- | ---: | ---: |
| Unit and component | 322 | 322 |
| Mocked Edge suite | 117 | 163 (130 existing, 29 policy cases and four N1 cases) |
| Integrated Edge | 9 | 9 |
| Installed package entries | 1,471 | 792 |
| npm audit entries / distinct advisory URLs | 54 / 79 | 26 / 9 |
| JS bytes / gzip | 478,279 / 149,336 | 454,393 / 144,811 |
| CSS bytes / gzip | 114,316 / 21,453 | 109,927 / 20,549 |

All prior frontend test identities passed. The five original paired synthetic screenshots were byte-identical using fallback fonts. Check the intended web fonts separately. The original CRA and Vite measurements used the same Windows machine, but CRA generated source maps and used a different browser policy. Vite emits one JS chunk, one stylesheet, HTML and the favicon with source maps disabled. Representative builds took 25.02 s and 9.62 s respectively. Cache state and concurrent activity varied, so these figures do not isolate bundler performance. Time from server launch to a visible editor was 13.67 s for CRA and 4.18 s for Vite. That is a fairer startup comparison than the first HTTP response alone. Explicitly pinning the targets during review produced identical JS, CSS and HTML to the earlier Vite build.

Isolation relied on allowlisted child environments, disabled dotenv, mock clients, a closed loopback provider destination and local test servers. No provider traffic was observed. A Windows Python audit hook used during earlier checks did not intercept all asynchronous networking and cannot independently establish network isolation.

Two backend concurrency checks returned 503s against a local fake store in the Windows sandbox on both builds. Both passed natively. The exact cause remains unestablished. The full native mocked suite after the shared dotenv changes passed 4,012 tests, including four new guard tests, with the same nine expected failures, no skips and three deprecation warnings.

The final N1 run preserved all 159 earlier mocked Edge cases and all nine integrated workflows. The 322 Jest results were reused because application source, tests and Jest configuration were unchanged. Four strict lint checks passed separately. The earlier Chrome run covered 130 mocked and nine integrated tests.

### N1 · Generated HTML line endings

When Vite removed the source module tag on Windows, it left a `\r\r\n` sequence after the root element. Normalizing only CRLF left an extra carriage return in the approved shell. The validator now maps one or more carriage returns immediately followed by LF to one LF before checking the reviewed shell. A carriage return inside a line still fails. The two inline script hashes are checked independently against their original bytes.

Both the normal Windows build and an isolated build from LF-only source on Windows passed the production security gate. The isolated build used installed Windows dependencies. A clean Linux install and build remain required in protected Preview.

### Dependency reassessment · 24 December 2026 UTC

At 19:22 UTC, `npm audit --package-lock-only --ignore-scripts --json --registry=https://registry.npmjs.org/` again reported 26 affected entries (eight high, 18 moderate, zero critical or low). All nine advisory IDs and affected entries were unchanged. npm revised some jsdom remediation suggestions. No versions changed. The release build matched the JS previously inspected with Rolldown's module inventory. None of the affected packages appeared among its 41 packages. Tooling and future imports still need review.

The three application dependency paths have no identified current browser use. React Router's server rendering and streamed data paths are absent from the static frontend. Recharts brings in es-toolkit, with no identified use of its template compiler. Zod also runs in the Hooks lint toolchain, which processes repository inputs. Before Production, remove unused direct dependencies or test compatible updates to React Router and es-toolkit. Plan Zod 4 separately. If any finding remains, require explicit, time-limited acceptance with an owner and review date.

Jest, Babel coverage tooling and jsdom process repository-controlled patterns and markup. Untrusted test inputs could consume resources or defeat intended matching. Keep test jobs isolated from secrets and prefer supported parent upgrades for glob, minimatch and parse5. Avoid forced overrides and Jest downgrades. The earlier local deferral grants no Production acceptance.

| Path | Recorded advisory URLs |
| --- | --- |
| Test tooling, glob | [GHSA-3g3m-2fjr-6pw4](https://github.com/advisories/GHSA-3g3m-2fjr-6pw4), [GHSA-qxr8-q827-836c](https://github.com/advisories/GHSA-qxr8-q827-836c) |
| Test tooling, minimatch | [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249), [GHSA-c859-jr93-m5j4](https://github.com/advisories/GHSA-c859-jr93-m5j4) |
| jsdom, parse5 | [GHSA-wp8c-jm64-5g84](https://github.com/advisories/GHSA-wp8c-jm64-5g84) |
| React Router | [GHSA-2rq8-3rm6-2w8f](https://github.com/advisories/GHSA-2rq8-3rm6-2w8f), [GHSA-qhgm-jj2j-75wj](https://github.com/advisories/GHSA-qhgm-jj2j-75wj) |
| es-toolkit | [GHSA-mc5p-3gj7-h877](https://github.com/advisories/GHSA-mc5p-3gj7-h877) |
| Zod | [GHSA-mrhx-c7xc-m3w5](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5) |

### Local dependency hardening · 25 December 2026 UTC

The published Preview covers `0e66f9f`. The following results apply to the local lockfile. The same read-only npm command as above started at 04:53:56 and 04:55:05 UTC. Both runs reached the official Bulk Advisory service and exited 1 for findings.

| Audit | Critical | High | Moderate | Low | Affected packages | Advisory IDs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Before | 0 | 8 | 18 | 0 | 26 | 9 |
| After | 0 | 5 | 18 | 0 | 23 | 6 |

We found no direct use of React Router, Recharts or Zod in application code, reusable components, schemas, tests, scripts or configuration. Removing `react-router-dom` and `recharts` eliminated both Router advisories and the es-toolkit advisory listed above. The lockfile, clean install and audit agree. Only `react-router-dom`, `react-router` and `es-toolkit` left the affected package list. No findings were added. Removing the direct Zod declaration left its existing lint dependency in place. npm pruned 43 lockfile entries and changed no retained version.

All remaining affected paths are development dependencies. The six IDs in the glob, minimatch, parse5 and Zod rows above still apply.

| Context | Remaining concern | Follow-up requiring compatibility review |
| --- | --- | --- |
| Hooks lint during builds | Zod 3.25.76 may exhaust memory reporting errors for oversized collections. The plugin imports `zod/v4`. | Both lint consumers allow Zod 4. Review a move to 4.6.6 or later separately and repeat strict lint and build checks. |
| Babel Jest → Istanbul → test-exclude | glob 10.5.0 can continue walking after cancellation. | 13.0.7 fixes cancellation but has the ignore-pattern issue below. Wait for coverage tooling supporting a release with both fixes. |
| Jest reporters, configuration and runtime | glob 13.0.7 can expand excessive ignore patterns. | Check discovery and coverage with parents supporting 14.0.6 or later. |
| Both glob paths and test-exclude | minimatch 9.0.9 and 10.2.6 can amplify complex patterns and misinterpret escaped literals. | 11.0.1 addresses amplification and 11.0.8 covers both. Verify literal selection and exclusions through supported parents. |
| Jest DOM environment | jsdom 26.1.0 and its types retain parse5 7.3.0. Malformed surrogate pairs can throw during parsing. | Require environment support for 8.1.1 or later. Retest module loading, DOM parsing and React Testing Library before changing the CommonJS path. |

Keep lint configuration, patterns and fixtures reviewed. Run untrusted changes without secrets in isolated jobs with resource limits. The release owner must resolve these findings or explicitly accept the limited exposure before Production. Proposed expiry is 15 January 2027, or earlier if inputs, dependencies or bundle exposure change. Repeat the audit and parent compatibility review by expiry.

On Windows with Node 24.20.0 and npm 11.19.0, `npm ci --ignore-scripts --no-audit`, `npm ls --all`, zero-warning lint, four lint checks, production build and CSP validation passed. All 322 Jest tests, 163 mocked Edge cases (including 33 policy cases) and nine integrated fake-provider workflows matched the previous test identities and passed. The install warned about deprecated whatwg-encoding and both glob versions. Jest repeated eight existing React act warnings.

The single JS chunk, CSS, HTML and favicon matched the validated Windows build byte for byte. None of the findings appeared in the 41-package JS inventory. Backend and recording paths were unchanged, so the prior mocked backend and ten owner-operated desktop microphone checks still apply. Repeat protected Preview checks on any new head.

## Zod maintenance · 29 December 2026

[N2 shipped on 29 December](https://github.com/tymepas/WriteWise_Project/pull/11) with Zod 3.25.76 in the Production build. The separate local maintenance candidate updated only that transitive package to 4.6.7 within both lint consumers' supported ranges. Five of the six reviewed advisory IDs still applied to the candidate. See [the security review](../SECURITY.md#n2-and-local-maintenance--29-december-2026).

Fresh local validation on 29 December 2026 used isolated Linux containers with Node 24.20.0 and npm 11.19.0. Strict lint, four lint regressions, the build and security-header checks passed. The JavaScript, CSS, HTML and favicon matched the N2 hashes. All 326 Jest tests, 191 mocked Edge tests and nine integrated scripted-provider workflows passed. Independent technical review concluded that day with **APPROVE WITH NONBLOCKING FOLLOW-UPS**. Protected Preview validation, a separate security decision and owner release approval were pending at assessment.

## Manual microphone checklist

The owner reported all ten desktop checks passed on the local synthetic preview, with screenshot evidence. The owner accepted the change to ninety-five chairs and 14 March, retained “is like on”, edited the transcript and inserted it while preserving existing destination text. These results cover desktop capture and review with predetermined transcripts. Recognition accuracy, physical mobile devices and Firefox and Safari microphones remain unverified. N2 was open during these Phase 19 checks. The 29 December N2 Production check opened and cancelled the first-use notice without recording. The owner’s manual microphone checks have not been repeated with N2. See [Smart Dictation](SMART_DICTATION.md#tests).

To repeat the check on Windows, start PowerShell at the repository root.

```powershell
Set-Location frontend
npm run build
npm run preview:mock
```

1. Check that the terminal announces mock responses at http://127.0.0.1:4180. Open http://127.0.0.1:4180/?mock-dictation=multiple and filter the browser's Network panel for `/api/dictation/transcribe`. Use only non-sensitive test speech. Keep the server on loopback with no LAN access or tunnels.
2. In Writing Studio, use the microphone by **Your text**. Start recording and deny permission. Check the guidance and unchanged text. Allow the microphone in site permissions and reload if prompted.
3. Record briefly and cancel. Confirm the microphone indicator clears, the field stays unchanged and no upload appears. Record again and click **Stop recording** once. Verify microphone release and zero uploads. Verify that focus moves to the “Recording ready” status and that holding Enter or Space does not start transcription. Move to **Transcribe** for the deliberate activation in step 4.
4. Click **Transcribe** deliberately. Expect one local POST and a synthetic transcript. The preview discards audio and cannot measure recognition quality. Before editing, choose **Clean up transcript** and **Cleaned version**. Accept the date correction, reject the filler change and decide the number separately. Verify the decisions, edit the text, review any required confirmations and select **Use transcript**.
5. Repeat insertion for **Additional context**, then for **What you want to say** in Conversation Studio. Use **Load example** and **Generate response** in the mock preview to reveal **Refinement instruction**. Insert there and confirm it does not auto-apply. The received-message field must have no Dictation button and remain untouched by insertion.
6. Confirm release after closing the dialog. Stop the preview with Ctrl+C. Android USB setup, physical iPhone checks and Production testing each require separate authorization.

## Release and rollback

### Protected Preview checklist

Obtain separate publication and protected Preview approval before running these steps.

- Confirm Preview access protection, the intended commit and actual Node runtime in the build log. Prefer Node 24. Check a clean Linux `npm ci`, strict lint, build and filenames with case-sensitive paths.
- Verify HTML, JS, CSS, favicon and Google Fonts delivery. Compare the fully loaded font layout with fallback rendering, including both studios, narrow screens and the Dictation dialog.
- Check both inline hashes against emitted bytes, all six HTTP response headers, early theme initialization, same-origin requests and the absence of unexpected script or connection permissions.
- Check the Python function imports, packaging exclusions and `/api/*` rewrite. Confirm unknown API paths do not return application HTML.
- Confirm no provider credentials or real usage-store settings reach Preview, build assets, logs or browser variables. Use approved health and feature-status GETs only. Verify unavailable features are hidden and no workflow is sent to a provider.
- Reaudit the exact candidate, record the owner's disposition of outstanding findings and confirm rollback readiness. Obtain separate authorization for merge and Production deployment. Any live provider test requires its own approval.

For rollback, redeploy the previously verified release under release authorization or revert the migration as a unit in a reviewed change. Restore the matching lockfile, HTML pipeline, CSP and scripts together. Rebuild from a clean install. No backend schema migration is required.
