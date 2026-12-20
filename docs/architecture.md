# Architecture

## System

![Dadipedia AWS architecture](architecture.svg)

```mermaid
flowchart LR
    subgraph Client
        B[React app<br/>Amplify Hosting]
    end
    subgraph AWS["AWS · ap-south-1"]
        L[Lambda: dadipedia-api<br/>FastAPI + Mangum<br/>Function URL]
        S3[(S3<br/>dadipedia-media-*)]
        T[Transcribe<br/>hi-IN + custom vocab]
        BR[Bedrock<br/>Nova Pro via Strands]
        D[(DynamoDB<br/>andaaz_recipes)]
    end
    B -- REST --> L
    B -- presigned PUT/GET --> S3
    L --> T
    T --> S3
    L --> BR
    L --> D
    L -. async self-invoke .-> L
```

Locally the same FastAPI app runs under Uvicorn, and the pipeline runs as a FastAPI background task instead of a Lambda self-invocation.

## Flow 1: upload → recipe

```mermaid
sequenceDiagram
    autonumber
    participant U as Browser
    participant A as API
    participant S as S3
    participant T as Transcribe
    participant G as Agent (Bedrock)
    participant D as DynamoDB
    U->>A: POST /recipes {title, cook_note}
    A->>D: put {status: uploaded}
    A-->>U: {recipe_id, upload_url}
    U->>S: PUT video.mp4 (presigned)
    U->>A: POST /recipes/{id}/process
    A-->>U: {status: transcribing} (returns at once)
    A->>T: StartTranscriptionJob (async worker)
    T->>S: transcript JSON
    A->>A: words → 10 s chunks, regex: vague / amounts / durations
    A->>G: chunks + hits → structured output
    G-->>A: steps (chunk IDs), flags, ask_dadi
    A->>A: chunk IDs → start/end, attach timers, validate
    A->>D: put {status: ready, steps, flags, ask_dadi}
    U->>A: GET /recipes/{id} (polling)
```

## Flow 2: question → clip

```mermaid
sequenceDiagram
    participant U as Cook
    participant A as API
    participant G as Bedrock
    U->>A: POST /ask "Kaise pata chalega gajar ready hai?"
    alt amount question, flag exists
        A-->>U: answer from flag (no LLM)
    else off-topic
        A->>A: add question to ask_dadi
        A-->>U: grounded=false, "Ye video mein nahi hai…"
    else normal
        A->>G: question + steps + chunks
        G-->>A: {step_n, chunk_id, answer, in_video}
        A->>A: chunk → evidence quote + time
        A-->>U: {answer, step_n, start, end, evidence}
    end
    U->>U: video.currentTime = start · pause at end
```

## Data model (one DynamoDB item per recipe)

```text
Recipe
├── recipe_id, title, status, video_key, transcript_key, cook_note, created_at
├── steps[]        n, title, start, end, dadi_quote, look_for[], timer{low, high, label, reason}
├── flags[]        phrase, time, step_n, label(said|estimated|missing), value, reason
├── ask_dadi[]     open questions for Dadi
└── dadi_answers[] {question, answer, value}
```

Exact shapes: `backend/app/models.py` → `contracts/recipe.schema.json`.

## Trade-offs

| Decision | Why | Cost of the choice |
| --- | --- | --- |
| LLM returns IDs, code computes times | No made-up timestamps. Easy to test. | Prompt and schema are a bit more complex |
| Regex before LLM | Free and deterministic. Catches the common Hinglish patterns. | Must be extended for new phrasings |
| One Bedrock call per recipe | Cheap (~$0.01) and fast (~20 s) | Very long videos would need chunked calls |
| Batch Transcribe for voice questions | No browser credentials needed | 10–30 s latency per voice question |
| Hash router, no state library | Zero config, works on any static host | Not suited to a large app |
| Single-table DynamoDB, Scan for library | Simple at hackathon scale | Scan cost grows with item count |

## How it would scale

- **Library listing:** replace the Scan with a GSI on `(owner_id, created_at)` and paginate.
- **Pipeline:** move Lambda self-invoke to SQS or Step Functions for retries, visibility and concurrency limits.
- **Voice latency:** Transcribe streaming over WebSocket with Cognito identity-pool credentials.
- **Cost per question:** the amount fast path and keyword fallback already skip the LLM. Caching answers per `(recipe_id, normalized question)` would cut repeat calls.
- **Video delivery:** CloudFront in front of S3 for faster seeking on phones.
