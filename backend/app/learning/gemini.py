"""Thin Gemini REST client (httpx), plus the interface the services depend on.

Services depend on the `LLM` protocol, so tests use a fake and never touch the
network. The API key is read from the environment only and sent as a header.
"""

import base64
import binascii
import io
import json
import logging
import re
import time
import wave
from typing import Callable, Optional, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .config import LearningConfig

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_RETRY_STATUS = {429, 500, 502, 503, 504}

# Audio types Gemini documents for inline audio. Browsers' default MediaRecorder
# output (audio/webm in Chrome, audio/mp4 in Safari) is not on this list, so the
# frontend should encode the recording as WAV before uploading.
SUPPORTED_AUDIO = {
    "audio/wav": "audio/wav",
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/mp3": "audio/mp3",
    "audio/mpeg": "audio/mp3",
    "audio/aiff": "audio/aiff",
    "audio/x-aiff": "audio/aiff",
    "audio/aac": "audio/aac",
    "audio/ogg": "audio/ogg",
    "audio/flac": "audio/flac",
    "audio/x-flac": "audio/flac",
}


class GeminiError(Exception):
    """The AI service failed or returned something unusable."""


class GeminiNotConfigured(GeminiError):
    """No GEMINI_API_KEY is set."""


class LLM(Protocol):
    def generate_json(
        self,
        *,
        system: str,
        prompt: str,
        model: type[T],
        check: Optional[Callable[[T], None]] = None,
    ) -> T: ...

    def transcribe(self, audio: bytes, mime_type: str) -> str: ...

    def synthesize(self, text: str, voice: Optional[str] = None) -> bytes:
        """Return a complete WAV file."""
        ...


def _strip_fences(text: str) -> str:
    text = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL)
    return match.group(1) if match else text


def pcm_to_wav(pcm: bytes, sample_rate: int = 24000) -> bytes:
    """Wrap raw 16-bit mono PCM (what Gemini TTS returns) in a WAV container."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return buffer.getvalue()


def audio_to_wav(audio: bytes, mime_type: str) -> bytes:
    """Return a WAV file whatever the TTS model sent.

    Models differ (checked live 2026-12-25): gemini-3.8-flash-lite-tts returns a complete
    WAV ("audio/wav"), others return raw 16-bit PCM ("audio/L16;codec=pcm;rate=24000").
    Wrapping a WAV again would add a second header and play as noise."""
    mime = mime_type.lower()
    if audio[:4] == b"RIFF" and audio[8:12] == b"WAVE":
        return audio
    if "wav" in mime:
        raise GeminiError("The AI service returned audio labelled WAV that is not a WAV file.")
    if "l16" in mime or "pcm" in mime or not mime:
        match = re.search(r"rate=(\d+)", mime)
        return pcm_to_wav(audio, int(match.group(1)) if match else 24000)
    raise GeminiError(f"The AI service returned an unsupported audio format ({mime_type}).")


class GeminiClient:
    def __init__(
        self,
        config: LearningConfig,
        http: Optional[httpx.Client] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not config.api_key:
            raise GeminiNotConfigured("GEMINI_API_KEY is not set.")
        self.config = config
        self._http = http
        self._sleep = sleep

    # --- low level -----------------------------------------------------------

    def _post(self, model: str, body: dict) -> dict:
        url = f"{self.config.base_url}/models/{model}:generateContent"
        headers = {"x-goog-api-key": self.config.api_key, "Content-Type": "application/json"}
        last_error = "unknown error"
        response = None
        for attempt in range(3):
            response = None
            try:
                if self._http is not None:
                    response = self._http.post(url, headers=headers, json=body, timeout=self.config.timeout_seconds)
                else:
                    with httpx.Client(timeout=self.config.timeout_seconds) as client:
                        response = client.post(url, headers=headers, json=body)
            except httpx.HTTPError as exc:
                last_error = f"network error: {exc.__class__.__name__}"
            else:
                if response.status_code == 200:
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        raise GeminiError("The AI service returned an unreadable response.") from exc
                    if not isinstance(payload, dict):
                        raise GeminiError("The AI service returned an unreadable response.")
                    return payload
                last_error = f"HTTP {response.status_code}"
                if response.status_code not in _RETRY_STATUS:
                    raise GeminiError(f"Gemini request failed ({last_error}).")
            if attempt < 2:
                self._sleep(self._retry_delay(response, attempt))
        if response is not None and response.status_code == 429:
            raise GeminiError("The AI service is busy (rate limit reached). Please try again in a minute.")
        raise GeminiError(f"Gemini request failed after retries ({last_error}).")

    @staticmethod
    def _retry_delay(response: Optional[httpx.Response], attempt: int) -> float:
        """Short waits for server errors; longer ones for rate limits (429), which live
        testing showed need more than a second to clear. Retry-After is honoured, capped."""
        if response is not None and response.status_code == 429:
            retry_after = response.headers.get("retry-after", "")
            if retry_after.isdigit():
                return min(float(retry_after), 10.0)
            return 2.0 * (attempt + 1)
        return 0.5 * (attempt + 1)

    @staticmethod
    def _parts(payload: dict) -> list[dict]:
        feedback = payload.get("promptFeedback") or {}
        if feedback.get("blockReason"):
            raise GeminiError(f"Request was blocked by the AI service ({feedback['blockReason']}).")
        candidates = payload.get("candidates") or []
        if not candidates:
            raise GeminiError("The AI service returned no result.")
        candidate = candidates[0]
        if candidate.get("finishReason") == "MAX_TOKENS":
            raise GeminiError("The AI response was cut off (MAX_TOKENS). Raise GEMINI_MAX_OUTPUT_TOKENS.")
        parts = (candidate.get("content") or {}).get("parts") or []
        if not parts:
            raise GeminiError("The AI service returned an empty response.")
        return parts

    def _add_thinking(self, generation_config: dict) -> None:
        if self.config.thinking_level is not None:
            generation_config["thinkingConfig"] = {"thinkingLevel": self.config.thinking_level}
        elif self.config.thinking_budget is not None:
            generation_config["thinkingConfig"] = {"thinkingBudget": self.config.thinking_budget}

    # --- text / JSON ------------------------------------------------------------

    def _generate_text(self, *, system: str, prompt: str, json_mode: bool, model: Optional[str] = None) -> str:
        generation_config: dict = {"maxOutputTokens": self.config.max_output_tokens, "temperature": 0.4}
        self._add_thinking(generation_config)
        if json_mode:
            generation_config["responseMimeType"] = "application/json"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }
        payload = self._post(model or self.config.model, body)
        return "".join(part.get("text", "") for part in self._parts(payload)).strip()

    def generate_json(
        self,
        *,
        system: str,
        prompt: str,
        model: type[T],
        check: Optional[Callable[[T], None]] = None,
    ) -> T:
        """Ask for JSON, validate it against `model`, and retry once with the error."""
        schema = json.dumps(model.model_json_schema(), ensure_ascii=False)
        base_prompt = f"{prompt}\n\nReturn ONLY one JSON object that matches this JSON Schema:\n{schema}"
        attempt_prompt = base_prompt
        last_problem = ""
        for _ in range(2):
            text = self._generate_text(system=system, prompt=attempt_prompt, json_mode=True)
            try:
                parsed = model.model_validate(json.loads(_strip_fences(text)))
                if check is not None:
                    check(parsed)
                return parsed
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_problem = str(exc)[:500]
                logger.warning("Gemini output rejected: %s", last_problem)
                attempt_prompt = (
                    f"{base_prompt}\n\nYour previous answer was rejected: {last_problem}\n"
                    "Fix the problem and return the corrected JSON only."
                )
        raise GeminiError("The AI service returned content that did not match the expected format.")

    # --- speech ------------------------------------------------------------------

    def transcribe(self, audio: bytes, mime_type: str) -> str:
        body = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                "Transcribe this audio exactly. The speaker is most likely a student speaking "
                                "Malayalam and may use English science words. Write Malayalam in Malayalam script "
                                "and English words in English. Return only the transcript, nothing else. "
                                "If there is no speech, return an empty string."
                            )
                        },
                        {"inlineData": {"mimeType": mime_type, "data": base64.b64encode(audio).decode("ascii")}},
                    ],
                }
            ],
            "generationConfig": {"temperature": 0.0, "maxOutputTokens": 4096},
        }
        self._add_thinking(body["generationConfig"])
        payload = self._post(self.config.stt_model, body)
        return "".join(part.get("text", "") for part in self._parts(payload)).strip()

    def synthesize(self, text: str, voice: Optional[str] = None) -> bytes:
        speech_config: dict = {
            "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice or self.config.tts_voice}}
        }
        if self.config.tts_language:
            speech_config["languageCode"] = self.config.tts_language
        body = {
            "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech_config},
        }
        payload = self._post(self.config.tts_model, body)
        for part in self._parts(payload):
            inline = part.get("inlineData")
            if inline and inline.get("data"):
                try:
                    audio = base64.b64decode(inline["data"], validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise GeminiError("The AI service returned unreadable audio.") from exc
                return audio_to_wav(audio, inline.get("mimeType", ""))
        raise GeminiError("The AI service returned no audio.")
