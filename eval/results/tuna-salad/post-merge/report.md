# Dadipedia live evaluation

Independent published Wikimedia English captions, revision 1246171884, https://commons.wikimedia.org/wiki/TimedText:Get_Fit_Meal_Prep_-_Tuna_Salad_Dip_Recipe_(1014252).webm.en.srt. Public-domain U.S. Air Force video by Airman 1st Class Reese Page (DVIDS 1014252), approved substitute after the Fruit Salad original was verified silent. Captions with invalid or zero-length timings are excluded; reference answers and intervals are defined before ASR/model output. Step IDs deliberately unlabelled.

HEAD `671848ab2e0570ca6db1203ec63611c98028d4c8` | 10 cases | +/-3 s boundary tolerance

Scores are retrieval and refusal proxies. Human correctness and hallucinations are ungraded.
Latency measures the recorded QA path; see report.json for hashes, usage and versions.

| Metric | Hits / n or sample size | Value |
|---|---:|---:|
| step_accuracy | 0/0 | unavailable |
| interval_coverage | 7/9 | 0.7778 |
| correct_step_wrong_clip | 0/0 | unavailable |
| mean_absolute_timestamp_error_s | 9 | 2.8486 |
| median_absolute_timestamp_error_s | 9 | 2.6950 |
| mean_reference_interval_overlap | 9 | 0.8775 |
| unsupported_answer_rate | 0/1 | 0.0000 |
| refusal_precision | 1/1 | 1.0000 |
| refusal_recall | 1/1 | 1.0000 |
| multilingual_agreement | 2/2 | 1.0000 |
| median_latency_ms | 10 | 1013.0176 |
| p95_latency_ms | 10 | 3039.4951 |
| human_answer_correctness | 0/0 | unavailable |
| human_hallucination_rate | 0/0 | unavailable |
| boundary_precision | 0/0 | unavailable |
| boundary_recall | 0/0 | unavailable |
| boundary_f1 | 0/0 | unavailable |
| mean_step_iou | 0 | unavailable |
| reference_rule_correctness | 8/8 | 1.0000 |
| reference_graded_fraction | 8/10 | 0.8000 |

| Case | Language | Expected | Returned | Method | Clip (s) | Failures |
|---|---|---|---|---|---|---|
| q01 | en | unlabelled | 2 | llm | 21.07–29.35 |  |
| q02 | en | unlabelled | 2 | llm | 21.07–29.35 |  |
| q03 | en | unlabelled | 2 | llm | 21.07–29.35 |  |
| q04 | en | unlabelled | 2 | llm | 21.07–29.35 | missed_interval |
| q05 | en | unlabelled | 3 | llm | 28.76–34.95 |  |
| q06 | en | unlabelled | 3 | llm | 28.76–34.95 | missed_interval |
| q07 | en | unlabelled | 4 | llm | 37.4–43.4 |  |
| q08 | hi-Latn | unlabelled | 2 | llm | 21.07–29.35 |  |
| q09 | hi | unlabelled | 3 | llm | 28.76–34.95 |  |
| q10 | en | refuse | refuse | refused | — |  |

## Reference-rule review and cost

8/10 cases matched the unchanged reference rules; 2/10 cases remain ungraded. See the earlier [live pilot](../live/report.md). The comparison is on the same stored recipe and transcript. No extraction was repeated.

| Question | Reference grade | Answer |
|---|---|---|
| q01 | ungraded | 5 ounce tuna ka use karo |
| q02 | correct | Tuna ko drain karo |
| q03 | correct | Greek yoghurt |
| q04 | correct | mayo, Dijon mustard, lemon juice |
| q05 | correct | Red onion aur cucumber |
| q06 | correct | Garlic powder, salt, aur pepper. |
| q07 | correct | Crackers, bell peppers, carrots, ya pita chips |
| q08 | ungraded | 5 ounce tuna, Dadi ne bataya |
| q09 | correct | Red onion aur cucumber |
| q10 | correct | Ye video mein nahi hai. Dadi se poochho, maine Ask Dadi list mein jod diya. |

Ten fresh Bedrock sends, zero retries and zero cache hits. Estimated AI cost $0.015512; with the $0.005 read reserve, the estimate is $0.020512. No new uploads or Transcribe jobs. Actual billing and credits remain unverified.
