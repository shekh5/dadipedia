# Dadipedia demo recording plan (2 minutes 45 seconds)

Use the existing recipe and genuine responses captured in the post-merge live QA run. This avoids charging for duplicate video processing or model inference. The real pilot uses publicly released footage credited to U.S. Air Force Airman 1st Class Reese Page, DVIDS 1014252. Mention the source in the recording or an on-screen caption, without implying endorsement.

## Before recording

1. Confirm the existing approved AWS configuration and `dadipedia` profile are available locally. The private pilot cache and video in `eval/private/tuna-salad/` are already prepared on this laptop.
2. Close only your own earlier local development processes if they occupy the desired ports. To keep any existing backend intact, start the real replay backend on 8001.
3. Start the frontend in API mode. Use the actual local route, which retrieves the saved DynamoDB recipe and signs private S3 playback. The ten QA responses are genuine captured model outputs replayed through the existing retrieval path.
4. Pre-open the [post-merge comparison](live-evaluation.md#post-merge-live-qa-comparison) and [offline results](../eval/out/final-offline/report.md). Keep terminal credentials, presigned URLs, AWS account details, private family recipes and raw logs outside the screen recording.

Terminal 1:

```powershell
Set-Location "C:\Users\Prans\Desktop\dadipedia"
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m eval.pilot --serve-replay --post-merge --port 8001
```

Terminal 2 (after freeing your own localhost:5173 development server, if necessary):

```powershell
Set-Location "C:\Users\Prans\Desktop\dadipedia"
$env:VITE_USE_MOCK = "0"
$env:VITE_API_URL = "http://127.0.0.1:8001"
npm.cmd run dev --prefix frontend -- --host localhost
```

Open `http://localhost:5173/#/r/r_0ec5d396`. Verify real mode with `Invoke-RestMethod http://127.0.0.1:8001/health`, which reports `ok=true` and `mock_mode=false`. No new processing or inference is needed.

If a family recipe is already available in the team's real library and the owner approves displaying it, open that recipe first. Otherwise use the clearly labelled earlier halwa mock screenshot or the handwritten fixture results to illustrate the original use case. Do not imply that a separate live family recipe was tested during this pilot.

## Recording script

| Time | On-screen action | Narration |
|---|---|---|
| 0:00–0:18 | Logo/approved family recipe or labelled halwa demo | "Family cooking videos preserve recipes, but important quantities, timings and techniques can be difficult to find. Dadipedia turns narrated cooking videos into interactive recipe steps and lets someone ask a cooking question and jump to the relevant moment." |
| 0:18–0:37 | Show the original halwa use case and clickable step/flag interface | "Our original use case is Hinglish family cooking. Steps, estimated or missing quantities and follow-up questions help preserve how the recipe was explained. The offline demo illustrates this interface." |
| 0:37–0:59 | Open the saved Tuna Salad Dip recipe, show the four generated steps and click step 2 | "To test generalisation, we used an independently captioned public-domain tuna salad video credited to Airman First Class Reese Page. Dadipedia processed this new recording with S3, Amazon Transcribe and Bedrock Nova Pro, and DynamoDB retained the recipe." |
| 0:59–1:24 | Type **Which vegetables are mixed into the dip?**. Show the actual captured answer and play the evidence button or replay clip. | "This is a genuine model answer captured during our approved evaluation. It identifies red onion and cucumber, links directly to the spoken evidence, and plays the timestamped video segment. We're replaying that saved answer today to avoid unnecessary paid requests." |
| 1:24–1:43 | Type **How many days can this dip be refrigerated?** | "The video never specifies storage duration, so Dadipedia refuses to invent a duration and adds the question to Ask Dadi. This refusal is also a captured genuine response." |
| 1:43–2:02 | Show local health response, then recipe reload and persisted title/Ask Dadi question | "The real-mode health endpoint is active. The recipe and video are persisted in our existing private AWS resources and can be retrieved again after reload. Transcribe produced the timed speech and Bedrock selected recipe steps and answer evidence." |
| 2:02–2:28 | Show earlier offline benchmark followed by the live comparison | "Our 24-case offline halwa evaluation improved mean timestamp error from 3.577 to 0.338 seconds. The original live pilot matched ten reference rules. Our fresh post-merge run matched eight, with two quantity answers awaiting review. Both covered seven of nine evidence intervals, with 87.8 percent overlap and a correct refusal. This is a small pilot without independent human grading." |
| 2:28–2:45 | Show app and credit line | "Dadipedia makes narrated recipes easier to follow and evaluate. We tested real upload, processing, persistence and playback, then repeated QA on the saved recipe. The fresh ten-question run cost an estimated one and a half cents in model inference." |

**Total: 2:45.** The app’s current suggested chips are halwa-specific, so type the two verified questions. Keep the demo's volume appropriate and do not show an actual secret-bearing browser address or presigned media URL.

For the full results, source attribution, checks and limitations, see [real-video evaluation](live-evaluation.md).
