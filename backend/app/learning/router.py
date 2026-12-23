"""HTTP routes for /api/learning/* and /api/speech/* (Developer 2).

Responses use the shared {success, data, error} envelope from app.schemas.
Gemini failures become 502, a missing key becomes 503.
"""

import base64
import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.schemas import Envelope, ok

from .config import get_learning_config
from .gemini import GeminiClient, GeminiError, GeminiNotConfigured, LLM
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


def get_llm() -> LLM:
    """Dependency factory. Tests override this with a fake."""
    try:
        return GeminiClient(get_learning_config())
    except GeminiNotConfigured as exc:
        raise HTTPException(status_code=503, detail="The AI service is not configured on the server.") from exc


def get_service(llm: LLM = Depends(get_llm)) -> LearningService:
    return LearningService(llm)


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


@speech_router.post("/transcribe", response_model=Envelope[TranscribeResponse])
async def transcribe(file: UploadFile = File(..., description="Short voice recording (webm, ogg, mp3, wav, m4a)"),
                     llm: LLM = Depends(get_llm)):
    """Voice question to text. The recording is processed in memory and never stored."""
    config = get_learning_config()
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if not mime.startswith("audio/"):
        raise HTTPException(status_code=415, detail="Upload an audio file.")
    audio = await file.read(config.max_audio_mb * 1024 * 1024 + 1)
    if not audio:
        raise HTTPException(status_code=400, detail="The audio file is empty.")
    if len(audio) > config.max_audio_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"Audio is larger than {config.max_audio_mb} MB.")
    return _run(lambda: TranscribeResponse(text=llm.transcribe(audio, mime)))


@speech_router.post("/synthesize", response_model=Envelope[SynthesizeResponse])
def synthesize(req: SynthesizeRequest, llm: LLM = Depends(get_llm)):
    def build() -> SynthesizeResponse:
        wav = llm.synthesize(req.text, req.voice)
        return SynthesizeResponse(audio_base64=base64.b64encode(wav).decode("ascii"))

    return _run(build)
