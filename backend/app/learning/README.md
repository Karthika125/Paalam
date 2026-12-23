# Learning and speech module (Developer 2)

Owns `/api/learning/*` and `/api/speech/*`. All responses use the shared `{success, data, error}` envelope from `app/schemas.py`. Routers are mounted in `app/main.py`.

## Files

- `schemas.py`: every request and response contract.
- `gemini.py`: small Gemini REST client (httpx) and the `LLM` interface the services depend on. Retries 429/5xx, retries invalid JSON once, wraps TTS audio into WAV.
- `service.py`: the learning logic (explain, summarise, examples, quiz, evaluation, offline pack).
- `adaptive.py`: rule-based language balance from quiz score (below 40 / 40 to 70 / above 70). Thresholds are prototype values, edit the two constants.
- `prompts.py`: prompt templates. They tell the model to use only the supplied textbook context.
- `config.py`: environment settings.
- `router.py`: the HTTP routes (`router` and `speech_router`).

## Endpoints

| Endpoint | Input | Output (`data`) | Uses AI |
|---|---|---|---|
| `POST /api/learning/explain` | LearningRequest | ExplainResponse | yes |
| `POST /api/learning/summarise` | LearningRequest | SummariseResponse | yes |
| `POST /api/learning/examples` | LearningRequest | ExamplesResponse (worked examples + concept visual) | yes |
| `POST /api/learning/quiz/generate` | QuizGenerateRequest | QuizResponse | yes |
| `POST /api/learning/quiz/evaluate` | QuizEvaluateRequest | QuizEvaluateResponse (includes `adaptation`) | only for short answers |
| `POST /api/learning/adapt` | `{score_percent}` | AdaptResponse | no |
| `POST /api/learning/offline-pack` | OfflinePackRequest | OfflinePack | yes (3 calls in parallel) |
| `POST /api/speech/transcribe` | multipart `file` (audio) | `{text, language}` | yes |
| `POST /api/speech/synthesize` | `{text, voice?}` | `{audio_base64, mime_type, sample_rate}` (WAV) | yes |

Errors: 422 bad request, 503 no `GEMINI_API_KEY` on the server, 502 the AI call failed or returned unusable output.

## Rules the code enforces

- `sources` in every response are copied from the request. The model cannot add or change them.
- If the model says the textbook context does not support the topic, `grounded` is `false` and `sources` is empty.
- An explanation with no Malayalam script is rejected and regenerated.
- Quiz answers: the client sends the questions back to `/quiz/evaluate`, so the server keeps no state. MCQs are scored without AI.
- Voice recordings are processed in memory and never written to disk.

## Environment (backend/.env, never committed)

`GEMINI_API_KEY` (required for AI routes), `GEMINI_MODEL`, `GEMINI_TTS_MODEL`, `GEMINI_STT_MODEL`, `GEMINI_TTS_VOICE`, `GEMINI_MAX_OUTPUT_TOKENS`, `SPEECH_MAX_AUDIO_MB`. Model id defaults have not been checked against a live key yet.

## Run and test

```
cd backend
uvicorn app.main:app --reload     # docs at http://localhost:8000/docs
pytest                            # tests use a fake model, no key or network needed
```
