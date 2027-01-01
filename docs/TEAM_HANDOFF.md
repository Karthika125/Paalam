# Paalam: Team Handoff from Dev 2 (AI Learning)

Audience: Karthika (Dev 1, textbook), Rio (Dev 3, frontend), and any coding agent working in this repo for them.
Author: Ashwin (Dev 2, AI learning). Last updated: 2026-12-24.

Read this before writing code. It says what already exists, what is agreed, what is only proposed, and what you must not touch.

## 1. What changed

Branch `feature/ai-learning-engine` now contains the full Dev 2 module, built on top of Karthika's merged `main` (textbook pipeline, shared `app/schemas.py` envelope, `app/main.py`). Everything the module does is covered by tests that use a fake model, so no API key or network is needed to run them.

Files added or changed by Dev 2:

```
backend/app/learning/
  schemas.py      every request/response contract
  gemini.py       Gemini REST client (httpx) + the LLM interface
  service.py      explain, summarise, examples, quiz, evaluation, offline pack
  adaptive.py     score -> language balance rules
  prompts.py      prompt templates (answer only from supplied textbook context)
  config.py       env settings
  router.py       /api/learning/* and /api/speech/* routes
  README.md       endpoint table and rules
backend/tests/    test_learning_api.py, test_learning_gemini.py, test_learning_schemas.py, learning_fakes.py
backend/requirements-learning.txt
backend/.env.example   (appended a "Developer 2" section; Karthika's lines are untouched)
backend/app/main.py    (one change outside my folder, see below)
```

The one edit in a file I do not own: in `backend/app/main.py` I mounted the two routers at the integration point Karthika left for me (an import line and `include_router` for `learning_router` and `speech_router`). I changed nothing else there. The earlier stub endpoint, `dev.py` and the fixtures file were removed because the real service replaces them.

**Update 2027-01-01: the backend now uses OpenAI.** The Gemini key's free-tier quota failed a 104-page PDF and some speech requests, so learning, speech and textbook embeddings switched to OpenAI (`gpt-5.4-mini`, `gpt-4o-transcribe`, `gpt-4o-mini-tts`, `text-embedding-3-small`). Add `OPENAI_API_KEY` to your `backend/.env` (see `.env.example`). Gemini still works with `AI_PROVIDER=gemini`, and chapters processed with Gemini keep searching with Gemini. No API contract changed.

**Update 2027-01-01: optional `glossary` on learning requests.** Study now sends the explanation's key terms (`{english, malayalam}`, up to 30) with summary, examples, quiz and offline-pack requests, so each English term keeps one Malayalam word on every screen. The field is optional; older callers work unchanged.

Test status: `pytest` in `backend/` runs the whole backend, textbook and learning, and passes offline. On 2026-12-25 every learning and speech endpoint was also run against live Gemini with `backend/scripts/smoke_live.py`, including a rendered page image through OCR, retrieve and explain; all calls succeeded in 2 to 7 seconds each (offline pack about 5 s). The default models had to change: `gemini-2.5-flash` is retired for new keys, so text now uses `gemini-3.5-flash-lite` and speech output uses `gemini-3.8-flash-lite-tts`. If your `backend/.env` was copied from an older `.env.example`, update `GEMINI_MODEL`, `GEMINI_TTS_MODEL` and set `GEMINI_THINKING_BUDGET=off`.

## 2. The shared contract

Every backend endpoint, from every module, returns `{ "success": true, "data": {}, "error": null }` (this is `Envelope` in `backend/app/schemas.py`). Failures use a proper HTTP status, `success: false`, `data: null` and a message in `error`.

Source references are passed through from the textbook module unchanged. In the learning module the model never writes `sources`; the server copies them from the request. Nobody invents page numbers or paragraph ids.

Authoritative definitions are the Pydantic models in `backend/app/learning/schemas.py`. If this document and that file disagree, the file wins; tell me so I can fix the document.

### Input (all `/api/learning/*` content endpoints)

```json
{
  "topic": "Cell Membrane",
  "textbook_context": "The cell membrane is selectively permeable...",
  "sources": [{ "page": 12, "paragraph_id": "p3", "text": "optional original paragraph" }],
  "learning_level": "beginner",
  "language_balance": "balanced"
}
```

- `textbook_context` may be empty: when retrieve finds nothing, pass its empty `content` through and you get `grounded: false` back with no AI call. Long context is accepted and trimmed on the server. It comes from `POST /api/textbook/retrieve`: `data.content` becomes `textbook_context` and `data.sources` is passed through unchanged. For `topic`, send the student's own question when there is one (for example "What is active transport?"), and `data.topic` (the section heading) otherwise. Sending only the heading makes the AI explain the whole section instead of answering the question; this was found in the 2026-12-31 integration run.
- `learning_level`: `beginner`, `intermediate`, `advanced` (default `beginner`).
- `language_balance`: `malayalam_heavy`, `balanced`, `english_heavy` (default `balanced`). Added beyond the team document so the adaptive rules have something to change.
- Quiz and offline-pack requests also take `num_questions` (1 to 10, default 5) and `short_answer_count` (default 1, not above `num_questions`).

### Endpoints

| Endpoint | Returns (`data`) |
|---|---|
| `POST /api/learning/explain` | `topic, explanation_ml, key_terms[{english, malayalam, definition}], summary[], examples[], sources[], grounded, language_balance` |
| `POST /api/learning/summarise` | `topic, summary[], key_points[], takeaway, sources[], grounded` |
| `POST /api/learning/examples` | `topic, examples[{title, steps[], takeaway}], concept_visual, sources[], grounded` |
| `POST /api/learning/quiz/generate` | `topic, questions[], sources[], grounded` |
| `POST /api/learning/quiz/evaluate` | `topic, score_percent, correct_count, total, results[], adaptation` |
| `POST /api/learning/adapt` (`{score_percent}`) | `score_percent, language_balance, learning_level, extra_examples, rule` (no AI call) |
| `POST /api/learning/offline-pack` | `pack_version, generated_at, topic, language_balance, learning_level, explanation, examples, quiz, sources` |
| `POST /api/speech/transcribe` (raw audio as the body, `Content-Type: audio/wav`) | `text, language` |
| `POST /api/speech/synthesize` (`{text, voice?}`) | `audio_base64, mime_type ("audio/wav"), sample_rate` |

Errors: 422 invalid request, 503 server has no `GEMINI_API_KEY`, 502 the AI call failed or returned unusable output.

### Things the frontend must handle

- `grounded: false` means the textbook context did not support the topic. `sources` is then empty, and an ungrounded quiz or examples response has no questions or examples. Show a "not covered in the textbook text we found" message, never a citation.
- Citations: `sources` can list the same `page` and `paragraph_id` more than once, because each entry is one matched chunk and a long paragraph is split into several chunks with different `text`. Group by `(page, paragraph_id)` when showing citation badges.
- Textbook upload (changed in PR #2): `POST /api/textbook/upload` returns 409 when a page number overlaps pages already uploaded (a PDF reserves one number per page, shown as `page_count` in `GET /api/textbook/{chapter_id}`), and 400 for a PDF whose pages cannot be read. `POST /api/textbook/process` returns 409 if the same chapter is already being processed. A page uploaded during processing is kept, and the chapter's status goes back to `uploaded`, so process it again.
- `concept_visual` is a structured concept map: `{type: "concept_map", title, nodes[{id, label_en, label_ml}], edges[{source, target, label}]}`. The frontend draws it. There are no generated images.
- Quiz questions: `type` is `mcq` (`options[]`, `correct_index`) or `short` (`model_answer`). Each has `question` (English), `question_ml`, and `explanation_ml`. The answer key is in the payload, so offline quizzes work.
- To evaluate, send the same `questions` back plus `answers[{question_id, selected_index | answer_text}]`. The server keeps no state. Question ids must be unique (do not merge two quizzes, both start at `q1`), and each question is answered at most once. The response `adaptation` says which `language_balance` and `learning_level` to use for the next `explain` call.
- The offline pack contains no audio. While online, call `/api/speech/synthesize` and cache the base64 WAV next to the pack in IndexedDB.
- Voice input (changed on 2026-12-24): POST the recording as the raw request body, not multipart, with `Content-Type: audio/wav` (mp3, aac, ogg, flac and aiff are also accepted). Browser MediaRecorder output (`audio/webm` in Chrome, `audio/mp4` in Safari) is not a documented Gemini audio type and gets 415, so encode the recording to WAV in the browser first (Web Audio API; 16 kHz mono keeps 30 seconds under 1 MB). Max 10 MB. The server reads it into memory only and never stores it.

## 3. Open questions (need an answer from the person named)

1. Karthika and Rio: who does the glue between retrieve and explain? Proposal: the frontend maps `retrieve.data.content` to `textbook_context` in one small function (`topic`, `sources` pass through). Option for later: I add a backend endpoint that takes `chapter_id` and a query and does retrieve plus explain in one call.
2. Karthika: is PaddleOCR small enough for the host we choose? (Your module uses RapidOCR by default, which is light. Please confirm the memory use on the free host.)
3. Rio: is the envelope and field naming above workable for your mocks? Tell me before you build many components on it.
4. Everyone: confirm the `learning_level` and `language_balance` values.

## 4. Ownership and rules for merging cleanly

One FastAPI app, three owners:

| Area | Owner | Path |
|---|---|---|
| FastAPI app, `main.py`, CORS, shared envelope, textbook routes | Karthika | `backend/app/main.py`, `backend/app/schemas.py`, `backend/app/textbook/` |
| Learning and speech routes | Ashwin | `backend/app/learning/` |
| Frontend | Rio | `frontend/` (suggested) |

Rules:

- Do not edit another person's folder without telling them first. This applies to coding agents too: if a task seems to need a change in someone else's folder, stop and report it instead.
- Do not change a contract shape (field names, types, envelope) without telling every module owner it affects.
- Do not wait for another module. Build against fixtures and mocks, then swap in the real API.
- Never commit secrets. Keep API keys in environment variables and `backend/.env`, which is gitignored. The key variable for both backend modules is `GEMINI_API_KEY`.
- Never claim a response is textbook-supported unless the supporting source was actually retrieved. Return the source ids you were given.
- Voice recordings are not stored anywhere, ever.
- Keep `main` working. Use short-lived branches and pull requests into `main`. Branches per the team document: `feature/textbook-intelligence` (Karthika), `feature/ai-learning-engine` (Ashwin), `feature/student-ui` (Rio).
- Commit small, with plain messages that describe the change.

## 5. Instructions for coding agents

If you are a coding agent working for Karthika or Rio:

1. Read this file, then `backend/app/learning/schemas.py` and `backend/app/learning/README.md`, before generating anything that touches the learning API.
2. Stay inside your owner's folder (section 4). Do not refactor, reformat, rename or delete files under `backend/app/learning/`.
3. Do not invent new fields in the contract. If you need one, report it to your human owner as a request for Ashwin.
4. For the frontend: mock each endpoint in section 2 using exactly the shapes in `schemas.py`, wrapped in the envelope. Handle `success: false`, loading states, `grounded: false`, and 502/503 errors. Render `sources` as returned; never fabricate references. Malayalam text needs a font with Malayalam support (for example Noto Sans Malayalam), and `key_terms[].english` must stay visible next to the Malayalam meaning.
5. For the textbook backend: keep `/api/textbook/retrieve` output as in section 3.4 of the team document inside the shared envelope.
6. Tests must pass offline. Do not add tests that call paid external APIs. Use the fake in `backend/tests/learning_fakes.py` for anything that needs the model.
7. Do not add secrets, keys or recordings to the repo. If you see one, stop and tell your human owner.
8. Before reporting work as done, run the checks in section 6 and report the real result, including failures.

## 6. How to run it

From the `backend` folder:

```
python -m venv .venv
.venv/Scripts/activate            # Windows (Git Bash: source .venv/Scripts/activate)
pip install -r requirements-textbook.txt -r requirements-learning.txt
pytest                            # whole backend, expect all passing, no key needed
uvicorn app.main:app --reload     # Swagger at http://localhost:8000/docs
```

To try the AI routes for real, copy `.env.example` to `.env` and set `GEMINI_API_KEY`. Then `python scripts/smoke_live.py` (from `backend/`) runs every endpoint once against live Gemini (about 20 billed calls). If a call returns 502 with a 404 in the logs, the model id is not available to your key; set `GEMINI_MODEL` (and `GEMINI_TTS_MODEL` for speech) to one it can use.

## 7. Proposals that are NOT decided yet

These are my suggestions from research. Nothing here is agreed until all three of us say so.

- Speech: Gemini is used for both speech-to-text and text-to-speech, because it is a single key and Malayalam is listed as supported. The code sits behind the `LLM` interface in `gemini.py`, so AI4Bharat models could be swapped in. AI4Bharat is not a requirement for our problem statement.
- Hosting, all free: frontend on Vercel or Cloudflare Pages; backend as one Docker app on a Hugging Face Space; a laptop running the backend behind a Cloudflare Tunnel as the demo backup. Free tiers with 512 MB RAM (for example Render) may be too small for OCR plus FAISS. Free-tier limits change, so check each provider's current page first.
- Deploy a hello-world backend early so hosting surprises appear before Dec 30. HTTPS is required for the PWA and the microphone.
- Malayalam output has been produced live (explanations keep English terms with Malayalam glosses, for example "Cell Membrane (കോശസ്തരം)"), but its fluency and scientific accuracy have not been reviewed by a Malayalam reader yet. Someone who reads Malayalam should review samples before the demo.

## 8. Timeline reminder

From the team document: integration is Dec 30 to 31, final fixes Jan 1 to 2. Until Dec 29 everyone works against fixtures and mocks, so contract disagreements found late cost the most. Please reply to the open questions in section 3.
