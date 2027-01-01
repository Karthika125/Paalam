"""HTTP routes for /api/learning/* and /api/speech/* (Developer 2).

Responses use the shared {success, data, error} envelope from app.schemas.
AI_PROVIDER picks OpenAI or Gemini (TTS_PROVIDER can differ for speech).
AI service failures become 502, a missing key becomes 503.
"""

import base64
import io
import logging
import wave

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.schemas import Envelope, ok

from .config import OpenAIConfig, ai_provider, get_learning_config, tts_provider
from .gemini import SUPPORTED_AUDIO, GeminiClient, GeminiError, GeminiNotConfigured, LLM
from .openai_client import OpenAIClient
from .schemas import (
    AdaptRequest,
    AdaptResponse,
    ExamplesResponse,
    ExplainResponse,
    LearningRequest,
    OfflinePack,
    OfflinePackRequest,
    QuizEvaluateRequest,
    QuizEvaluateResponse,
    QuizGenerateRequest,
    QuizResponse,
    SummariseResponse,
    SynthesizeRequest,
    SynthesizeResponse,
    TranscribeResponse,
)
from .service import LearningService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/learning", tags=["learning"])
speech_router = APIRouter(prefix="/api/speech", tags=["speech"])


def _client_for(provider: str) -> LLM:
    if provider == "openai":
        return OpenAIClient(OpenAIConfig())
    return GeminiClient(get_learning_config())


class _SplitSpeech:
    """Text and transcription from one provider, speech synthesis from another
    (TTS_PROVIDER differs from AI_PROVIDER, for example to keep Gemini's Malayalam voice)."""

    def __init__(self, main: LLM, speech: LLM) -> None:
        self._main = main
        self._speech = speech

    def generate_json(self, **kwargs):
        return self._main.generate_json(**kwargs)

    def transcribe(self, audio: bytes, mime_type: str) -> str:
        return self._main.transcribe(audio, mime_type)

    def synthesize(self, text: str, voice=None) -> bytes:
        return self._speech.synthesize(text, voice)


def get_llm() -> LLM:
    """Dependency factory: the client for AI_PROVIDER (OpenAI or Gemini). Tests override this with a fake."""
    try:
        main = _client_for(ai_provider())
        speech_provider = tts_provider()
        if speech_provider != ai_provider():
            return _SplitSpeech(main, _client_for(speech_provider))
        return main
    except GeminiNotConfigured as exc:
        raise HTTPException(status_code=503, detail="The AI service is not configured on the server.") from exc


def get_service(llm: LLM = Depends(get_llm)) -> LearningService:
    return LearningService(llm, max_context_chars=get_learning_config().max_context_chars)


def _run(call):
    try:
        return ok(call())
    except GeminiError as exc:
        logger.warning("AI service error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/explain", response_model=Envelope[ExplainResponse])
def explain(req: LearningRequest, service: LearningService = Depends(get_service)):
    return _run(lambda: service.explain(req))


@router.post("/summarise", response_model=Envelope[SummariseResponse])
def summarise(req: LearningRequest, service: LearningService = Depends(get_service)):
    return _run(lambda: service.summarise(req))


@router.post("/examples", response_model=Envelope[ExamplesResponse])
def examples(req: LearningRequest, service: LearningService = Depends(get_service)):
    return _run(lambda: service.examples(req))


@router.post("/quiz/generate", response_model=Envelope[QuizResponse])
def quiz_generate(req: QuizGenerateRequest, service: LearningService = Depends(get_service)):
    return _run(lambda: service.quiz_generate(req))


@router.post("/quiz/evaluate", response_model=Envelope[QuizEvaluateResponse])
def quiz_evaluate(req: QuizEvaluateRequest, service: LearningService = Depends(get_service)):
    return _run(lambda: service.quiz_evaluate(req))


@router.post("/adapt", response_model=Envelope[AdaptResponse])
def adapt_route(req: AdaptRequest):
    # Pure rules, no AI call, so it works without a Gemini key.
    return ok(LearningService.adapt(req.score_percent))


@router.post("/offline-pack", response_model=Envelope[OfflinePack])
def offline_pack(req: OfflinePackRequest, service: LearningService = Depends(get_service)):
    return _run(lambda: service.offline_pack(req))


# --- speech ----------------------------------------------------------------------------


_TRANSCRIBE_BODY = {
    "requestBody": {
        "required": True,
        "description": "Raw audio bytes as the request body (not multipart). Content-Type must be the audio type.",
        "content": {mime: {"schema": {"type": "string", "format": "binary"}} for mime in sorted(set(SUPPORTED_AUDIO.values()))},
    }
}


@speech_router.post("/transcribe", response_model=Envelope[TranscribeResponse], openapi_extra=_TRANSCRIBE_BODY)
async def transcribe(request: Request, llm: LLM = Depends(get_llm)):
    """Voice question to text.

    The body is the raw recording (for example `Content-Type: audio/wav`). It is
    read from the stream into memory only, never written to disk, and the size
    limit is enforced while reading. Browser MediaRecorder output (webm/mp4) is
    not a documented Gemini input type: encode the recording as WAV first."""
    config = get_learning_config()
    limit = config.max_audio_mb * 1024 * 1024
    raw_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    mime = SUPPORTED_AUDIO.get(raw_type)
    if mime is None:
        raise HTTPException(
            status_code=415,
            detail="Send WAV, MP3, AAC, OGG, FLAC or AIFF audio. Convert browser webm/mp4 recordings to WAV first.",
        )
    too_large = f"Audio is larger than {config.max_audio_mb} MB."
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise HTTPException(status_code=413, detail=too_large)

    buffer = bytearray()
    async for chunk in request.stream():
        buffer.extend(chunk)
        if len(buffer) > limit:
            raise HTTPException(status_code=413, detail=too_large)
    if not buffer:
        raise HTTPException(status_code=400, detail="The audio is empty.")

    audio = bytes(buffer)
    buffer.clear()
    try:
        # The Gemini call blocks, so run it off the event loop.
        text = await run_in_threadpool(llm.transcribe, audio, mime)
    except GeminiError as exc:
        logger.warning("AI service error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ok(TranscribeResponse(text=text))


@speech_router.post("/synthesize", response_model=Envelope[SynthesizeResponse])
def synthesize(req: SynthesizeRequest, llm: LLM = Depends(get_llm)):
    def build() -> SynthesizeResponse:
        wav = llm.synthesize(req.text, req.voice)
        try:
            with wave.open(io.BytesIO(wav)) as reader:
                sample_rate = reader.getframerate()
        except (wave.Error, EOFError) as exc:
            raise GeminiError("The AI service returned audio that is not a valid WAV file.") from exc
        return SynthesizeResponse(audio_base64=base64.b64encode(wav).decode("ascii"), sample_rate=sample_rate)

    return _run(build)
