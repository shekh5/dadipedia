## What this PR does

<!-- One or two lines. -->

## Area

- [ ] backend/app · backend/agent
- [ ] backend/aws · infra
- [ ] frontend
- [ ] samples · eval · docs

## Checklist

- [ ] Branch is `feature/<area>-<what-it-does>`, cut from the latest `develop`, and this PR targets `develop`
- [ ] `python -m pytest -q` passes
- [ ] `npm run build` passes (if the frontend changed)
- [ ] No `.env`, AWS keys or video files committed
- [ ] If `backend/app/models.py` changed: ran `python -m backend.app.export_schema` and updated `contracts/api.md`

## How to test

<!-- Steps, or screenshots for UI changes. -->
