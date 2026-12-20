<div align="center">

# 🥕 Dadipedia

### Ask while cooking, see Dadi show you.

Turn a grandmother's Hinglish cooking video into a step-by-step recipe you can **talk to**.
Ask *"Kaise pata chalega gajar ready hai?"* and Dadipedia answers in one line **and plays the exact clip** where Dadi shows it.

<br>

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic_v2-E92063?style=for-the-badge&logo=pydantic&logoColor=white)
![React](https://img.shields.io/badge/React_19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![Vite](https://img.shields.io/badge/Vite_7-646CFF?style=for-the-badge&logo=vite&logoColor=white)

![Amazon Bedrock](https://img.shields.io/badge/Amazon_Bedrock-Nova_Pro-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)
![Strands Agents](https://img.shields.io/badge/Strands_Agents-232F3E?style=for-the-badge&logo=amazonaws&logoColor=white)
![Amazon Transcribe](https://img.shields.io/badge/Amazon_Transcribe-hi--IN-01A88D?style=for-the-badge&logo=amazonaws&logoColor=white)
![Amazon S3](https://img.shields.io/badge/Amazon_S3-569A31?style=for-the-badge&logo=amazons3&logoColor=white)
![DynamoDB](https://img.shields.io/badge/DynamoDB-4053D6?style=for-the-badge&logo=amazondynamodb&logoColor=white)
![AWS Lambda](https://img.shields.io/badge/AWS_Lambda-FF9900?style=for-the-badge&logo=awslambda&logoColor=white)

![Tests](https://img.shields.io/badge/tests-offline_suite-success?style=flat-square&logo=pytest&logoColor=white)
![Region](https://img.shields.io/badge/region-ap--south--1_(Mumbai)-orange?style=flat-square)
![Hackathon](https://img.shields.io/badge/WeMakeDevs_×_AWS-Winter_Hacks_2026-blue?style=flat-square)

[Features](#-features) · [How it works](#-how-it-works) · [Tech stack](#-tech-stack) · [Quick start](#-quick-start) · [API](#-api) · [Project structure](#-project-structure) · [Team](#-team)

</div>

---

## 🍲 The problem

Every family has recipes that live only in Dadi's head and hands. She says **"itna ghee"**, **"thoda sa cheeni"**, **"jab tak gajar naram na ho jaaye"**, **"andaaz se"**. A video records it, but it has three gaps:

- You can't **ask** a video a question while your hands are covered in ghee.
- Scrubbing a 10-minute video to find "the part where it turns red" is painful mid-cooking.
- Vague amounts get lost. Nobody writes down that *"itna"* meant half a katori.

## ✨ Features

| | Feature | What it does |
| --- | --- | --- |
| 🎬 | **Video → steps** | Upload a Hinglish cooking video. Amazon Transcribe and a Strands agent on Bedrock split it into 4–6 clickable steps, each with Dadi's own quote and *"look for"* cues. |
| 🎯 | **Ask, and see the clip** | Ask by text or voice. You get a ≤ 20-word Hinglish answer, and the video jumps to the exact moment (seek to `start`, pause at `end`). |
| 🏷️ | **Said / Estimated / Missing** | Every amount carries a label. Vague words ("itna", "thoda", "andaaz se") are never shown as a bare number. An estimate always carries a reason. |
| 🧾 | **Grounded answers** | Video-backed answers cite their evidence: `Dadi ne 0:49 pe bola: "gajar thode soft ho gaye"`. The app aims to refuse unsupported questions and labels later replies separately. |
| 👵 | **Ask Dadi loop** | Unanswered cooking questions can enter an *Ask Dadi* list, shared over WhatsApp. When Dadi replies (voice or text), the matching amounts switch to **said**. Short chatter is filtered out. |
| 🙌 | **Hands-free cook mode** | Say **"Dadi, …"** (wake word) and the answer is spoken aloud with an Indian-English voice. You don't have to touch the screen. |
| ⏲️ | **Step timers** | *"Jab tak naram na ho"* becomes a 15–20 min timer, labelled said/estimated like amounts. When it ends, the app plays the *"ready kaisa dikhta hai"* clip. |
| ⚖️ | **Servings scaler** | Scale every *said* amount to ½×, 1× or 2× Dadi's batch. Vague amounts stay vague, on purpose. |
| 🌍 | **Translate** | Read the recipe in English, Hindi, Tamil, Bengali, Marathi or Gujarati. Times and labels stay the same. |
| 📚 | **Recipe library** | All family recipes on one home page, with thumbnails, cook time and open questions. |
| ❄️ | **Festive touch** | Winter theme with snowfall, built around winter dishes like gajar ka halwa. |

## 🧠 How it works

<p align="center">
  <img src="docs/architecture.svg" alt="Dadipedia AWS architecture: browser, Amplify, Lambda with FastAPI and Strands agent, S3, Transcribe, Bedrock, DynamoDB" width="100%">
</p>

<details>
<summary><b>Same flow as a Mermaid diagram</b></summary>

```mermaid
flowchart LR
    U([👩 Browser<br/>React + Vite]) -- "1. presigned PUT (mp4)" --> S3[(Amazon S3<br/>videos · transcripts · voice)]
    U -- REST --> API[FastAPI<br/>+ Mangum on Lambda]
    API -- "2. start job (hi-IN + custom vocab)" --> TR[Amazon Transcribe]
    TR -- word timestamps JSON --> S3
    API -- "3. transcript chunks" --> AG[Strands Agent]
    AG -- structured output --> BR[Amazon Bedrock<br/>Nova Pro]
    API -- "4. recipe item" --> DB[(DynamoDB<br/>andaaz_recipes)]
    U -- "5. ask question" --> API
    API -- "{answer, step_n, start, end}" --> U
```

</details>

**The upload pipeline** (`backend/app/pipeline.py`):

1. **Upload:** the browser `PUT`s the video straight to S3 with a presigned URL, so large files never go through the API.
2. **Transcribe:** Amazon Transcribe (`hi-IN` plus a custom vocabulary of kitchen words) returns word-level timestamps.
3. **Chunk:** the words are grouped into ~10 s chunks with IDs (`backend/agent/transcript.py`).
4. **Detect:** regex detectors find vague words, clearly stated amounts and stated durations, with no LLM (`vague.py`, `amounts.py`, `timers.py`).
5. **Agent:** one Bedrock call through Strands returns steps, flags and Ask-Dadi questions, validated by Pydantic (`steps.py`).
6. **Save:** the recipe goes to DynamoDB with status `ready`.

**Answering a question** (`backend/agent/find_moment.py`) tries the cheapest path first:

```mermaid
flowchart TD
    Q[Question] --> A{Amount question<br/>with a known flag?}
    A -- yes --> F[Answer from the flag<br/>no LLM]
    A -- no --> T{On topic for<br/>this recipe?}
    T -- no --> R[Refuse + add to Ask Dadi]
    T -- yes --> L[LLM picks step + chunk ID]
    L --> C[Code computes start/end<br/>+ evidence quote]
    L -. Bedrock error .-> K[Keyword fallback]
```

### Design decisions

- **The LLM picks IDs, code computes times.** The model only chooses *which* step or chunk. Timestamps come from Transcribe data, so the model can't invent a clip time that doesn't exist.
- **Deterministic first, LLM second.** Regex catches the obvious cases for free and makes the LLM's job smaller. If Bedrock is down, there's a keyword fallback.
- **Answers cite evidence, refusals are a feature.** This is the citation-plus-refusal pattern from RAG systems. An honest *"ye video mein nahi hai"* is better than a confident wrong answer in a kitchen.
- **Async pipeline on Lambda.** `/process` returns at once. The 1–3 minute Transcribe + agent run happens in an async self-invocation (`InvocationType=Event`), so no HTTP request is held open.
- **Contracts first.** Pydantic models in `backend/app/models.py` are the single source of truth. `contracts/recipe.schema.json` is generated from them, so frontend and backend can't drift apart.

## 🛠 Tech stack

| Layer | Technology | Why |
| --- | --- | --- |
| **Frontend** | React 19, Vite 7, hash router | Fast dev loop. Static build hosts anywhere (Amplify). |
| **Voice** | Web Speech API (SpeechRecognition + speechSynthesis) | Wake word, live browser recognition and spoken answers. Amazon Transcribe fallback for failed or unsupported browser recognition. |
| **API** | FastAPI, Pydantic v2, Uvicorn, Mangum | Typed contracts, auto `/docs`. The same app runs locally or on Lambda. |
| **Agent** | Strands Agents (AWS open source) | Structured output into Pydantic models with very little glue code. |
| **LLM** | Amazon Bedrock: `apac.amazon.nova-pro-v1:0` | Available in ap-south-1 and handles Hinglish well. The model choice lives in one file (`backend/agent/config.py`). |
| **Speech to text** | Amazon Transcribe (`hi-IN` + custom vocabulary) | Word timestamps make clip-accurate answers possible. |
| **Storage** | Amazon S3 (presigned URLs), Amazon DynamoDB (on-demand) | Private bucket, browser uploads directly. Pay-per-request table. |
| **Deploy** | AWS Lambda + Function URL, AWS Amplify Hosting, boto3 / SAM scripts | Serverless, usage-based billing. Confirm AWS credits and spending approval before live processing. |
| **Testing** | pytest, Node playback tests, Chromium QA, GitHub Actions | Real-mode tests use a fake AWS layer, so CI needs no keys. |

## 🚀 Quick start

**Prerequisites:** Python 3.12, Node.js 20.19+ (or 22), and, for real mode, an AWS account with Bedrock, Transcribe, S3 and DynamoDB in `ap-south-1`.

### 1. Backend

```bash
git clone https://github.com/shekh5/dadipedia.git
cd dadipedia

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt

cp .env.example .env               # MOCK_MODE=true works with no AWS account
uvicorn backend.app.main:app --reload --port 8000
```

Open **http://localhost:8000/docs** for the interactive API.

### 2. Frontend

```bash
cd frontend
cp .env.example .env               # VITE_API_URL=http://localhost:8000
npm install
npm run dev
```

Open **http://localhost:5173**. Demo trick: open a recipe as `#/r/<id>?fast` and timers run at 1 minute = 1 second.

### 3. Real AWS mode

1. Create the S3 bucket, DynamoDB table and Transcribe vocabulary: `python infra/scripts/setup_aws.py` (details in [`infra/README.md`](infra/README.md)).
2. Fill in `.env`: AWS keys of an IAM user (never root), `BEDROCK_MODEL_ID`, `S3_BUCKET`, and set `MOCK_MODE=false`.
3. Check Bedrock access: `python -m backend.agent.test_bedrock`.

<details>
<summary><b>Environment variables</b></summary>

| Variable | Example | Purpose |
| --- | --- | --- |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | | IAM user keys (never commit them) |
| `AWS_REGION` | `ap-south-1` | All services run in Mumbai |
| `BEDROCK_MODEL_ID` | `apac.amazon.nova-pro-v1:0` | Model or inference profile for the agent |
| `S3_BUCKET` | `dadipedia-media-xxxx` | Videos, transcripts, voice questions |
| `DDB_TABLE` | `andaaz_recipes` | Recipe table (partition key `recipe_id`) |
| `MOCK_MODE` | `true` / `false` | `true` serves `samples/recipe_demo.json` with no AWS calls |
| `FRONTEND_ORIGIN` | `http://localhost:5173` | CORS origin |
| `TRANSCRIBE_CONFIG` | `A` | `A` = hi-IN + custom vocab (tested best), `B` = multi-language |
| `VITE_API_URL` | `http://localhost:8000` | Frontend → backend URL (`frontend/.env`) |
| `VITE_USE_MOCK` | `0` / `1` | `1` runs the frontend with no backend |

</details>

### 4. Tests

```bash
python -m pytest -q        # offline tests, no AWS keys needed
```

## 🔌 API

Full contract: [`contracts/api.md`](contracts/api.md) · JSON schema: [`contracts/recipe.schema.json`](contracts/recipe.schema.json)

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/health` | Liveness + mock mode flag |
| `GET` | `/recipes` | Recipe library cards, newest first |
| `POST` | `/recipes` | Create a recipe. Returns a presigned S3 upload URL |
| `POST` | `/recipes/{id}/process` | Start Transcribe + agent (async) |
| `GET` | `/recipes/{id}` | Full recipe. Poll until `status == "ready"` |
| `POST` | `/recipes/{id}/ask` | Text or voice question → `{answer, step_n, start, end, grounded, evidence}` |
| `POST` | `/recipes/{id}/dadi-answer` | Dadi's reply to an Ask-Dadi question → updated recipe |
| `GET` | `/recipes/{id}/translate?lang=en` | Recipe in `en · hi · ta · bn · mr · gu` |
| `POST` | `/audio-url` | Presigned URL for a voice question |

Status flow: `uploaded → transcribing → analysing → ready` (or `failed`).

## 📁 Project structure

```text
dadipedia/
├── backend/
│   ├── app/            FastAPI routes, Pydantic models (the contract), pipeline orchestration
│   ├── agent/          Strands agent, prompts, regex detectors, find_moment, timers, translate
│   └── aws/            boto3 clients: S3, Transcribe, DynamoDB
├── frontend/           React + Vite app: library, upload, recipe page, cook mode, Dadi page
├── infra/              IAM policies, S3 CORS/lifecycle, SAM template, Lambda handler, deploy scripts
├── contracts/          API contract + generated JSON schema (shared by backend and frontend)
├── samples/            Demo recipe, demo transcript, test questions
├── eval/               Evaluation of steps and answers
├── docs/               Architecture and design notes
├── .github/            CI workflow, PR template
├── amplify.yml         Amplify Hosting build (monorepo, app root = frontend)
└── CONTRIBUTING.md     Branching, commits, PR rules
```

Each part has its own guide: [backend](backend/README.md) · [frontend](frontend/README.md) · [infra](infra/README.md) · [architecture](docs/architecture.md)

## ☁️ AWS services used

| Service | Used for |
| --- | --- |
| **Amazon Bedrock** (Nova Pro) | Steps, flags, Ask-Dadi questions, question → clip, translation |
| **Strands Agents** | Agent framework with structured output |
| **Amazon Transcribe** | Hindi/Hinglish speech to text with word timestamps (videos and voice questions) |
| **Amazon S3** | Private storage for videos, transcripts and voice questions, through presigned URLs |
| **Amazon DynamoDB** | Recipes, steps, flags, timers, Ask-Dadi questions and Dadi's answers |
| **AWS Lambda** + Function URL | Serverless API, async pipeline by self-invocation |
| **AWS Amplify Hosting** | Static frontend over HTTPS |
| **AWS IAM** | Least-privilege policies scoped to `dadipedia-*` resources |

## Evaluation and QA

The [offline evaluation](eval/README.md) covers 24 questions on the handwritten halwa fixtures. The updated retrieval logic covered 13 of 18 annotated speech intervals, up from 11. Both versions found the expected step for 13 of 19 answerable questions. Run `python -m eval.run_eval` from the repository root. Real-video segmentation and human-graded model accuracy await independent annotations.

See the [local QA report](docs/qa-report.md) for browser regression tests, screenshots, supported input formats and remaining live-integration checks. The upload workflow accepts local MP4 recordings. YouTube URL ingestion is unsupported.

**Real-video pilot (20 Dec 2026).** One previously unseen public-domain tuna salad cooking video (U.S. Air Force, Airman 1st Class Reese Page, DVIDS 1014252) was genuinely uploaded, transcribed, processed with Nova Pro and persisted in DynamoDB. Ten independently captioned reference questions produced 10/10 reference-rule matches, with 7/9 full evidence intervals, 87.8% mean evidence overlap and a correct refusal on the single unsupported question. Median/p95 QA latency was 1.11/2.94 seconds. Human answer grading and step segmentation ground truth remain unavailable. This is a separate small pilot from the handwritten halwa benchmark. [Real-video results and source attribution](docs/live-evaluation.md) · [2:45 demo recording script](docs/demo-script.md).

**Post-merge live QA (20 Dec 2026).** Ten fresh Nova Pro requests evaluated the updated timing and amount prompt using the same retained recipe, transcript and questions. Full interval containment remained 7/9, mean overlap 87.8%, mean timestamp error 2.849 s, multilingual step agreement 2/2 and correct refusal 1/1. Eight of ten responses matched the unchanged reference rules. The two tuna quantity answers gave five ounces but omitted the can/tin detail, leaving them ungraded. Median/p95 latency was 1.01/3.04 s. Estimated additional Bedrock cost was $0.015512, with no repeat upload, transcription or recipe extraction. [Fresh results and prior comparison](docs/live-evaluation.md#post-merge-live-qa-comparison) · [Final captured answers](eval/results/tuna-salad/post-merge/report.md).

## 🗺 Roadmap

- [ ] Transcribe streaming for faster voice questions (needs Cognito for browser credentials)
- [ ] Multiple family members and shared libraries
- [ ] Ingredient shopping list from *said* amounts
- [ ] Offline cook mode (cache the video and recipe as a PWA)

## 👥 Team

| | Name | GitHub | Role |
| --- | --- | --- | --- |
| 👑 | Prince | [@PrinnceKr18](https://github.com/PrinnceKr18) | Team lead · AWS infra |
| 🧠 | Bhawani | [@shekh5](https://github.com/shekh5) | Backend + agent |
| 🎨 | Pranshu | [@pranshusharan10-hue](https://github.com/pranshusharan10-hue) | Frontend + content |
| 🎬 | Ayush | [@Ayush32-ai](https://github.com/Ayush32-ai) | Content + demo video |

Contributing rules: [CONTRIBUTING.md](CONTRIBUTING.md)

## 🙏 Credits

| Library | License |
| --- | --- |
| [FastAPI](https://fastapi.tiangolo.com/) | MIT |
| [Uvicorn](https://www.uvicorn.org/) | BSD-3-Clause |
| [Pydantic](https://docs.pydantic.dev/) | MIT |
| [python-dotenv](https://github.com/theskumar/python-dotenv) | BSD-3-Clause |
| [boto3](https://github.com/boto/boto3) | Apache-2.0 |
| [Strands Agents](https://github.com/strands-agents/sdk-python) | Apache-2.0 |
| [Mangum](https://github.com/Kludex/mangum) | MIT |
| [React](https://react.dev/) | MIT |
| [Vite](https://vite.dev/) | MIT |
| [pytest](https://pytest.org/) | MIT |

Demo test video: *Gajar ka halwa recipe* by Kabita's Kitchen (YouTube), used only for local testing and not stored in this repo.

### AI tools used

- **Claude**: planning, design discussion, docs
- **Claude Code**: writing and testing code
- **ChatGPT**: idea exploration

---

<div align="center">

Made with ❤️ and a lot of ghee for **WeMakeDevs × AWS Builder Center Winter Hacks 2026**

</div>
