# API contract

Base URL (local): `http://localhost:8000` · Interactive docs: `/docs`
Shapes are defined in `backend/app/models.py`; `recipe.schema.json` is generated from them.
Changing this contract needs a PR approved by the backend lead and the frontend owner.

| Method and path | Request body | Response |
| --- | --- | --- |
| `GET /health` | none | `{ok, mock_mode}` |
| `GET /recipes` | none | `[RecipeSummary]`: library cards (ready + processing), newest first |
| `POST /recipes` | `{title, cook_note?}` | `{recipe_id, upload_url}` → browser `PUT`s the mp4 to `upload_url` |
| `POST /recipes/{id}/process` | none | `{recipe_id, status}` |
| `GET /recipes/{id}` | none | full `Recipe` (poll until `status == "ready"`) |
| `POST /recipes/{id}/ask` | `{question}` or `{audio_key}` | `{answer, step_n, start, end, grounded, evidence, evidence_time}` |
| `POST /recipes/{id}/dadi-answer` | `{question, text}` or `{question, audio_key}` | updated `Recipe` (flags for that ingredient become `said`) |
| `GET /recipes/{id}/translate?lang=en` | none | `Recipe` with text in `en, hi, ta, bn, mr, gu`; times, labels, timers unchanged |
| `POST /audio-url` | none | `{audio_key, upload_url}` for a voice question |

Status flow: `uploaded → transcribing → analysing → ready` (or `failed`).

Frontend clip playback: `video.currentTime = start; video.play()`, pause when `currentTime >= end`.

`MOCK_MODE=true` returns `samples/recipe_demo.json` for every recipe and a fixed answer pointing at step 4,
so the frontend can be built before the backend is real.

Added (all optional, old clients keep working):
- `AskResponse.grounded`: `false` means the video does not answer the question. `answer` says so, no clip
  should auto-play, and the question is added to the recipe's `ask_dadi`.
- `AskResponse.evidence` / `evidence_time`: where the answer comes from, e.g. `Dadi ne 1:23 pe bola: "..."`.
- `Step.timer`: `{low, high, label, reason}` in minutes; `label` is `said` or `estimated` (with a reason).
- `Recipe.dadi_answers`: `[{question, answer, value}]`, Dadi's replies to Ask-Dadi questions.
