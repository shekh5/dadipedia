# API contract

Base URL (local): `http://localhost:8000` · Interactive docs: `/docs`
Shapes are defined in `backend/app/models.py`; `recipe.schema.json` is generated from them.
Changing this contract needs a PR approved by the backend lead and the frontend owner.

| Method and path | Request body | Response |
| --- | --- | --- |
| `GET /health` | none | `{ok, mock_mode}` |
| `POST /recipes` | `{title, cook_note?}` | `{recipe_id, upload_url}` → browser `PUT`s the mp4 to `upload_url` |
| `POST /recipes/{id}/process` | none | `{recipe_id, status}` |
| `GET /recipes/{id}` | none | full `Recipe` (poll until `status == "ready"`) |
| `POST /recipes/{id}/ask` | `{question}` or `{audio_key}` | `{answer, step_n, start, end}` |
| `POST /audio-url` | none | `{audio_key, upload_url}` for a voice question |

Status flow: `uploaded → transcribing → analysing → ready` (or `failed`).

Frontend clip playback: `video.currentTime = start; video.play()`, pause when `currentTime >= end`.

`MOCK_MODE=true` returns `samples/recipe_demo.json` for every recipe and a fixed answer pointing at step 4,
so the frontend can be built before the backend is real.
