"""Configuration for the learning and speech modules (environment variables only)."""

from dataclasses import dataclass, field
import os
from typing import Optional

from dotenv import load_dotenv

from app.textbook.config import BACKEND_ROOT

load_dotenv(BACKEND_ROOT / ".env")


DEFAULT_MODEL = "gemini-3.5-flash-lite"


def _env(name: str, default: str) -> str:
    return os.getenv(name, default).strip() or default


@dataclass
class LearningConfig:
    """Gemini settings. Model ids are configurable because available ids change.

    Defaults checked against a live key on 2026-12-25: gemini-2.5-flash is no longer
    available to new keys (404), Google suggests gemini-3.5-flash-lite, which answers in
    about 2 s. gemini-3.8-flash works but took 30 to 45 s per call, too slow for students."""

    api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    model: str = field(default_factory=lambda: _env("GEMINI_MODEL", DEFAULT_MODEL))
    # gemini-2.5-flash-preview-tts returned no audio for longer mixed Malayalam/English text
    # (finish reason OTHER); gemini-3.8-flash-lite-tts handled it in about 4 s.
    tts_model: str = field(default_factory=lambda: _env("GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts"))
    stt_model: str = field(default_factory=lambda: _env("GEMINI_STT_MODEL", _env("GEMINI_MODEL", DEFAULT_MODEL)))
    tts_voice: str = field(default_factory=lambda: _env("GEMINI_TTS_VOICE", "Kore"))
    # Without a language code the TTS model read mixed Malayalam/English text with an English
    # accent and garbled or skipped the Malayalam (checked live 2027-01-01). "ml-IN" gives
    # Malayalam speech with English terms said the Kerala way. "off" sends no language code.
    tts_language: Optional[str] = field(
        default_factory=lambda: None
        if _env("GEMINI_TTS_LANGUAGE", "ml-IN").lower() == "off"
        else _env("GEMINI_TTS_LANGUAGE", "ml-IN")
    )
    base_url: str = field(
        default_factory=lambda: _env("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta")
    )
    timeout_seconds: float = field(default_factory=lambda: float(_env("GEMINI_TIMEOUT_SECONDS", "60")))
    # Malayalam script is token-heavy; a low cap truncates JSON and breaks parsing.
    max_output_tokens: int = field(default_factory=lambda: int(_env("GEMINI_MAX_OUTPUT_TOKENS", "8192")))
    max_audio_mb: int = field(default_factory=lambda: int(_env("SPEECH_MAX_AUDIO_MB", "10")))
    # Not sent by default: gemini-3.5-flash-lite does not think unless asked and rejects
    # thinkingBudget: 0 with a 400. Set a number only for a model that accepts it (on 2.5
    # models thinking tokens count against maxOutputTokens and can cut replies off).
    thinking_budget: Optional[int] = field(default_factory=lambda: _thinking_budget())
    # Gemini 3 models take a thinking level instead ("minimal", "low", "medium", "high").
    # Used instead of thinking_budget when set. "off" sends nothing.
    thinking_level: Optional[str] = field(default_factory=lambda: _thinking_level())
    # Prompts are capped at this many characters of textbook context.
    max_context_chars: int = field(default_factory=lambda: int(_env("LEARNING_MAX_CONTEXT_CHARS", "16000")))


def _thinking_budget() -> Optional[int]:
    raw = os.getenv("GEMINI_THINKING_BUDGET", "off").strip().lower()
    if raw in {"", "off", "none"}:
        return None
    return int(raw)


def _thinking_level() -> Optional[str]:
    raw = os.getenv("GEMINI_THINKING_LEVEL", "off").strip().lower()
    return None if raw in {"", "off", "none"} else raw


def get_learning_config() -> LearningConfig:
    """Fresh config reflecting current environment variables."""
    return LearningConfig()
