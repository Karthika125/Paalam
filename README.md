# Paalam · പാലം
### A bridge from Malayalam-medium to English-medium science

**Try it:** https://paalam.pages.dev

**Team:** Rio Roy (frontend), Ashwin Menon (AI learning and speech), Karthika (textbook OCR and retrieval)

**Problem statement:** 2 – Accessible Learning

## Overview

Students in Kerala who move from Malayalam-medium schooling to English-medium Plus One science often struggle with the language of the textbook, not with the science. Paalam helps them. A student photographs a page of their English science textbook, and Paalam explains it in simple Malayalam. It keeps the English scientific terms, so the student learns them too.

As the student does well in quizzes, Paalam moves them from Malayalam-led explanations towards English, building confidence in learning science in English.

## Screenshots

| Scan a page | Explanation | Concept map |
|---|---|---|
| ![Scan a textbook page](docs/screenshots/scan.png) | ![Bilingual explanation](docs/screenshots/explain.png) | ![Concept map with Malayalam labels](docs/screenshots/concept-map.png) |

| Adaptive quiz | Offline Vault | Controls |
|---|---|---|
| ![Quiz with adaptive result](docs/screenshots/quiz.png) | ![Lesson saved for offline use](docs/screenshots/vault.png) | ![Language balance and level](docs/screenshots/controls.png) |

## What it does

- **Scan a textbook page.** Take a photo or upload an image or PDF. Paalam reads the page (OCR), finds the relevant passages, and explains them in Malayalam with the English terms kept.
- **Ask about a chapter.** Type or speak a question. Voice is recorded as audio in the browser, transcribed, and never stored.
- **Learn it several ways:**
  - a bilingual explanation with key terms
  - a short summary
  - worked examples using everyday Kerala comparisons
  - a concept map
  - a quiz
- **Listen.** Explanations can be read aloud in Malayalam.
- **Adapts to the student.** Quiz scores move the language balance:
  - below 40%: more Malayalam and simpler explanations
  - 40 to 70%: balanced
  - above 70%: more English

  Students can also set the balance and level themselves.
- **Works offline.** Save a lesson to the Vault while online, with its explanation, summary, quiz and audio. It opens later without a connection. The app is a PWA, so it can be installed on a phone.

## Trust and safety

- **Textbook-grounded:** explanations use only the retrieved textbook text. When the textbook doesn't cover a question, Paalam says so instead of guessing, and makes no AI call.
- **Citations:** every answer links to the page and paragraph it came from. The AI model never writes these references; they come from retrieval.
- **Clean Malayalam:** AI output is checked before it is shown. Broken Malayalam, letters from other scripts and English-only answers in Malayalam modes are rejected and regenerated.
- **Voice privacy:** recordings are processed in memory and never saved.
- **Keys stay on the server:** the AI key is held by the backend only and never reaches the browser.

## How it works

```text
Student's phone (PWA)
   |  HTTPS
   v
Cloudflare Pages: paalam.pages.dev
   |  app files, plus an /api function that forwards requests
   v
API server on AWS (FastAPI, Python)
   |-- textbook:  OCR (RapidOCR) -> paragraphs -> embeddings -> FAISS search
   |-- learning:  explain, summarise, examples, quiz, grading, offline packs
   |-- speech:    speech-to-text and text-to-speech
   v
OpenAI API (text, embeddings, speech); Google Gemini as a switchable fallback
```

| Part | Technology |
|---|---|
| Frontend | React, Vite, TypeScript, Tailwind CSS; a PWA with a service worker and IndexedDB for offline lessons |
| Backend | Python, FastAPI |
| OCR | RapidOCR (Tesseract optional); PDF pages through pypdf |
| Retrieval | OpenAI embeddings (`text-embedding-3-small`) with FAISS; Gemini embeddings or a local TF-IDF fallback otherwise |
| AI | OpenAI `gpt-5.4-mini` for explanations, quizzes and grading; Gemini `gemini-3.5-flash-lite` with `AI_PROVIDER=gemini` |
| Speech | OpenAI `gpt-4o-transcribe` (voice questions) and `gpt-4o-mini-tts` with a Kerala-accent instruction (Listen); Gemini speech with `TTS_PROVIDER=gemini` |
| Hosting | Cloudflare Pages (app); AWS EC2 in one CloudFormation stack (API) |

## Repository

| Path | What is there |
|---|---|
| `frontend/` | The app (see [frontend/README.md](frontend/README.md)) |
| `frontend/functions/` | Cloudflare Pages function that forwards `/api` to the backend |
| `backend/app/textbook/` | Upload, OCR, chunking and retrieval |
| `backend/app/learning/` | Learning and speech APIs (see [backend/app/learning/README.md](backend/app/learning/README.md)) |
| `backend/tests/` | Backend tests (run with `pytest`; no API key needed) |
| `deploy/` | Hosting scripts for AWS and Cloudflare (see [deploy/aws/README.md](deploy/aws/README.md)) |
| `docs/TEAM_HANDOFF.md` | API contracts and team notes |

## Run it locally

**Backend** (Python 3.11 or later):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-textbook.txt -r requirements-learning.txt
cp .env.example .env        # then set GEMINI_API_KEY
uvicorn app.main:app --reload
```

**Frontend** (Node 20 or later), in a second terminal:

```bash
cd frontend
npm install
npm run dev                 # http://localhost:5173, /api is proxied to the backend
```

No API key? Turn on **Demo Fixtures (Mock Mode)** under Controls to use built-in sample answers. On the live site this switch appears with `?dev=1`, for example https://paalam.pages.dev/?dev=1#settings.

**Tests:** `cd backend && pytest` runs the whole backend suite offline.

## Deploy

- **API:** `deploy/aws/deploy.sh` creates or updates the `paalam` CloudFormation stack, and `deploy/aws/destroy.sh` removes everything. See [deploy/aws/README.md](deploy/aws/README.md).
- **App:** `deploy/cloudflare/deploy.sh` builds the frontend and publishes it to Cloudflare Pages.

## Limits and next steps

- **Teacher review** of generated material is planned, not built.
- **Single server:** the API runs on one server and keeps uploaded pages on its disk. This is fine for a pilot, but not for many schools at once.
- **Speech:** Malayalam speech quality varies between requests.
- **Large PDFs:** a whole textbook (100+ pages) is embedded paragraph by paragraph and takes a while; rate limits are retried, but single pages or short PDFs are the intended use.
