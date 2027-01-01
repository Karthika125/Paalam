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
| `POST /api/speech/transcribe` | raw audio body, `Content-Type: audio/wav` (or mp3, aac, ogg, flac, aiff) | `{text, language}` | yes |
| `POST /api/speech/synthesize` | `{text, voice?}` | `{audio_base64, mime_type, sample_rate}` (WAV) | yes |

Errors: 422 bad request, 503 no `GEMINI_API_KEY` on the server, 502 the AI call failed or returned unusable output.

## Rules the code enforces

- `sources` in every response are copied from the request. The model cannot add or change them.
- If the model says the textbook context does not support the topic, `grounded` is `false` and `sources` is empty. Ungrounded quizzes and examples come back empty.
- Empty `textbook_context` (retrieve found nothing) returns `grounded: false` immediately, with no AI call. Long context is trimmed to `LEARNING_MAX_CONTEXT_CHARS`.
- A quiz must have exactly the requested number of questions and short answers, or it is regenerated once and then fails with 502.
- Question ids sent to `/quiz/evaluate` must be unique, and each question answered at most once.
- Requests may include `glossary`: up to 30 `{english, malayalam}` pairs, normally the explanation's key terms. Summary, examples, concept map and quiz then use exactly those Malayalam words, and concept-map labels are set from it in code, so a term keeps one Malayalam word across screens. The model's own step numbers ("1. ", "Step 1:") are removed, since the app numbers steps.
- An explanation with no Malayalam script is rejected and regenerated.
- Malayalam script is checked in every AI answer (`script_check.py`): underscores between syllables are removed, and Latin letters inside a Malayalam word (for example "കോEll") cause one regeneration. Both glitches were seen live with `gemini-3.5-flash-lite`; a script rule in every prompt now prevents them in most runs.
- Words in any script other than Malayalam and English also cause one regeneration (seen live: the Russian word "Здесь" in a Malayalam sentence). Greek letters, µ, Å, accented names and H₂O-style digits are allowed.
- A greeting at the start of an explanation ("ഹലോ കൂട്ടുകാരേ,", "Hello!") is removed, and the prompts ask for no greetings and no claims beyond the context.
- `topic` may be the student's question; the prompts tell the model to focus on it and use the rest of the context only where it helps.
- Outside `english_heavy` mode, summaries, key points and worked-example steps must be mainly Malayalam, or the answer is regenerated once. A sentence counts as Malayalam when at least a quarter of its words outside brackets are Malayalam, so an English sentence with only a bracketed gloss ("Active transport (സജീവ കടത്തൽ) is seen in ...") does not count, while balanced sentences that keep English terms do. A duplicated "Takeaway:" label from the model is removed.
- Rate limits (429) wait longer before retrying (Gemini's `Retry-After`, capped at 10 s) and end with a clear "busy, try again" message.
- Quiz answers: the client sends the questions back to `/quiz/evaluate`, so the server keeps no state. MCQs are scored without AI.
- Voice recordings are read from the request stream into memory, never written to disk, and the size limit is enforced while reading. The Gemini call runs in a worker thread so it never blocks the server.
- Browser recorders produce webm (Chrome) or mp4 (Safari), which are not documented Gemini audio types, so they get 415. The frontend should encode the recording as WAV (16 kHz mono keeps 30 seconds under 1 MB).

## Environment (backend/.env, never committed)

`AI_PROVIDER` (`openai` or `gemini`; empty means OpenAI when `OPENAI_API_KEY` is set, otherwise Gemini), `TTS_PROVIDER` (speech output; empty follows `AI_PROVIDER`), `OPENAI_API_KEY`, `OPENAI_MODEL` (default `gpt-5.4-mini`), `OPENAI_STT_MODEL` (`gpt-4o-transcribe`), `OPENAI_TTS_MODEL` (`gpt-4o-mini-tts`), `OPENAI_TTS_VOICE`, `OPENAI_TTS_INSTRUCTIONS` (default asks for a Kerala Malayalam accent), `OPENAI_REASONING_EFFORT` (default `low`; `off` for models without it), `OPENAI_MAX_OUTPUT_TOKENS`, `GEMINI_API_KEY` (required when Gemini is used), `GEMINI_MODEL`, `GEMINI_TTS_MODEL`, `GEMINI_STT_MODEL`, `GEMINI_TTS_VOICE`, `GEMINI_TTS_LANGUAGE` (default `ml-IN`; without it speech had an English accent; `off` sends none), `GEMINI_MAX_OUTPUT_TOKENS`, `GEMINI_THINKING_BUDGET` (default `off` = not sent; a number only for models that accept it), `GEMINI_THINKING_LEVEL` (Gemini 3 models: `minimal`, `low`, `medium`, `high`; default `off`; used instead of the budget when set), `LEARNING_MAX_CONTEXT_CHARS`, `SPEECH_MAX_AUDIO_MB`.

Defaults checked against a live key on 2026-12-25:
- Text and speech-to-text: `gemini-3.5-flash-lite` (2 to 7 s per call). `gemini-2.5-flash` is retired for new keys (404). `gemini-3.8-flash` works but took 30 to 45 s per call. `gemini-3.5-flash-lite` rejects `thinkingBudget: 0`, which is why nothing is sent by default.
- Text-to-speech: `gemini-3.8-flash-lite-tts` (about 5 s). It returns a WAV file; other TTS models return raw PCM, and both are handled. `gemini-2.5-flash-preview-tts` returned no audio for longer mixed Malayalam and English text.

Live check: `python scripts/smoke_live.py` calls every endpoint for real (about 20 billed calls), including a page image through OCR, retrieve and explain.

## Run and test

```
cd backend
uvicorn app.main:app --reload     # docs at http://localhost:8000/docs
pytest                            # tests use a fake model, no key or network needed
```
