# Backend

FastAPI app + Strands agent on Amazon Bedrock. Run everything from the **repo root**.

```bash
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --port 8000   # http://localhost:8000/docs
python -m pytest -q                                 # 163 tests, no AWS keys needed
python -m backend.agent.test_bedrock                # Bedrock smoke test (needs .env)
python -m backend.app.export_schema                 # regenerate contracts/recipe.schema.json
```

## `app/`: API and orchestration

| File | Role |
| --- | --- |
| `main.py` | FastAPI routes. In `MOCK_MODE=true` serves `samples/recipe_demo.json`, else calls `pipeline.py`. |
| `models.py` | **Source of truth** for every request and response shape (Pydantic v2). |
| `pipeline.py` | Real mode: upload → Transcribe → agent → DynamoDB → ask / dadi-answer / translate / library. All AWS calls go through one swappable backend, so tests run on a fake. |
| `ddb.py` | Recipe ↔ DynamoDB item (float ↔ Decimal). |
| `export_schema.py` | Writes `contracts/recipe.schema.json` from the models. |

## `agent/`: recipe intelligence

| File | Role | LLM? |
| --- | --- | --- |
| `transcript.py` | Transcribe JSON → timed words → ~10 s chunks with IDs | no |
| `vague.py` | Finds vague amounts and timings ("itna", "thoda", "jab tak") | no |
| `amounts.py` | Finds clearly stated amounts ("4 se 5 chammach ghee", "1/2 cup chini") | no |
| `timers.py` | Stated durations → step timers, labelled said/estimated | no |
| `normalize.py` | Vague phrase → labelled estimate (cook note first, default table second) | no |
| `steps.py` + `prompts.py` | One structured Bedrock call → steps, flags, Ask-Dadi questions | yes |
| `find_moment.py` | Question → `{answer, step_n, start, end}`: amount fast path → LLM → keyword fallback, with evidence and refusal | yes |
| `dadi_answer.py` | Dadi's later reply turns `missing`/`estimated` flags into `said` | optional |
| `translate.py` | Recipe text → en/hi/ta/bn/mr/gu; times and labels unchanged | yes |
| `config.py` | The only place the Bedrock model is chosen (`BEDROCK_MODEL_ID`) | |

**Core rule:** the model picks IDs (step, chunk, hit number). Code turns them into timestamps. A clip time is never written by the LLM.

## `aws/`: boto3 clients

| File | Role |
| --- | --- |
| `config.py` | Settings from environment variables / `.env` |
| `s3.py` | Presigned PUT/GET URLs, small JSON read/write |
| `transcribe.py` | Custom vocabulary, batch jobs, voice questions (also a CLI: `python -m backend.aws.transcribe`) |
| `dynamo.py` | Get / put / list recipes in `andaaz_recipes` |

## Labels

Every amount and timer has a label:

- **said**: Dadi stated it (or answered it later through Ask Dadi).
- **estimated**: inferred, always with a `reason`.
- **missing**: unknown, and becomes an Ask-Dadi question.
