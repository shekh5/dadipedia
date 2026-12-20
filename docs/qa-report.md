# Dadipedia local QA — 20 December 2026

## Final post-merge verification

The merged feature branch passed **206 Python tests** (including regressions for the cost guard and incomplete post-merge replay), **8 Node unit tests**, and the API-connected production build. The earlier merge verification passed 52 full and 21 focused Chromium checks. No production frontend or backend code changed during the fresh live-evaluation pass, so the prior browser results remain applicable. The 24-case offline benchmark reproduced all non-latency metrics, and replay of the ten new model captures reproduced every answer, evidence timestamp and clip with zero AWS requests or legacy-prompt cache hits.

The final authorised AWS run reused the stored Tuna Salad Dip recipe and verified the same transcript and QA inputs. Ten fresh Bedrock sends incurred an estimated $0.015512 in model charges ($0.020512 including a conservative read reserve), with zero uploads, transcriptions or extraction calls. Reference-rule matches changed from 10/10 to 8/10, with two answers ungraded for the omitted can/tin detail. Evidence containment, overlap, timestamp error, refusal and multilingual step agreement remained identical. See the [genuine post-merge comparison](live-evaluation.md#post-merge-live-qa-comparison) for details and limitations. Physical microphone/device checks, independent human grading and fresh extraction quality remain outstanding. The earlier local QA record below is preserved as historical context.

## Earlier frontend QA

Branch: feature/evals-and-frontend. Git HEAD: 67b4ae2. The working tree also contains the previously implemented evaluation and timestamp changes. This QA pass preserves that work.

## Results

| Verification | Result |
|---|---|
| Existing Python backend and evaluation tests, plus new evaluator checks | **186 passed**, 1 dependency deprecation warning |
| Node playback and serving-size tests | **7 passed** |
| Main Chromium browser suite | **52 passed, 0 failed** |
| Focused supplemental Chromium suite | **14 passed, 0 failed** |
| Production builds (standalone mock and API-connected) | PASS, both modes built successfully |
| JS console warnings/errors and uncaught exceptions | 0 across both passing browser runs |
| Network failures | 9 intentional HTTP failures (404/500/503) and 10 canceled requests during the main run; none in the supplemental run |
| Video/audio HTTP upload bytes | Passed against the local API double |
| Additional AWS expenditure | **$0** |

The main suite was run after the playback, upload, voice and layout fixes. The supplemental suite was run after adding the empty-step guard, with both builds regenerated. The synthetic video decoding check runs in both suites. Chrome's DevTools Protocol supplied browser automation using installed Chromium, without installing another browser framework. The test server served both production builds locally on an ephemeral loopback port. It closed the server and browser and removed its isolated browser profile. Zero QA browser processes remained.

The first usable browser baseline produced 24 passing and 12 failing scenarios. Several failures cascaded from the upload errors, so that count is not a measure of independent bugs. The next expanded run passed 38 of 40 checks. The final suites passed every executed check. Logs are linked below.

## Coverage matrix

PASS means the named behaviour passed in Chromium or the existing offline Python integration tests. MOCKED indicates that the browser workflow passed with controlled responses. PARTIAL indicates the remaining limitations described in the observation column. BLOCKED requires approved resources or real data. NOT TESTED identifies deliberate gaps.

| Area | Browser interaction / expected result | Actual observation | Status |
|---|---|---|---|
| Library navigation | Open home, select card, use back link and browser history, follow new recipe CTA | Correct pages rendered; back/forward restored route | PASS |
| Library loading and search | Delay GET, search four cards, search nonexistent title | Loading text, filtered result and no-match message | MOCKED |
| Empty/error library | Return empty list or HTTP 503 | Empty CTA and error displayed | MOCKED |
| Recipe routing | Unknown ID, refresh, ready recipe with empty steps, failed status | Error or empty-step recovery shown; mock refresh clears media and restored original questions | PASS / MOCKED |
| Upload validation | Empty/whitespace title, missing file, .txt, synthetic 301 MB file-size metadata, corrupt MP4, 301 s video | Native required validation and explicit errors; no successful navigation | PASS |
| Upload cancellation | Select valid file, start, cancel, wait, retry | Returned to editable form and did not navigate after cancellation | PASS |
| Local upload | Select generated 185 s MP4 | Progress shown, metadata decoded, five demo steps rendered; demo clearly labelled | MOCKED |
| API-connected upload | Send valid MP4 with custom title, inject PUT failure, retry, wait for processing | Error displayed, exact file bytes and video/mp4 verified, processing stages shown, custom title retained | MOCKED |
| Native real-mode pipeline | Existing Python integration test creates recipe, signs MP4 upload, starts Transcribe, reads transcript, saves recipe, asks QA | Dependency-injected fake AWS and drafter exercise pipeline and response contract | MOCKED |
| Video decoding and playback | Decode timestamp MP4; use HTMLMediaElement play, pause, mute and seek; click step 2 | 185 s, 320×180 frames; start near 28.5s, stopped at 52s | PASS |
| Manual seek / quick clicks / replay | Seek 35s, then click steps rapidly and replay | Step 2 highlighted on seek; latest click wins; replay starts | PASS |
| Short or missing video | Load 60s clip, select step extending beyond duration, select inaccessible step; simulate missing video | Playback stops at media end; out-of-range and load errors displayed; replay available | PASS / MOCKED |
| Autoplay failure | Reject play promise once, retry | Error persists following asynchronous seek, retry plays | PASS (injected rejection) |
| Responsive sticky player | Scroll step 2 into view at 390/768/1280/1920 px | No horizontal overflow or step obstruction in tested positions; mobile player scrolls normally | PASS |
| Suggestions / typed questions | Click all suggestions, submit Hinglish, English, Devanagari, quantity, timing, long and unusual text, whitespace | UI accepted nonempty text and disabled whitespace; answers displayed, unrelated question refused | MOCKED |
| Model request errors / loading | Delay API response, inject 503, return evidence, refusal and later reply | Input disabled while awaiting, error visible, evidence replay works, refusal and later reply expose no playback link | MOCKED |
| Serving-size badges | Change factors, verify 2×/½ quantities, missing labels and fractional values | Correct amount strings and fractional scaling; labels retained | PASS |
| Language | Choose Hindi in mock, translate via controlled API and inject translation error | Mock indicates text unchanged; API translated title displayed; failure remains visible | MOCKED |
| QA microphone | Chrome fake microphone record/stop, simulated denial, WebM unavailable | Voice response and denial/format messages displayed; API double received nonempty audio/webm | MOCKED |
| Hands-free/read aloud | Inject recognised next/stop commands and speech synthesis callback; simulate recognition denial | Step/stop commanded, speech invoked, denial preserved; switch restored on exit | MOCKED |
| Dadi follow-up | Copy text, inspect WhatsApp href, navigate to Dadi page, submit typed or voice answer, return | Copy/link match; saved mock reply and non-video quantity evidence; fake device voice reply works; API double accepts voice | MOCKED |
| Clipboard denied | Reject writeText | Error remains visible | MOCKED |
| Recorder lifecycle | Start QA and Dadi recording, leave routes | Fake microphone tracks all ended | PASS (fake device) |
| Timers | Start, cancel, expire, extend, dismiss; play readiness clip | Fast demo timer alerts and controls work, readiness clip begins near 42s | MOCKED |
| Responsive and accessibility | Inspect screenshots at four widths, Tab to switch and file input, check visible focus | One/two/three-column library layout, clear control labels, small switch, spaced badges, no horizontal overflow | PASS for tested checks |
| Real microphone / speaker / assistive technology | Physical kitchen audio and OS permission prompt, native mobile player controls, screen reader | Chrome used fake device and speech doubles; physical device and assistive-tech behaviour remain unverified | NOT TESTED |
| Native persistence and cross-device share | Open deployed URL from another device or refresh after real processing | Mock is in-memory; API persistence logic covered by fake storage tests | PARTIAL |
| YouTube URL ingestion | Paste direct link | No URL input, route, downloader or ingestion implementation exists | BLOCKED (unsupported feature) |
| Live AWS model or ASR quality | Process independent authorised video and ask questions | No paid service requests in this pass; no independent videos or genuine model captures supplied | BLOCKED |

The browser suite drives actual DOM form inputs, clicks, route changes and media elements. Native file-dialog selection is represented by a File/DataTransfer object containing generated MP4 bytes. Size-limit testing changes reported File.size instead of allocating hundreds of megabytes. Keyboard checks send actual Tab key events through CDP. Native video controls are exercised through browser media methods. External speech, clipboard and AWS-facing APIs use the noted doubles. The test suite checks input/response handling and timing. It cannot establish model correctness from scripted responses.

## Confirmed issues, changes and regression evidence

| Severity | Reproduction and root cause | Fix and verification |
|---|---|---|
| High | Select .txt or corrupt MP4 and click Upload. File type and media metadata were unchecked. | Validate extension/MIME, decodable video metadata, actual duration and size before creating recipe. Invalid, corrupt, oversized and 301 s fixtures refused; validated 185 s and 60 s fixtures succeed. |
| High | Enter whitespace title and submit. Native required accepted nonempty whitespace. | Trim and require a nonblank title. Whitespace and native empty validity checks pass. API custom title retained. |
| High | Leave recording page before recorder stops. Original recorders had independent timeouts and no route cleanup. | Shared WebM recorder, permission request state, track cleanup and abort on unmount. Both QA and Dadi tracks end in supplemental tests. |
| High | A browser supports MP4 audio but not WebM. Client could upload MP4 bytes under signed WebM content type. | Check WebM support before recording and require matching content type at upload. Unsupported-format and fake WebM HTTP upload cases pass. Type fallback is offered in UI. |
| High | Simulate rejected play() immediately after seeking. Async seeked cleared the displayed error. | Preserve programmatic seek target until seek completes. Rejected autoplay displays error and replay recovers in real Chromium; regression unit test passes. |
| Medium | Select a short clip then click later steps. Duration could exceed media. | Prior clamping verified with actual 60 s video. Unreachable windows now show an error; thumbnail generator skips out-of-range points and clears stale thumbnails. |
| Medium | When a mock Dadi quantity reply is added, subsequent mock QA could cite original footage. | Later amount reply carries text evidence with null evidence time. Mock follow-up test verifies 2 chammach and no evidence replay; API later-reply test also passes. |
| Medium | Translation error appeared briefly then vanished. Resetting lang cleared error. | Preserve error while restoring original language; clear on next selection. Controlled translation failure remains visible. |
| Medium | Navigate to unknown mock recipe. getRecipe ignored requested ID. | Validate ID and stop retrying 404. Invalid mock and API routes display errors. Ready recipe with no steps shows recovery message. |
| Medium | Pause upload or change route while loading. Upload had no abort mechanism. | Pass AbortSignal through request and XHR; local mock cancellation does not replace its blob URL; show Cancel before processing dispatch. Mock cancellation plus API PUT failure/retry pass. Processing dispatched to AWS may continue if the user leaves; server cancellation is out of scope. |
| Medium | Double 1/8 tsp or halve it. Numbers around slash were scaled independently and small quantities could round to zero. | Parse fractions as a single quantity. Unit and browser fractional multiplier tests pass. |
| Medium | Denied hands-free recogniser's end event changed state to off; copy denial was unhandled. | Keep denied state and render clipboard failure. Both injected failure checks pass. |
| Medium | Read-aloud checkbox inherited text-field padding and flex rules (91.9×48 px at initial check). File chooser was hidden with display:none. | Compact labelled switch, visible focus and keyboard-accessible file picker. Tab checks pass; mobile and desktop screenshots show proper alignment. |
| Medium | Sticky player used up to 42vh; empty player also stuck; scrolling could obscure step controls. | Cap sticky video to min(34vh, 320px), use normal flow on small/short displays, reserve scroll padding on larger ones. Four viewport obstruction checks pass. |
| Low | Badge label and phrase were adjacent flex text; long answers could overflow. | Explicit label/text spans and spacing, wrapping and accessible labels. Screenshots and viewport checks pass. |
| Low | Mock empty player offered only configuration instructions; library search had no no-match feedback. | Select Video action, explicit demo copy and no-match text. Supplemental navigation and search tests pass. |
| Medium (evaluation) | A clip outside media bounds or a later text-only citation could still score covered. | Coverage requires valid playable window and video evidence. New scoring regression verifies both exclusions; original 24-case comparison stays unchanged. |

## Screenshot and raw test evidence

All files were generated locally from synthetic media, fixture recipes and API doubles. The artifact directory is ignored by Git, so it is reproducible with the commands below.

| Size | Recipe with timestamp video | Recipe library (four sample cards) |
|---|---|---|
| Mobile 390 × 844 | [Recipe](qa-artifacts/final/recipe-390.png) | [Library](qa-artifacts/final/api-library-390.png) |
| Tablet 768 × 1024 | [Recipe](qa-artifacts/final/recipe-768.png) | [Library](qa-artifacts/final/api-library-768.png) |
| Laptop 1280 × 800 | [Recipe](qa-artifacts/final/recipe-1280.png) | [Library](qa-artifacts/final/api-library-1280.png) |
| Desktop 1920 × 1080 | [Recipe](qa-artifacts/final/recipe-1920.png) | [Library](qa-artifacts/final/api-library-1920.png) |

- [Initial mobile checkbox and empty player](qa-artifacts/initial/recipe-390.png), [updated empty player](qa-artifacts/final/empty-video.png), [upload form](qa-artifacts/final/upload-mobile.png).
- [Mobile step badges](qa-artifacts/final/steps-390.png), [desktop sticky player and step controls](qa-artifacts/final/steps-1280.png).
- [Initial browser results](qa-artifacts/initial/browser-results.json), [52-check passing run](qa-artifacts/final/browser-results.json), [14-check supplemental run](qa-artifacts/extended/browser-results.json).
- [Generated timestamp MP4](qa-artifacts/final/synthetic.mp4). This is a 185-second, 1-frame-per-second all-keyframe synthetic recording. It exists solely for playback QA.

## Evaluation verification

Both the archived 67b4ae2 backend and current retrieval logic were scored against the same fixtures and scorer SHA-256 hashes. Only the retrieval implementation hash differs. Results match the previous run, with normal local latency variation.

| Metric | Baseline | Current |
|---|---:|---:|
| Step accuracy (19 answerable cases) | 13/19 (68.4%) | 13/19 (68.4%) |
| Full evidence coverage (18 timed cases) | 11/18 (61.1%) | 13/18 (72.2%) |
| Correct step / missed interval (13 correctly retrieved timed steps) | 2/13 | 0/13 |
| Mean absolute timestamp error (13 returned timestamps) | 3.577s | 0.338s |
| Unsupported answers (5 unanswerable cases) | 2/5 | 2/5 |
| Refusal precision | 3/8 | 3/8 |
| Refusal recall | 3/5 | 3/5 |
| Cross-language agreement (12 pairs) | 3/12 | 3/12 |
| Local median / p95 latency (24 calls) | 2.41 / 3.71 ms | 1.60 / 3.24 ms |
| Human correctness, hallucinations, segmentation boundary F1 and mean IoU | Unavailable | Unavailable |

The two cue misses in the baseline were q01 and q09. Their old clip ended at 53.0s, before the spoken cue at 55.1–57.8s. The current clip covers 54.1–60.1s, and the explicit regression test detects the original failure. Tests also verify per-row CSV/JSON equality, exact Markdown rendering, denominators, unavailable metric values, chronological boundary matching, invalid annotations and incomplete/filled template schema validation. The live evaluator tests intercept calls and test replay, cache misses, opt-in, duration, payload and send limits without AWS. No genuine model response was captured during this QA.

The remaining failures are instructive:

- q10 ("Halwa ready kaise pata chalega?") has no matching spoken interval and the fallback can rank an unrelated preparation step first.
- q14, q15, q16, q17 and q19 yield false refusals. Roman-script Hinglish keys strip non-ASCII characters, so Devanagari loses content. English terms such as milk/carrot lack semantic mappings to doodh/gajar.
- q20 and q22 ask about refrigeration/freezing. The keyword fallback treats dish-name overlap as sufficient grounding and returns a step despite missing storage evidence.

These belong to broader backend retrieval and grounding work. They are recorded rather than tuning the benchmark with recipe-specific mappings. No live Bedrock accuracy is implied.

Reports: [baseline](../eval/out/qa-baseline/report.md), [current](../eval/out/qa-final/report.md), [current predictions](../eval/out/qa-final/predictions.csv), [current JSON](../eval/out/qa-final/report.json). See [evaluation methodology](../eval/README.md).

## Exact reproduction commands (Windows PowerShell)

Run from the repository root with the existing .venv and frontend/node_modules. If setting up elsewhere, create an isolated Python 3.10 environment, install backend/requirements.txt and use npm ci --prefix frontend. Node 24 and installed Google Chrome were used. Set QA_CHROME to the full Chromium executable path if the standard Chrome/Edge path is unavailable. The browser script uses WebCodecs AVC encoding and requires Chrome/Edge support for that codec.

```powershell
Set-Location "C:\Users\Prans\Desktop\dadipedia"
$env:MOCK_MODE = "true"
$env:AWS_EC2_METADATA_DISABLED = "true"
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m pytest backend eval -q
node --test frontend/tests/*.test.js
.\.venv\Scripts\python.exe -m eval.run_eval --out eval/out/qa-final
```

```powershell
$env:VITE_USE_MOCK = "1"
npm.cmd run build --prefix frontend -- --outDir ../.venv/qa-mock --emptyOutDir
$env:VITE_USE_MOCK = "0"
$env:VITE_API_URL = "/qa-api"
npm.cmd run build --prefix frontend -- --outDir ../.venv/qa-api --emptyOutDir

$env:QA_EXTENDED = "0"
$env:QA_OUT = "docs/qa-artifacts/final"
node frontend/tests/qa-browser.mjs

$env:QA_EXTENDED = "1"
$env:QA_OUT = "docs/qa-artifacts/extended"
node frontend/tests/qa-browser.mjs
```

The driver starts and stops its local server/browser itself. The exit status is nonzero on failed checks. To reproduce the original scorer comparison without switching branches:

```powershell
git archive --format=zip --output=.venv\dadipedia-base.zip 67b4ae2 backend
Expand-Archive -LiteralPath .venv\dadipedia-base.zip -DestinationPath .venv\dadipedia-base -Force
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, '.venv/dadipedia-base'); from eval.run_eval import main; main()" --out eval/out/qa-baseline
```

Ordinary interactive standalone mock startup (separate terminal):

```powershell
$env:VITE_API_URL = "http://localhost:8000"
$env:VITE_USE_MOCK = "1"
npm.cmd run dev --prefix frontend -- --host localhost
```

Open http://localhost:5173 and optionally choose the generated synthetic.mp4. Backend mock API, in another terminal:

```powershell
$env:MOCK_MODE = "true"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

The independent frontend mock uses its five-step fixture, while backend mock uses the six-step fixture and fixed step-4 answer. Both are suitable for interface checks.

## Authorised real-video and live-model readiness

Existing API contracts accept a recipe title, optional cook note, and a presigned S3 PUT of a local MP4. The code has no cooking-video source restriction beyond the supported upload format and browser checks. The uploaded video is sent to Amazon Transcribe, followed by transcript and recipe processing. The Python fake-AWS integration test and local browser HTTP double verify the workflow contract and uploaded bytes, respectively. The actual S3 transfer, codecs, ASR quality, Bedrock permissions and deployed persistence remain to be verified with approved resources.

YouTube URLs are unsupported. Use an owned or appropriately licensed local MP4, obtained with authorisation. For a bounded live pilot, use one short recording up to 180 seconds and complete an annotation template from eval/templates. The AWS credit award remains unconfirmed. The following commands are for **future team-approved** testing only, since actual uploads, transcription and model inference can incur charges.

Terminal 1, after confirming resources and authorisation:

```powershell
$env:AWS_PROFILE = "dadipedia"
$env:AWS_REGION = "ap-south-1"
$env:BEDROCK_MODEL_ID = "apac.amazon.nova-pro-v1:0"
$env:S3_BUCKET = Read-Host "Approved existing team bucket name"
$env:DDB_TABLE = "andaaz_recipes"
$env:TRANSCRIBE_CONFIG = "A"
$env:MOCK_MODE = "false"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
$env:VITE_API_URL = "http://localhost:8000"
$env:VITE_USE_MOCK = "0"
npm.cmd run dev --prefix frontend -- --host localhost
```

Choose the authorised local file in the app, wait for ready, and note the recipe ID from the route. Save the private recipe and raw transcript for evaluation in a third terminal. Use the same approved bucket name. Copy the local recording into the private folder and fill the template with independently reviewed labels before executing the evaluator.

```powershell
New-Item -ItemType Directory -Force eval\private\chai
Copy-Item eval\templates\masala-chai.json eval\private\chai\labels.json
$recipeId = Read-Host "Ready recipe ID"
$approvedBucket = Read-Host "Approved existing team bucket name"
$capturedRecipe = Invoke-RestMethod "http://127.0.0.1:8000/recipes/$recipeId"
$capturedRecipe.video_url = $null
[System.IO.File]::WriteAllText(
  (Join-Path (Get-Location) "eval/private/chai/recipe.json"),
  ($capturedRecipe | ConvertTo-Json -Depth 50),
  [System.Text.UTF8Encoding]::new($false)
)
aws s3 cp "s3://$approvedBucket/$($capturedRecipe.transcript_key)" eval/private/chai/transcript.json --profile dadipedia --region ap-south-1
```

Place the recording at eval/private/chai/masala-chai.mp4. Complete labels.json using the real duration, rights, step boundaries, answerability and evidence intervals. Install an approved ffprobe executable on PATH for live local duration verification (ffprobe was absent during this QA). The first evaluator command is offline. The second expressly opts into up to three Bedrock sends on preprocessed text, with no additional media upload or transcription and no retries.

```powershell
.\.venv\Scripts\python.exe -m eval.run_eval --dataset eval/private/chai/labels.json --out eval/out/chai
.\.venv\Scripts\python.exe -m eval.run_eval --dataset eval/private/chai/labels.json --live eval/private/chai/captures --approve-bedrock-spend --max-requests 3 --limit 3 --out eval/out/chai-live
.\.venv\Scripts\python.exe -m eval.run_eval --dataset eval/private/chai/labels.json --replay eval/private/chai/captures --limit 3 --out eval/out/chai-replay
```

The model runner caps each send to 64 KB and output to 384 tokens. It reports requests, cache hits and reported token usage. The request cap does not guarantee a specific dollar amount. Actual AWS account access, credit balance, permissions and pricing must be checked by the team before the pilot.

## Remaining work and integration readiness

The local frontend regressions and offline evaluation are ready for review. The following need external validation or coordination:

- Broader multilingual fallback and unsupported storage/evidence handling belong with the backend lead. Current benchmark limitations remain visible.
- The actual cloud upload/processing/translation/voice flows need one authorised funded pilot. Backend time limits, media lifecycle configuration, public endpoint security and access isolation are infrastructure/backend concerns.
- Browser mock media, follow-up answers and timers are session-local. Timers reset on navigation/refresh. A real-value mock language model is deliberately absent.
- WebM voice recording is supported in compatible browsers; MP4-only recording devices must use typed input. Physical microphones, real browser speech services, OS permission dialogs and speaker volume need a short manual device check. Native mobile control gestures, actual clipboard/share integrations, and screen-reader announcements also need device confirmation.
- Upload duration and size checks are client-side; upload cancellation before processing prevents the local continuation, while server-side cleanup and post-dispatch cancellation require backend coordination.
- The real API can return estimated timestamps from speech; silent actions and visual readiness are outside transcript-based understanding. Independent ground truth and paid model calls remain pending.

Recommended minimum manual acceptance after approval: use a real owned Hinglish recording, confirm one successful complete AWS upload and processing flow, ask one readiness/timing question and replay it; on a real phone verify the mic prompt, audible reply and native player gestures; open a Dadi share link from a second authorised device. The automated suites cover repeated UI checks.

Files changed in this QA pass:
- Frontend: src/api.js, components/UploadPage.jsx, RecipePage.jsx, LibraryPage.jsx, CookMode.jsx, DadiPage.jsx, AskBox.jsx, ui.jsx, hooks.js, playback.js, scale.js, speech.js and styles.css.
- Browser/Node regressions: frontend/tests/qa-browser.mjs, media-fixture.mjs, playback.test.js and scale.test.js.
- Evaluation: eval/metrics.py, test_eval.py. Previous evaluation runner, fixtures, live support and backend clip changes remain on the branch.
- Documentation: README.md, eval/README.md, docs/qa-report.md, docs/qa-artifacts/.gitignore.

Suggested commit: fix(frontend): verify user journeys and harden upload playback and voice controls

Suggested PR (target develop): "Local Chromium QA and Dadipedia reliability refinements". Includes offline browser coverage, responsive screenshots, targeted upload/playback/microphone/translation fixes and evaluation verification. 186 Python tests, 7 Node tests and 66 successful browser checks across two runs. No paid AWS calls. Review by frontend and backend owners before integration.
