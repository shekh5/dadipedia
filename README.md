# Dadipedia

**Ask while cooking, see Dadi show you.**
Upload a family member's Hinglish cooking video. Dadipedia splits it into clickable steps, flags vague amounts ("itna", "thoda", "andaaz se") as Said / Estimated / Missing, and answers questions like *"Kaise pata chalega gajar ready hai?"* by playing the exact clip where Dadi shows it.

Built for WeMakeDevs × AWS Builder Center **Winter Hacks 2026**.

## Architecture

Web app (React) → FastAPI + Strands agent → Amazon Bedrock · Amazon Transcribe · Amazon S3 · Amazon DynamoDB (region ap-south-1).
Diagram: `docs/architecture.png` (to be added).

## Quick start (backend, mock mode)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env            # keep MOCK_MODE=true until AWS is wired
uvicorn backend.app.main:app --reload --port 8000
# open http://localhost:8000/docs
```

Bedrock smoke test (needs AWS keys and BEDROCK_MODEL_ID in .env):

```bash
python -m backend.agent.test_bedrock
```

## Repo layout

| Folder | What | Owner |
| --- | --- | --- |
| `backend/app/` | FastAPI routes, Pydantic models | Backend lead |
| `backend/agent/` | Strands agent, tools, prompts | Backend lead |
| `backend/aws/` | S3, Transcribe, DynamoDB clients | AWS infra |
| `infra/` | SAM template, IAM policy | AWS infra |
| `frontend/` | React + Vite app | Frontend |
| `contracts/` | API + JSON schema shared by backend and frontend | Backend lead + Frontend |
| `samples/` | Demo recipe, demo transcript, test questions | Content |
| `eval/` | Accuracy script and results | Content |
| `docs/` | Architecture diagram, writeup, screenshots | Content |

How we work: see [CONTRIBUTING.md](CONTRIBUTING.md).

## AWS services used

| Service | Used for |
| --- | --- |
| Amazon S3 | Cooking videos, transcripts, voice questions |
| Amazon Transcribe | Hindi/Hinglish speech to text with word timestamps |
| Amazon Bedrock | LLM behind the agent (Amazon Nova; Claude if access is granted) |
| Strands Agents (AWS open source) | Agent with tools for steps, vague words, and finding the right clip |
| Amazon DynamoDB | Recipes, steps, flags, Ask-Dadi questions |

## Results

_To be filled after evaluation (steps captured, questions answered with the right clip)._

The [offline evaluation](eval/README.md) covers 24 questions on the handwritten halwa fixtures. The updated retrieval logic covered 13 of 18 annotated speech intervals, up from 11. Both versions found the expected step for 13 of 19 answerable questions. Run `python -m eval.run_eval` from the repository root. Real-video segmentation and human-graded model accuracy await independent annotations.

See the [local QA report](docs/qa-report.md) for browser regression tests, screenshots, supported input formats and remaining live-integration checks. The upload workflow accepts local MP4 recordings. YouTube URL ingestion is unsupported.

**Real-video pilot (20 Dec 2026).** One previously unseen public-domain tuna salad cooking video (U.S. Air Force, Airman 1st Class Reese Page, DVIDS 1014252) was genuinely uploaded, transcribed, processed with Nova Pro and persisted in DynamoDB. Ten independently captioned reference questions produced 10/10 reference-rule matches, with 7/9 full evidence intervals, 87.8% mean evidence overlap and a correct refusal on the single unsupported question. Median/p95 QA latency was 1.11/2.94 seconds. Human answer grading and step segmentation ground truth remain unavailable. This is a separate small pilot from the handwritten halwa benchmark. [Real-video results and source attribution](docs/live-evaluation.md) · [2:45 demo recording script](docs/demo-script.md).

## Credits

| Library | License |
| --- | --- |
| FastAPI | MIT |
| Uvicorn | BSD-3-Clause |
| Pydantic | MIT |
| python-dotenv | BSD-3-Clause |
| boto3 | Apache-2.0 |
| Strands Agents | Apache-2.0 |

## AI tools used

- Claude (planning, scaffolding code, docs)
- Claude Code (writing and testing backend code)
- ChatGPT (idea exploration)

## Team

Bhawani (shekh5) · Ayush (Ayush32-ai) · Pranshu (pranshusharan10-hue) · Prince (PrinnceKr18)
