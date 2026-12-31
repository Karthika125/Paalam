# Paalam Frontend

React + Vite + TypeScript + Tailwind CSS frontend for **Paalam**, matching the FastAPI contracts in `backend/app/schemas.py`, `backend/app/textbook/schemas.py`, and `backend/app/learning/schemas.py`.

## Environment Setup

Copy `.env.example` to `.env`:

```powershell
cd frontend
Copy-Item .env.example .env
```

Variables:
- `VITE_API_BASE_URL` — FastAPI base URL without a trailing slash (default: `http://localhost:8000`). Leave blank to use the built-in Vite dev proxy (`/api` → `http://localhost:8000`).
- `VITE_USE_MOCKS` — Set to `true` to develop/demo against envelope-wrapped mock fixtures without running the backend or Gemini. Can also be toggled at runtime inside **Settings**.

## Running Both Servers Together

**Terminal 1 — Backend (`http://localhost:8000`)**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements-textbook.txt -r requirements-learning.txt
Copy-Item .env.example .env   # add GEMINI_API_KEY for AI/speech routes
uvicorn app.main:app --reload
```

CORS is **already configured** in `backend/app/main.py` (`CORS_ALLOW_ORIGINS` defaults to `http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:3000`, `http://127.0.0.1:3000`), so no backend changes are required.

**Terminal 2 — Frontend (`http://localhost:5173`)**

```powershell
cd frontend
npm install
npm run dev
```

*(If PowerShell blocks `npm.ps1` due to execution policy, use `npm.cmd install` and `npm.cmd run dev`.)*

## Scripts

- `npm run dev` — start Vite dev server on `http://localhost:5173`
- `npm run typecheck` — run TypeScript strict type checking (`tsc --noEmit`)
- `npm run build` — type-check and build production bundle into `dist/`
- `npm run preview` — preview the production build locally

## Key API Integration Notes

- **Envelope unwrapping:** `src/api/client.ts` unwraps `{ success, data, error }` and throws typed `ApiError` instances with friendly messages for `409`, `413`, `415`, `422`, `502`, `503`, and network failures.
- **Retrieve → Explain bridge:** `src/api/bridge.ts` maps `retrieve.data.content` → `textbook_context` and passes `sources` through unchanged. `topic` is the student's question when there is one (Study query, Scan topic focus), otherwise `retrieve.data.topic`.
- **Voice input:** `src/lib/audio.ts` records 16 kHz mono WAV in memory via Web Audio API and POSTs raw bytes with `Content-Type: audio/wav` (since Chrome/Safari `webm`/`mp4` recordings return `415`).
- **Offline packs & chapter tracking:** `src/lib/db.ts` stores saved `chapter_id`s, offline lesson packs, cached TTS WAV audio, and the adaptive learning profile in IndexedDB.
