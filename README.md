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
