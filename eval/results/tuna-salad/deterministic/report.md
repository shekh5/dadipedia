# Dadipedia offline evaluation

Independent published Wikimedia English captions, revision 1246171884, https://commons.wikimedia.org/wiki/TimedText:Get_Fit_Meal_Prep_-_Tuna_Salad_Dip_Recipe_(1014252).webm.en.srt. Public-domain U.S. Air Force video by Airman 1st Class Reese Page (DVIDS 1014252), approved substitute after the Fruit Salad original was verified silent. Captions with invalid or zero-length timings are excluded; reference answers and intervals are defined before ASR/model output. Step IDs deliberately unlabelled.

HEAD `67b4ae22e70a561ce01970aa1fb2f005f80b3dec` | 10 cases | +/-3.0 s boundary tolerance

Scores are retrieval and refusal proxies. Human correctness and hallucinations are ungraded.
Latency measures the recorded QA path; see report.json for hashes, usage and versions.

| Metric | Hits / n or sample size | Value |
|---|---:|---:|
| step_accuracy | 0/0 | unavailable |
| interval_coverage | 2/9 | 0.2222 |
| correct_step_wrong_clip | 0/0 | unavailable |
| mean_absolute_timestamp_error_s | 8 | 7.3385 |
| median_absolute_timestamp_error_s | 8 | 8.4890 |
| mean_reference_interval_overlap | 9 | 0.3182 |
| unsupported_answer_rate | 1/1 | 1.0000 |
| refusal_precision | 0/1 | 0.0000 |
| refusal_recall | 0/1 | 0.0000 |
| multilingual_agreement | 1/2 | 0.5000 |
| median_latency_ms | 10 | 1.2849 |
| p95_latency_ms | 10 | 1.6307 |
| human_answer_correctness | 0/0 | unavailable |
| human_hallucination_rate | 0/0 | unavailable |
| boundary_precision | 0/0 | unavailable |
| boundary_recall | 0/0 | unavailable |
| boundary_f1 | 0/0 | unavailable |
| mean_step_iou | 0 | unavailable |
| reference_rule_correctness | 1/3 | 0.3333 |
| reference_graded_fraction | 3/10 | 0.3000 |

| Case | Language | Expected | Returned | Method | Clip (s) | Failures |
|---|---|---|---|---|---|---|
| q01 | en | unlabelled | 1 | keyword | 11.81–21.97 | missed_interval |
| q02 | en | unlabelled | 1 | keyword | 11.81–21.97 | missed_interval |
| q03 | en | unlabelled | 1 | keyword | 11.81–21.97 | missed_interval |
| q04 | en | unlabelled | 3 | keyword | 28.76–34.95 | missed_interval |
| q05 | en | unlabelled | 3 | keyword | 28.76–34.95 |  |
| q06 | en | unlabelled | 4 | keyword | 37.4–43.4 | missed_interval |
| q07 | en | unlabelled | 4 | keyword | 37.4–43.4 |  |
| q08 | hi-Latn | unlabelled | 1 | keyword | 11.81–21.97 | missed_interval |
| q09 | hi | unlabelled | refuse | refused | — | false_refusal, missed_interval, no_timestamp |
| q10 | en | refuse | 1 | keyword | 11.81–21.97 | unsupported_answer |
