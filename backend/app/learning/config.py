"""Configuration for the learning and speech modules (environment variables only)."""

from dataclasses import dataclass, field
import os

from dotenv import load_dotenv

from app.textbook.config import BACKEND_ROOT

load_dotenv(BACKEND_ROOT / ".env")


def _env(name: str, default: str) -> str:
    return os.getenv(name, default).strip() or default


@dataclass
class LearningConfig:
    """Gemini settings. Model ids are configurable because available ids change.

    GEMINI_MODEL, GEMINI_TTS_MODEL and GEMINI_STT_MODEL defaults are NOT yet
    validated against a live key. Set them in backend/.env if a call returns 404."""

    api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    model: str = field(default_factory=lambda: _env("GEMINI_MODEL", "gemini-2.5-flash"))
    tts_model: str = field(default_factory=lambda: _env("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts"))
    stt_model: str = field(default_factory=lambda: _env("GEMINI_STT_MODEL", os.getenv("GEMINI_MODEL", "gemini-2.5-flash")))
    tts_voice: str = field(default_factory=lambda: _env("GEMINI_TTS_VOICE", "Kore"))
    base_url: str = field(
        default_factory=lambda: _env("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta")
    )
    timeout_seconds: float = field(default_factory=lambda: float(_env("GEMINI_TIMEOUT_SECONDS", "60")))
    # Malayalam script is token-heavy; a low cap truncates JSON and breaks parsing.
    max_output_tokens: int = field(default_factory=lambda: int(_env("GEMINI_MAX_OUTPUT_TOKENS", "8192")))
    max_audio_mb: int = field(default_factory=lambda: int(_env("SPEECH_MAX_AUDIO_MB", "10")))


def get_learning_config() -> LearningConfig:
    """Fresh config reflecting current environment variables."""
    return LearningConfig()
