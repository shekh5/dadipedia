# Dadipedia — authorised real-video evaluation

**20 December 2026 • feature/evals-and-frontend • HEAD 67b4ae2 (with local changes)**

A previously unseen narrated cooking video was uploaded through Dadipedia's presigned PUT workflow, transcribed once, processed by the existing Strands/Bedrock recipe extraction, and saved to the existing DynamoDB table. The ten reference questions were evaluated against that persisted recipe and genuine transcript. The account owner authorised retention of the recipe and up to $1 estimated spend. The team's $200 credit award and remaining balance were not confirmed.

**Retained recipe:** Tuna Salad Dip — Live Evaluation, `r_0ec5d396`. Local route `http://localhost:5173/#/r/r_0ec5d396`.

## Media acquisition and reference provenance

| | Requested source | Approved substitute used in AWS pilot |
|---|---|---|
| Title | Fruit Salad / Ambrosia Salad | Get Fit Meal Prep - Tuna Salad Dip Recipe |
| Creator | CamachoY | U.S. Air Force video by Airman 1st Class Reese Page |
| Source | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Fruit_Salad.webmhd.webm) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Get_Fit_Meal_Prep_-_Tuna_Salad_Dip_Recipe_(1014252).webm), [DVIDS original](https://www.dvidshub.net/video/1014252/get-fit-meal-prep-tuna-salad-dip-recipe) |
| Rights | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Public domain as identified by DVIDS, subject to [DVIDS copyright guidance](https://www.dvidshub.net/about/copyright). Credit the creator and do not imply endorsement. |
| Independent English captions | [Published SRT](https://commons.wikimedia.org/wiki/TimedText:Fruit_Salad.webmhd.webm.en.srt) | [Published SRT, revision 1246171884](https://commons.wikimedia.org/w/index.php?title=TimedText:Get_Fit_Meal_Prep_-_Tuna_Salad_Dip_Recipe_(1014252).webm.en.srt&oldid=1246171884) |
| Local original | 29,905,496 bytes, VP8/Vorbis, declared 122.20 s | 19,334,694 bytes, AV1/Opus, approximately 60 s |
| Converted MP4 | 25,269,634 bytes, H.264/AAC, 121.22 s | 23,497,884 bytes, H.264/AAC, 60.06 s, 1920×1080 |
| Original audio check | **1,939,540 decoded 16 kHz mono samples, all exactly zero** | 950,626 of 960,661 decoded samples nonzero, RMS 0.113735 |
| Converted audio check | Silent, mean/peak -91 dBFS | Mean -21.5 dBFS, peak -8.4 dBFS; actual narration transcribed |
| Outcome | No upload or paid inference. Ten verified subtitle annotations retained. | Genuine AWS processing, evaluation and browser playback completed. |

The original file's silence made speech-to-text impossible. The user explicitly approved a different narrated, appropriately licensed video. Both source files and their captions were downloaded directly from Wikimedia, with no YouTube extraction or synthetic narration. The substitute has authentic English speech and independently published captions. FFmpeg decoded and locally transcoded the original video and audio to H.264/AAC without splicing, changing content or injecting speech. Metadata contains attribution. The requested original remains CC BY-SA 3.0, including redistributed converted media.

Source hashes (SHA-256):

| File | SHA-256 |
|---|---|
| Fruit Salad original | `0d1f7170eb3a1e2969c519857cde30a5c594009cf8f4e0fdb7d3e5450dc4d7f2` |
| Converted Fruit Salad | `5e3d81c458366afd25e22fcbf24207f7edb5e0ff8dac39e94176749912e6dcfe` |
| Tuna Salad original | `fb693965d83624f3d4eed9de7f3fe67214d3781f9a7da1ceaa552e913d269961` |
| Converted Tuna Salad | `a468e0e71095d5b3d14cc162c09dc16f51bf8d9ae7e8b900f8006d95a656ba36` |

The [Fruit Salad reference dataset](../eval/fruit-salad.json) contains all ten requested cases and exact published intervals. The [Tuna Salad reference dataset](../eval/tuna-salad.json) contains ten new procedure, ingredient, quantity, language-variant and unsupported-question cases. Labels were set before any ASR/model output, using published captions. One reversed-time caption and a zero-length cue in the substitute were excluded. No independently numbered cooking-step labels or human visual grades exist, so step accuracy, segmentation metrics and human answer/hallucination scores remain unavailable. The two equivalent groups test tuna amount and vegetables in English and Hindi/Hinglish.

## Processing and resource verification

- Named `dadipedia` AWS profile authenticated in `ap-south-1`. The launcher explicitly selects that profile, parses only nonsecret .env configuration and disables subsequent dotenv credential injection. Existing bucket region/ownership, DynamoDB ACTIVE, Bedrock inference profile ACTIVE and Hindi vocabulary READY were verified. No credentials or signed URLs appear in reports. All four bucket-level public-access-block settings were verified true; no policies were changed.
- One pilot recipe record created through FastAPI. Initial presigned PUT connection failed before an object was present. Recovered the **same recipe ID** and retried using the Windows trust store. Successful upload was 23,497,884 bytes. No duplicate video or recipe was created. One Transcribe batch job was started using existing config B (multi-language hi-IN/en-IN with ready Hindi vocabulary). American English speech was decoded using the supported Indian-English option.
- Amazon Transcribe reported COMPLETED with job creation-to-completion duration **16.612 s**. The stored model draft was written approximately **27.813 s** after Transcribe job creation (local clock compared to AWS job timestamp). Exact HTTP request-to-ready time is unavailable because a local polling connection closed; subsequent read confirmed the same recipe ready in DynamoDB.
- Strands called `apac.amazon.nova-pro-v1:0` at temperature 0.2 once for extraction (1,996 input / 330 output tokens), generating four recipe steps. The app analysed transcript words and chunks and retained timestamps. No frame-based AI understanding was attempted.
- Ten questions went through the existing `answer_question` function on the persisted recipe/transcript, using the same Bedrock profile, temperature 0 and actual Strands structured output. All ten made one physical model send each with zero retries. Nine produced LLM-grounded answers; one produced a model-driven refusal. The capture cache preserves genuine structured outputs. The browser subsequently replayed a captured supported question and refusal through the actual API and persisted the question in Ask Dadi, with zero further model requests.
- User-controlled approval and payload/output caps constrained this experiment. No new infrastructure was created and the private recipe/media are retained for the demo.

## Measured results

The live report contains genuine model output. The deterministic comparison runs the same processed transcript and recipe with no asker. The earlier 24-case benchmark is on a different handwritten halwa fixture and should be presented separately.

The following original-pilot results and processing records are retained for comparison with the [post-merge live QA](#post-merge-live-qa-comparison).

| Metric | Live (Tuna Salad) | Deterministic (same Tuna Salad) |
|---|---:|---:|
| Reference-rule matches | **10/10 graded** (9 answerable + 1 refusal) | 1/3 graded; 2 incorrect, 7 ungraded |
| Grounded responses | 9/10 | 9/10 (including an unsupported question) |
| Full evidence interval containment | **7/9 (77.8%)** | 2/9 (22.2%) |
| Mean fraction of reference interval overlapped | **87.8%** | 31.8% |
| Mean / median absolute timestamp error | **2.849 / 2.695 s**, n=9 | 7.339 / 8.489 s, n=8 |
| Correct refusal on storage question | **1/1** | 0/1 |
| Cross-language step agreement | **2/2** | 1/2 |
| Median / p95 observed QA latency | 1.11 / 2.94 s | 1.28 / 1.63 ms |
| Reference step-ID or boundary metrics | Unavailable | Unavailable |
| Human-verified answer correctness / hallucinations | Ungraded | Ungraded |

Reference-rule matching checks all required ingredient/quantity/action concepts against explicit synonym rules in `eval/pilot_review.py`. Refusals on answerable cases and unsupported answers without uncertainty are incorrect; unmatched answerable claims are explicitly ungraded for review. All ten live answers matched the relevant subtitle reference under these rules. No human reviewer or extra LLM judge was used. The one storage question is insufficient to establish general hallucination safety. The same two multilingual pairs matched their expected reference concepts and step selections in live mode. There is no statistical significance claim.

Evidence coverage requires the entire independent subtitle interval to lie in a grounded, playable clip. Temporal overlap is intersection length divided by reference interval length (0 for refusal or invalid window). Timestamp error is absolute deviation between `evidence_time` and reference cue start, over returned valid timestamps. Latency measures each QA function call including actual model response, not network/video playback or upload time.

### Individual genuine responses

Each answerable row was grounded (method `llm`) with valid playable clip bounds. Q10 was `refused` with no displayed clip. Every row matched its reference rule; the two incomplete clips are Q04 and Q06.

| ID / language | Reference | Actual answer | Reference interval (s) | Returned clip (s) | Full coverage / overlap | Error (s) | Latency (ms) |
|---|---|---|---|---|---|---:|---:|
| Q01 EN | One 5-ounce tuna can | 5 ounce can of tuna | 23.843–26.010 | 21.07–29.35 | yes / 100% | 1.773 | 2945 |
| Q02 EN | Drain tuna | Tuna ko drain karo | 26.010–28.177 | 21.07–29.35 | yes / 100% | 3.940 | 1203 |
| Q03 EN | Greek yogurt | Greek yoghurt | 26.010–28.177 | 21.07–29.35 | yes / 100% | 3.940 | 1100 |
| Q04 EN | Light mayo, Dijon, lemon juice | Light mayo, Dijon mustard, lemon juice | 28.177–32.455 | 21.07–29.35 | **no / 27.4%** | 6.107 | 1819 |
| Q05 EN | Red onion and cucumber | Red onion aur cucumber | 32.455–34.343 | 28.76–34.95 | yes / 100% | 2.695 | 1084 |
| Q06 EN | Garlic powder, salt, pepper | Garlic powder, salt, aur pepper. | 32.455–36.455 | 28.76–34.95 | **no / 62.4%** | 2.695 | 963 |
| Q07 EN | Crackers, bell peppers, carrots or pita chips | Crackers, bell peppers, carrots, pita chips | 38.419–43.090 | 37.40–43.40 | yes / 100% | 0.019 | 1175 |
| Q08 Hinglish | One 5-ounce tuna can | 5 ounce can of tuna | 23.843–26.010 | 21.07–29.35 | yes / 100% | 1.773 | 1121 |
| Q09 Hindi | Red onion and cucumber | Red onion aur cucumber dalni hain. | 32.455–34.343 | 28.76–34.95 | yes / 100% | 2.695 | 953 |
| Q10 EN | Storage unspecified | Ye video mein nahi hai. Dadi se poochho, maine Ask Dadi list mein jod diya. | — | — | n/a, correct refusal | — | 1069 |

Q04 spans a subsequent transcript chunk beyond the returned clip end; Q06's full published seasoning cue also extends beyond the returned window. These are concrete examples where the answer is correct while the evidence clip is incomplete. The application's English quantity flag extractor returned zero flags; Bedrock still retrieved the explicit tuna amount correctly. The generated first-step timer also reflects the stated overall five-minute lunch time, so it should not be demonstrated as a tuna-draining timer. Generic halwa suggestions remain visible on the recipe page; use the pilot's actual typed questions. These model/recipe-generalisation limitations remain recorded during feature freeze, without recipe-specific tuning.

Sanitised actual results including row-level tokens, evidence excerpts, grading reasons and exact metrics:

- [Live JSON](../eval/results/tuna-salad/live/report.json) · [Live CSV](../eval/results/tuna-salad/live/predictions.csv) · [Live Markdown](../eval/results/tuna-salad/live/report.md)
- [Deterministic JSON](../eval/results/tuna-salad/deterministic/report.json) · [Deterministic CSV](../eval/results/tuna-salad/deterministic/predictions.csv) · [Deterministic Markdown](../eval/results/tuna-salad/deterministic/report.md)

### Earlier offline benchmark (separate 24-case handwritten halwa fixture)

| Metric | Baseline 67b4ae2 | Current |
|---|---:|---:|
| Step accuracy | 13/19 | 13/19 |
| Evidence containment | 11/18 (61.1%) | 13/18 (72.2%) |
| Correct step / wrong clip | 2/13 | 0/13 |
| Mean timestamp error | 3.577 s | 0.338 s |

The prior values reproduce with the expanded scorer. See [offline reproduction](../eval/out/final-offline/report.md) and [QA report](qa-report.md). The real pilot's captions and timings are a different dataset, so its results are a new measurement.

## Browser verification of actual persisted recipe

The production build was served locally with `VITE_USE_MOCK=0`. Existing port 8000 and an IPv6 localhost:5173 listener were left intact. The isolated browser run used real replay API port 8001 and an IPv4-only server mapped to localhost:5173. All **7 targeted Chromium checks passed**:

1. Real health response (`mock_mode=false`), no mock badge, actual library card and recipe retrieved.
2. Four generated steps rendered and actual S3 MP4 decoded (60.06 s, 1920 px width).
3. Clicked step 2, automatically paused at **29.35 s** (exact expected endpoint).
4. Submitted Q05, replayed the actual model answer and started its clip near 28.77 s.
5. Evidence button sought to the captured evidence time and paused at its intended end.
6. Captured Q10 refusal displayed no video citation/replay; Ask Dadi question persisted through the real API.
7. Browser reload retrieved the same saved recipe, video and follow-up question.

JavaScript console errors/warnings and unexpected network errors: zero. Browser intercepted five unrelated library-video requests before they could reach S3, allowing only the pilot's own private media. Observed successful pilot media responses: 10; CDP observed 21,511,189 encoded bytes received (not a billing meter). Replay used genuine cached model drafts and the normal Q&A application logic. It did not invoke Bedrock or transcription. Local test servers and isolated Chromium were stopped after verification.

Safe local screenshot evidence (generated artifacts stay Git-ignored):

- [Persisted recipe](qa-artifacts/live-pilot/real-recipe.png) and [generated steps with actual video](qa-artifacts/live-pilot/generated-steps.png).
- [Genuine grounded answer and evidence clip](qa-artifacts/live-pilot/grounded-answer.png).
- [Genuine refusal without a video citation](qa-artifacts/live-pilot/refused-answer.png).
- [Actual aggregate metrics](qa-artifacts/live-pilot/evaluation-results.png) and [browser check results](qa-artifacts/live-pilot/browser-results.json).

## Actual metered usage and estimated spend

| Operation | Observed | Estimate USD |
|---|---:|---:|
| S3 upload | 1 successful PUT, 1 pre-transfer connection failure, 23,497,884 bytes retained | request/storage charges small; retained storage ongoing |
| Batch Transcribe | 1 job, 60.06 media seconds | $0.006006 at $0.0001/s |
| Nova Pro extraction | 1 request, 1,996 input / 330 output tokens | $0.00312 |
| Nova Pro QA | 10 requests, 12,022 input / 939 output tokens | $0.01483 |
| Total metered AI | 1 transcription + 11 physical model requests, 14,018 input / 1,269 output tokens | **$0.023954** |
| Browser verification | 0 additional model/ASR requests; observed ~21.5 MB target media transfer | ~$0.0033 using conservative $0.15/GB transfer assumption |

Mumbai standard unit rates verified against the public [Transcribe price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/transcribe/current/ap-south-1/index.json) and [Bedrock price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/current/ap-south-1/index.json). Nova Pro input $0.00094 and output $0.00376 per 1K tokens. Allowing $0.01 for small unmetered S3/DynamoDB request usage and $0.03/GB-month as a conservative storage assumption gives an approximate total below **$0.04** for this pilot plus about $0.0007 per month for retained media. These are estimates, including approximate observed transfer. Actual billing, credits, taxes, exact S3/DynamoDB request charges and free transfer allowances have not been confirmed. No new infrastructure or other audio/video processing was performed.

## Windows PowerShell reproduction

The local .venv and frontend dependencies are already installed. The optional pinned `imageio-ffmpeg==0.6.0` wheel was installed into .venv solely to verify and convert local media. For fresh setup follow [eval/README.md](../eval/README.md), plus the pinned optional tool if a local FFmpeg encoder is needed.

Repeat offline metrics, retrieve the existing saved result, and generate sanitised reports from the captures. These commands require no additional AWS usage or model call when the local pilot artifacts are available.

```powershell
Set-Location "C:\Users\Prans\Desktop\dadipedia"
$env:MOCK_MODE = "true"
$env:AWS_EC2_METADATA_DISABLED = "true"
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m eval.run_eval --out eval/out/final-offline
.\.venv\Scripts\python.exe -m eval.run_eval --dataset eval/tuna-salad.json --replay eval/private/tuna-salad/captures --out eval/out/tuna-replay
.\.venv\Scripts\python.exe -m eval.pilot_review
```

The report generation uses the saved actual QA latencies. The optional replay command reports latency unavailable rather than presenting cache latency as live-model latency.

For the demo, use the approved existing real resources and captured answers. See [demo recording script](demo-script.md). The replay launcher checks the actual AWS profile and configured storage via application clients. It serves the actual library and fresh presigned S3 video URLs, uses the cached genuine structured outputs for the ten questions and rejects other mutating or paid requests. It never starts the upload or processing again. It requires the local ignored `eval/private/tuna-salad/` artifacts, plus the authorised .env and credentials. Team reviewers elsewhere can use the checked-in sanitised report and dataset without those private files.

The one-pilot command was `python -m eval.pilot --approved-one-pilot`; the one authorised same-recipe upload recovery was `--resume-upload`. The script refuses to re-run after saved responses exist. Do not remove the checkpoint or submit a new paid run for final verification.

### GitHub review preparation

No production backend/frontend logic was changed in this final pilot pass. All earlier functionality/evaluation modifications remain on the feature branch. Added evaluation-only source, subtitle dataset support, deterministic/reference scoring, pilot launcher, review/test code and browser verification, with sanitised reports and docs.

```powershell
git --no-optional-locks status --short --branch
git -c core.whitespace=cr-at-eol diff --check
git diff --stat
git diff --cached --name-only
git check-ignore .env .aws/ .venv/ frontend/node_modules/ eval/private/ docs/qa-artifacts/live-pilot/browser-results.json
git ls-files .env .aws/ .venv/ frontend/node_modules/ eval/private/
# Read-only preview of modified and untracked paths.
git ls-files --modified --others --exclude-standard -- README.md backend frontend eval docs
```

The last `git ls-files` command should produce no output for private/credential paths. Includes tracked subtitle annotations and sanitised reports and excludes videos, raw AWS captures, screenshots, temporary logs, credentials, environments and build output.

**Suggested commit:** `feat(eval): validate one real AWS recipe and publish subtitle-based results`

**Suggested PR to develop:** Dadipedia frontend reliability and reproducible live evaluation. Includes prior offline evaluations and frontend improvements plus a public-domain one-video AWS pilot with ten independent subtitle-based reference questions, seven full evidence intervals, one correct refusal, cached replay, private S3/DynamoDB persistence, and targeted real-mode browser checks. Separate the offline fixture score from the genuine pilot in the description. Team owners review the complete feature branch before merging.

### Final verification

| Check | Result |
|---|---|
| Python backend and evaluation suite | **196 passed**, one existing FastAPI/OpenTelemetry deprecation warning |
| Node frontend unit/playback suite | **7 passed** |
| Targeted real-mode Chromium | **7 passed**, zero unexpected console/network errors |
| Prior comprehensive mock/controlled browser QA | 66 previously passed; no production application changes in this pilot pass |
| Frontend production build | Passed with real API configuration |
| Offline halwa benchmark | Reproduced 13/19 step accuracy and 13/18 evidence containment |
| Genuine model capture replay | 10 cache hits, zero AWS requests; clip coverage, timestamp and refusal metrics reproduced |
| Git hygiene | Branch retained, no staged changes, no secret-pattern hits or unexpected file types, private inputs and generated artifacts ignored |

The initial staging-preview dry-run was blocked by the managed read-only .git directory. The read-only git ls-files preview above provides the same intended file inventory without an index lock. Existing user-owned listeners on ports 8000 and IPv6 5173 were left untouched. The pilot server and browser were stopped.

**Readiness:** real recipe retained, model evaluation and targeted browser verification complete; GitHub integration, teammate review and demo recording remain owner-controlled.

## Post-merge live QA comparison

**20 December 2026 • feature/evals-and-frontend • HEAD `671848a`, incoming `e813cc7`, staged merge.** The final merged QA code sent all ten original questions freshly through Strands and Nova Pro (`apac.amazon.nova-pro-v1:0`, Mumbai, temperature 0, maximum 384 output tokens). The named AWS profile authenticated, the existing inference profile was active, the retained DynamoDB recipe was ready, the existing S3 video's size matched, and the downloaded transcript, cooking steps, flags, prompt inputs and local pilot hashes matched the original experiment. The evaluator read the retained inputs once and used the same application `answer_question` path as the prior evaluation. Latency is measured in that function, including genuine inference. Results contain no private storage identifiers or presigned URLs.

| Metric | Original live QA | Post-merge fresh QA |
|---|---:|---:|
| Reference-rule matches (all cases) | 10/10 | 8/10 (2 ungraded) |
| Grounded responses | 9/10 | 9/10 |
| Full evidence interval coverage | 7/9 (77.8%) | 7/9 (77.8%) |
| Mean reference overlap | 87.8% | 87.8% |
| Mean / median absolute timestamp error | 2.849 / 2.695 s | 2.849 / 2.695 s |
| Correct unsupported-question refusal | 1/1 | 1/1 |
| Multilingual step agreement | 2/2 | 2/2 |
| Median / p95 QA latency | 1.110 / 2.945 s | 1.013 / 3.039 s |
| Bedrock QA input / output tokens | 12,022 / 939 | 12,722 / 945 |
| Bedrock QA estimated cost | $0.014831 | $0.015512 |

**Observed regression.** Q01 and Q08 return five ounces of tuna but omit the can/tin detail required by the existing reference rules. Those answers match the quantity and are ungraded under the original strict rules. Eight matched among eight graded, with grading coverage of 8/10. Q04 still matches its rule but drops the earlier “light” qualifier for mayonnaise. These wording changes are present in the fresh model drafts before the app's response formatting. Q04 and Q06 still have incomplete evidence intervals, as in the original pilot. Cross-language step agreement remains 2/2 even though the quantity pair loses its container detail. Human correctness, hallucination rate and independently labelled step boundaries remain unavailable. The prompt and grading rules were preserved for a fair comparison; this single small run cannot establish statistical significance or causality. The extraction prompt and code are unchanged by this merge, and no fresh extraction was performed.

**Expenditure.** Ten physical Bedrock sends, zero cache hits, zero retries, zero uploads, zero transcriptions and zero extraction requests. At the same [Mumbai standard on-demand rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/current/ap-south-1/index.json), the measured token cost is $0.015512. Reserving $0.005 for the small read-only AWS checks gives an estimated total of $0.020512, within the authorised $0.10. No infrastructure or paid billing queries were created. Credits and the actual invoice remain unconfirmed. The previous pilot expense remains separately documented above.

The [fresh JSON](../eval/results/tuna-salad/post-merge/report.json), [CSV](../eval/results/tuna-salad/post-merge/predictions.csv) and [readable report](../eval/results/tuna-salad/post-merge/report.md) are retained alongside the untouched [original live results](../eval/results/tuna-salad/live/report.json). The fresh-run command was `python -m eval.post_merge --approve-10-qa-under-10-cents`, which refuses to restart when a run directory exists. For offline reproduction from the local genuine captures, use the commands below. Replay latency is unavailable and should be described separately from the saved live latencies.

```powershell
.\.venv\Scripts\python.exe -m eval.post_merge --publish-saved
.\.venv\Scripts\python.exe -m eval.run_eval --dataset eval/tuna-salad.json --replay eval/private/tuna-salad/post-merge/captures --out eval/out/post-merge-replay
```

For the demo, the new `--post-merge` option on `eval.pilot --serve-replay` uses the ten freshly captured responses, with the existing real recipe and media. The original replay option remains available.
