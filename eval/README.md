# Evaluating Dadipedia

Does the selected clip actually contain the answer? Run the offline benchmark from the repository root. It calls `answer_question` with the recipe, transcript chunks and `asker=None`. No credentials, browser, cloud clients or video are needed for this benchmark.

## Reproduce on Windows

Use Python 3.10 and Node 24 as tested. Skip installation if you already have the isolated environment and locked frontend dependencies.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
npm.cmd ci --prefix frontend --no-audit --no-fund
```

```powershell
$env:MOCK_MODE = 'true'
$env:AWS_EC2_METADATA_DISABLED = 'true'
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m pytest backend eval -q
.\.venv\Scripts\python.exe -m eval.run_eval
node --test frontend/tests/playback.test.js
$env:VITE_USE_MOCK = '1'
npm.cmd run build --prefix frontend
```

Open `eval/out/offline/report.md`. The adjacent `predictions.csv` contains questions, acceptable answer hints, answers, methods, expected intervals, observed times and failure reasons. `report.json` includes all rows, hashes, Git HEAD, Python and Pydantic versions, UTC time, tolerance and usage. HEAD alone cannot distinguish uncommitted changes. Compare the `find_moment` hashes. Generated reports, private media and captures under `eval/out/` and `eval/private/` stay local. Use distinct `--out` directories to retain runs.

To repeat the comparison without switching branches, extract the old backend into the ignored virtual environment. The current scorer and fixtures evaluate both versions.

```powershell
git archive --format=zip --output=.venv\dadipedia-base.zip 67b4ae2 backend
Expand-Archive -LiteralPath .venv\dadipedia-base.zip -DestinationPath .venv\dadipedia-base -Force
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, '.venv/dadipedia-base'); from eval.run_eval import main; main()" --out eval/out/baseline
.\.venv\Scripts\python.exe -m eval.run_eval --out eval/out/offline
```

## Measured offline results

The [24 cases](halwa.json) use the handwritten [recipe](../samples/recipe_demo.json) and [transcript](../samples/transcript_demo.json). Cases q01–q10 preserve the [original question table](../samples/test_questions.md). The other 14 probe quantity labels, timing, readiness, spelling, English, Devanagari and refusals. The labels are derived from these fixtures. No real video or independent human grading was available.

| Metric | 67b4ae2 | Updated |
|---|---:|---:|
| Correct step, original questions | 9/10 | 9/10 |
| Correct step, all answerable questions | 13/19 | 13/19 |
| Full speech interval covered | 11/18 | 13/18 |
| Right step but missed interval | 2/13 | 0/13 |
| Mean absolute evidence start error, 13 timestamps | 3.577 s | 0.338 s |
| Unsupported questions answered | 2/5 | 2/5 |
| Refusal precision | 3/8 | 3/8 |
| Refusal recall | 3/5 | 3/5 |
| Cross-language agreement | 3/12 | 3/12 |
| Local QA median / p95, 24 calls | 1.30 / 2.17 ms | 1.44 / 2.28 ms |

For q01 and q09, step 3 starts at 41 s. The old clip ended at 53 s. The cue at 55.1–57.8 s now falls inside 54.1–60.1 s. Chunk selection uses question terms, the step quote and sensory cues. Readiness questions give extra weight to phrases such as “jab tak”. A valid model chunk takes priority. The backend supplies the lead-in once. The player uses that start and clamps playback to loaded media duration.

Remaining misses include q10 (dish readiness), five false refusals in English or Hindi and two unsupported storage answers. The Roman-script keyword fallback has limited multilingual coverage. The app uses speech timing and recipe text. It cannot verify silent visual actions.

### Scoring and scope

- Step accuracy counts false refusals as misses. For evidence coverage the whole annotated interval must fit inside the returned grounded clip. Count wrong clips separately among correct, timed step predictions. q10 has a recipe cue without a matching spoken interval. A vague amount's interval locates the phrase, not proof of an estimated quantity.
- Timestamp error compares `evidence_time` with the annotated speech start on returned timestamps only. Missing timestamps count against coverage. Refusal precision divides correct refusals by all refusals. Recall divides them by unanswerable cases. Unsupported answers are grounded responses to unanswerable questions.
- Multilingual agreement compares all cross-language pairs with the same group. Two refusals agree even when both are mistaken. Acceptable answers support manual review. No text matching or self-reported grounding establishes factual correctness.
- Segmentation uses one-to-one ordered matching of internal step starts within `--tolerance 3` seconds, excluding the first start and media end. Precision and recall use predicted and reference boundary counts. F1 is twice the matches divided by their combined count. Temporal IoU is intersection over union by step number, averaging across the larger step count with unmatched steps worth zero.
- Missing reference steps, human correctness, human hallucinations and zero-denominator scores are reported as unavailable. Human review should check each factual claim against the source, distinguish later replies and estimates, and record unsupported claims separately. The runner does not infer human grades.
- Latency is wall time around local QA, excluding fixture loading and reports. The p95 uses nearest rank. Small runs vary by machine. Replay and live modes leave latency unavailable to avoid mixing cached, deterministic and network paths.

Regression tests require at least 9/10 original steps, 13/19 overall steps, 13/18 covered intervals, zero correct-step clip misses and mean timestamp error at most 1 s on this fixture. Proposed independent-video targets are boundary F1 ≥0.80, mean IoU ≥0.70, coverage ≥85% and refusal recall ≥90%. These targets remain unverified.

## Add an authorised recording

Use [gajar halwa](templates/gajar-halwa.json), [masala chai](templates/masala-chai.json) or [poha](templates/poha.json). Templates deliberately fail validation until completed. Keep each recording in its own private directory.

```powershell
New-Item -ItemType Directory -Force eval\private\chai
Copy-Item eval\templates\masala-chai.json eval\private\chai\labels.json
```

1. Place the owned or licensed file beside the labels. Confirm permission for the proposed processing. Set `rights` to `owned` or `licensed`, record provenance, reviewer and permission basis, and enter actual duration in seconds.
2. Supply a saved predicted `recipe.json` in the application's Recipe format and `transcript.json` in Transcribe batch format with word timestamps. Remove signed URLs and private identifiers. Paths are relative to the labels. The evaluator hashes local media and reads the supplied outputs. It does not transcribe or upload the file.
3. Independently watch the recording. Annotate ordered, non-overlapping `reference_steps` in seconds. Keep independent labels separate from predictions. Use one-based ordinals. Omit reference steps when segmentation is unlabelled.
4. Replace the example question as needed. Give each case a unique ID, language, optional equivalence group, answerability and nonempty acceptable answers. For answerable cases specify the target step and, where supported, a speech interval. For unanswerable cases remove `step` and `evidence`. Keep held-out videos separate from tuning data.

```powershell
.\.venv\Scripts\python.exe -m eval.run_eval --dataset eval/private/chai/labels.json --out eval/out/chai
.\.venv\Scripts\python.exe -c "from eval.dataset import Dataset; import json; print(json.dumps(Dataset.model_json_schema(), indent=2))"
```

## Optional Bedrock QA and offline replay

Live evaluation requires team approval of spending, content use, profile and model permissions. Credits remain unconfirmed. The following example **can incur charges**. It sends preprocessed text only through the existing QA prompt and AskDraft interface using Strands, profile `dadipedia`, region `ap-south-1`, model `apac.amazon.nova-pro-v1:0` and temperature 0. No infrastructure, media upload, Transcribe jobs or database writes are needed.

```powershell
# Only after approval
.\.venv\Scripts\python.exe -m eval.run_eval --live eval/private/captures --approve-bedrock-spend --limit 3 --max-requests 3 --out eval/out/pilot
```

`--limit` selects the first N cases. A run allows 1–10 Bedrock sends (default 3), one per uncached model question, 64,000 request bytes per send, 384 output tokens per call and zero retries. Extra agent turns are blocked. Transcripts are limited to 180 s in live mode. Real recordings also require `ffprobe` on PATH for local duration verification. Missing tools or mismatched durations stop the run. Request limits are per invocation, not a dollar cap. Usage includes attempts, cache hits and reported token counts when available. Reuse the same capture directory after any failure.

After a successful capture, replay the same subset without network access.

```powershell
.\.venv\Scripts\python.exe -m eval.run_eval --replay eval/private/captures --limit 3 --out eval/out/replay
```

The cache key covers model settings, input hashes, system prompt and question prompt. The dataset hash normalises Git's CRLF checkout line endings to LF so the same annotations can be replayed on Windows. The recipe, transcript and video hashes still use their original bytes. Only use trusted, genuine saved outputs. The runner validates structure and matching keys but cannot authenticate provenance. Missing entries or failed calls stop evaluation. No genuine captures are bundled. Amount lookups remain deterministic in every mode. Replay also recognises the exact pre-merge QA prompt used by the completed pilot, with the same question, model and input hashes. Such hits are counted as `legacy_prompt_hits` in the report's usage metadata and evaluate the historical model outputs. Live mode requires the current prompt's cache key.

The app accepts authorised local MP4 files (up to 300 MB and five minutes in the browser). YouTube links are unsupported. For the bounded live evaluator use clips up to three minutes. See [local QA and real-video readiness](../docs/qa-report.md) for the test results and the approved-workflow commands for exporting a recipe and transcript.

### Completed independent-subtitle pilot

The approved Fruit Salad source proved digitally silent despite containing an audio track. [Its ten subtitle annotations](fruit-salad.json) are preserved, and no AWS work was performed on that video. The authorised replacement was the public-domain U.S. Air Force Tuna Salad Dip recording with actual spoken English and independently published captions. [Tuna Salad labels](tuna-salad.json) deliberately omit model-derived expected step IDs. The schema supports subtitle references without segmentation labels, records full containment and overlap separately, and retains unavailable denominators.

One upload succeeded, one Transcribe job completed (configuration B), one Bedrock recipe extraction succeeded, and ten genuine QA evaluations completed. The results are checked in as [sanitised live JSON/CSV](results/tuna-salad/live/report.json) and [deterministic comparison](results/tuna-salad/deterministic/report.json). Reference-rule matching yielded 10/10 matches (including one refusal), full containment 7/9 and mean overlap 87.8%. Independent human visual grading remains unperformed. Use the [live evaluation report](../docs/live-evaluation.md) for source rights, limitations, cost and exact reproduction. Run `python -m eval.pilot_review` on the saved local pilot artifacts to regenerate the reports without a new model call. The launcher has an explicit approval gate, media-silence check, bounded send counts, persistent checkpoint and read-only/cached-question replay for the demo.

### Completed post-merge live QA

The updated prompt was evaluated through ten fresh Bedrock calls against the same verified stored recipe and transcript, without creating new resources or repeating extraction. The original reference rules matched 8/10 answers, with two quantity responses ungraded for the omitted can/tin detail. Retrieval, refusal and multilingual step-agreement scores remained unchanged. Estimated model cost was $0.015512. See the [comparison](../docs/live-evaluation.md#post-merge-live-qa-comparison) and [fresh report](results/tuna-salad/post-merge/report.md). The authorised runner guards the $0.10 estimated budget and refuses a second run in the same capture directory. Reproduce completed reports locally with `python -m eval.post_merge --publish-saved`; replay the updated prompt using `--replay eval/private/tuna-salad/post-merge/captures`. Both commands use saved outputs and incur zero inference requests.

## Independent local mock checks

In one PowerShell terminal run the API mock.

```powershell
$env:MOCK_MODE = 'true'
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/health` and `/docs`. This mock returns step 4 for all questions and placeholder upload URLs.

In a separate terminal run the standalone browser mock.

```powershell
$env:VITE_USE_MOCK = '1'
npm.cmd run dev --prefix frontend -- --host localhost
```

At `http://localhost:5173` select a local MP4. The browser fixture has five steps and differs from the six-step evaluation recipe. Use a file longer than 52 seconds. Play step 1, seek to 35 s and verify step 2 highlights. Click step 2, check it starts at 28.5 s and stops at 52 s, then replay it. This checks player behaviour independently of recording content.
