"""Thin OpenAI REST client (httpx) implementing the same `LLM` interface as GeminiClient.

Chosen with AI_PROVIDER=openai. Errors subclass GeminiError so the routers map them to
502/503 exactly as before. The API key is read from the environment only and sent as a
bearer token; it is never logged.
"""

import json
import logging
import time
from typing import Callable, Optional, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .config import OpenAIConfig
from .gemini import GeminiError, GeminiNotConfigured, _strip_fences

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_RETRY_STATUS = {429, 500, 502, 503, 504}

# File names OpenAI's transcription endpoint accepts, by the audio types the router allows.
_AUDIO_FILENAMES = {
    "audio/wav": "audio.wav",
    "audio/mp3": "audio.mp3",
    "audio/aac": "audio.m4a",
    "audio/ogg": "audio.ogg",
    "audio/flac": "audio.flac",
    "audio/aiff": "audio.wav",
}


class OpenAIError(GeminiError):
    """The OpenAI service failed or returned something unusable."""


class OpenAINotConfigured(GeminiNotConfigured):
    """No OPENAI_API_KEY is set."""


class OpenAIClient:
    def __init__(
        self,
        config: OpenAIConfig,
        http: Optional[httpx.Client] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not config.api_key:
            raise OpenAINotConfigured("OPENAI_API_KEY is not set.")
        self.config = config
        self._http = http
        self._sleep = sleep

    # --- low level -----------------------------------------------------------

    def _post(self, path: str, *, json_body: Optional[dict] = None, files=None, data=None) -> httpx.Response:
        url = f"{self.config.base_url}{path}"
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        last_error = "unknown error"
        response = None
        for attempt in range(3):
            response = None
            try:
                kwargs = {"headers": headers, "json": json_body, "files": files, "data": data}
                if self._http is not None:
                    response = self._http.post(url, timeout=self.config.timeout_seconds, **kwargs)
                else:
                    with httpx.Client(timeout=self.config.timeout_seconds) as client:
                        response = client.post(url, **kwargs)
            except httpx.HTTPError as exc:
                last_error = f"network error: {exc.__class__.__name__}"
            else:
                if response.status_code == 200:
                    return response
                last_error = f"HTTP {response.status_code}"
                if response.status_code not in _RETRY_STATUS:
                    raise OpenAIError(f"OpenAI request failed ({last_error}).")
            if attempt < 2:
                self._sleep(self._retry_delay(response, attempt))
        if response is not None and response.status_code == 429:
            raise OpenAIError("The AI service is busy (rate limit reached). Please try again in a minute.")
        raise OpenAIError(f"OpenAI request failed after retries ({last_error}).")

    @staticmethod
    def _retry_delay(response: Optional[httpx.Response], attempt: int) -> float:
        if response is not None and response.status_code == 429:
            retry_after = response.headers.get("retry-after", "")
            try:
                return min(float(retry_after), 10.0)
            except ValueError:
                return 2.0 * (attempt + 1)
        return 0.5 * (attempt + 1)

    @staticmethod
    def _json(response: httpx.Response) -> dict:
        try:
            payload = response.json()
        except ValueError as exc:
            raise OpenAIError("The AI service returned an unreadable response.") from exc
        if not isinstance(payload, dict):
            raise OpenAIError("The AI service returned an unreadable response.")
        return payload

    # --- text / JSON ------------------------------------------------------------

    def _chat_json(self, *, system: str, prompt: str) -> str:
        body = {
            "model": self.config.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "max_completion_tokens": self.config.max_output_tokens,
        }
        if self.config.reasoning_effort:
            body["reasoning_effort"] = self.config.reasoning_effort
        payload = self._json(self._post("/chat/completions", json_body=body))
        choices = payload.get("choices") or []
        if not choices:
            raise OpenAIError("The AI service returned no result.")
        choice = choices[0]
        if choice.get("finish_reason") == "length":
            raise OpenAIError("The AI response was cut off. Raise OPENAI_MAX_OUTPUT_TOKENS.")
        message = choice.get("message") or {}
        if message.get("refusal"):
            raise OpenAIError("The AI service declined the request.")
        content = (message.get("content") or "").strip()
        if not content:
            raise OpenAIError("The AI service returned an empty response.")
        return content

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
        for _ in range(2):
            text = self._chat_json(system=system, prompt=attempt_prompt)
            try:
                parsed = model.model_validate(json.loads(_strip_fences(text)))
                if check is not None:
                    check(parsed)
                return parsed
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                problem = str(exc)[:500]
                logger.warning("OpenAI output rejected: %s", problem)
                attempt_prompt = (
                    f"{base_prompt}\n\nYour previous answer was rejected: {problem}\n"
                    "Fix the problem and return the corrected JSON only."
                )
        raise OpenAIError("The AI service returned content that did not match the expected format.")

    # --- speech ------------------------------------------------------------------

    def transcribe(self, audio: bytes, mime_type: str) -> str:
        filename = _AUDIO_FILENAMES.get(mime_type, "audio.wav")
        data = {
            "model": self.config.stt_model,
            "response_format": "json",
            "prompt": (
                "A Plus One student in Kerala asking a science question in Malayalam, often with English "
                "science words. Write Malayalam in Malayalam script and English words in English."
            ),
        }
        payload = self._json(
            self._post("/audio/transcriptions", files={"file": (filename, audio, mime_type)}, data=data)
        )
        return str(payload.get("text") or "").strip()

    def synthesize(self, text: str, voice: Optional[str] = None) -> bytes:
        """Return a complete WAV file."""
        body = {
            "model": self.config.tts_model,
            "voice": voice or self.config.tts_voice,
            "input": text,
            "response_format": "wav",
        }
        # The older tts-1 models do not accept instructions; the gpt-4o TTS models do.
        if self.config.tts_instructions and not self.config.tts_model.startswith("tts-1"):
            body["instructions"] = self.config.tts_instructions
        audio = self._post("/audio/speech", json_body=body).content
        if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
            raise OpenAIError("The AI service returned audio that is not a WAV file.")
        return audio
