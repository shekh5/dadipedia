# Frontend

React 19 + Vite 7. No UI framework. Plain CSS in `src/styles.css`.

```bash
cp .env.example .env      # VITE_API_URL=http://localhost:8000
npm install
npm run dev               # http://localhost:5173
npm run build             # static build in dist/ (Amplify reads ../amplify.yml)
```

Set `VITE_USE_MOCK=1` to run with **no backend**: it uses `src/mock/recipe_demo.json` and plays a video file you pick locally.

## Pages (hash router in `App.jsx`)

| Route | Component | What it shows |
| --- | --- | --- |
| `#/` | `LibraryPage.jsx` | All recipes as cards: thumbnail, status, cook time, open questions |
| `#/new` | `UploadPage.jsx` | Title + cook note + video → direct S3 upload → processing |
| `#/r/<id>` | `RecipePage.jsx` → `CookMode.jsx` | Video, steps, labelled amounts, timers, ask box, Ask Dadi |
| `#/r/<id>/dadi` | `DadiPage.jsx` | Page sent to Dadi on WhatsApp to answer open questions by voice or text |

Add `?fast` to a recipe URL (`#/r/<id>?fast`) and timers run at 1 minute = 1 second, for demo videos.

## Modules

| File | Role |
| --- | --- |
| `api.js` | All backend calls + mock mode + language list |
| `speech.js` | Web Speech API: "Dadi …" wake word, spoken answers (en-IN voice), chime |
| `hooks.js` | `useTimers` (step timers), `useThumbnails` (canvas frames), `recordAudio` (voice questions) |
| `scale.js` | Servings scaler for *said* amounts only |
| `components/ui.jsx` | Badges for said / estimated / missing |
| `components/Snow.jsx` | Festive snowfall |

## Clip playback

```js
video.currentTime = start;
video.play();
// pause when video.currentTime >= end
```

The video element uses `crossOrigin="anonymous"` so canvas thumbnails can read frames from the presigned S3 URL. The bucket CORS must allow the site origin (see `infra/cors.json`).
