"""OpenAI client, OpenAI embeddings and the AI_PROVIDER / TTS_PROVIDER switch.
All network calls go to httpx.MockTransport; no key or network is needed."""

import io
import json
import wave

import httpx
import numpy as np
import pytest
from pydantic import BaseModel

from app.learning import router as learning_router
from app.learning.config import OpenAIConfig, ai_provider, tts_provider
from app.learning.gemini import GeminiClient, GeminiError, GeminiNotConfigured
from app.learning.openai_client import OpenAIClient
from app.textbook.config import TextbookConfig
from app.textbook.embeddings import (
    EmbeddingServiceError,
    GeminiEmbeddingService,
    LocalTfidfEmbeddingService,
    OpenAIEmbeddingService,
    build_embedding_service,
)


class Answer(BaseModel):
    text: str


def make_client(handler, **overrides):
    config = OpenAIConfig(api_key="sk-test", model="m-text", stt_model="m-stt", tts_model="m-tts", **overrides)
    return OpenAIClient(config, http=httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda _s: None)


def chat_reply(content, finish="stop"):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": finish}]})


def wav_bytes():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\x00\x00" * 10)
    return buf.getvalue()


# --- OpenAI client ----------------------------------------------------------------------


def test_requires_api_key():
    with pytest.raises(GeminiNotConfigured):
        OpenAIClient(OpenAIConfig(api_key=""))


def test_generate_json_sends_bearer_key_json_mode_and_validates():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return chat_reply('{"text": "കോശം"}')

    out = make_client(handler).generate_json(system="sys", prompt="p", model=Answer)
    assert out.text == "കോശം"
    assert seen["auth"] == "Bearer sk-test"
    assert seen["url"].endswith("/chat/completions")
    assert seen["body"]["model"] == "m-text"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["messages"][0] == {"role": "system", "content": "sys"}
    assert "JSON Schema" in seen["body"]["messages"][1]["content"]


def test_check_failure_is_retried_once_with_the_reason():
    prompts = []

    def handler(request):
        prompts.append(json.loads(request.content)["messages"][1]["content"])
        return chat_reply('{"text": "bad"}' if len(prompts) == 1 else '{"text": "good"}')

    def check(answer):
        if answer.text == "bad":
            raise ValueError("Malayalam text is corrupted")

    out = make_client(handler).generate_json(system="s", prompt="p", model=Answer, check=check)
    assert out.text == "good"
    assert "previous answer was rejected: Malayalam text is corrupted" in prompts[1]


def test_invalid_output_twice_raises_gemini_error_for_the_router():
    with pytest.raises(GeminiError, match="expected format"):
        make_client(lambda r: chat_reply("not json")).generate_json(system="s", prompt="p", model=Answer)


def test_cut_off_reply_is_an_error():
    with pytest.raises(GeminiError, match="cut off"):
        make_client(lambda r: chat_reply('{"text": "x"}', finish="length")).generate_json(
            system="s", prompt="p", model=Answer
        )


def test_rate_limit_is_retried_then_reported_clearly():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429, headers={"retry-after": "1"}, json={})

    with pytest.raises(GeminiError, match="rate limit"):
        make_client(handler).generate_json(system="s", prompt="p", model=Answer)
    assert len(calls) == 3


def test_reasoning_effort_is_sent_unless_off():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return chat_reply('{"text": "x"}')

    make_client(handler, reasoning_effort="low").generate_json(system="s", prompt="p", model=Answer)
    make_client(handler, reasoning_effort=None).generate_json(system="s", prompt="p", model=Answer)
    assert seen[0]["reasoning_effort"] == "low"
    assert "reasoning_effort" not in seen[1]


def test_transcribe_uploads_the_audio_as_a_file():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = request.content
        return httpx.Response(200, json={"text": " കോശസ്തരം എന്താണ്? "})

    text = make_client(handler).transcribe(b"RIFFdata", "audio/wav")
    assert text == "കോശസ്തരം എന്താണ്?"
    assert seen["url"].endswith("/audio/transcriptions")
    assert b'filename="audio.wav"' in seen["body"] and b"m-stt" in seen["body"] and b"RIFFdata" in seen["body"]


def test_synthesize_asks_for_wav_with_kerala_accent_instructions():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=wav_bytes())

    audio = make_client(handler).synthesize("ഹലോ")
    assert audio[:4] == b"RIFF"
    assert seen["body"]["response_format"] == "wav"
    assert seen["body"]["model"] == "m-tts"
    assert "Kerala" in seen["body"]["instructions"]


def test_tts1_models_get_no_instructions_and_non_wav_is_rejected():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=b"ID3 mp3 bytes")

    client = make_client(handler)
    client.config.tts_model = "tts-1"
    with pytest.raises(GeminiError, match="not a WAV"):
        client.synthesize("hi")
    assert "instructions" not in seen["body"]


# --- provider switch -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("env", "expected_ai", "expected_tts"),
    [
        ({}, "gemini", "gemini"),
        ({"OPENAI_API_KEY": "sk"}, "openai", "openai"),
        ({"OPENAI_API_KEY": "sk", "AI_PROVIDER": "gemini"}, "gemini", "gemini"),
        ({"AI_PROVIDER": "openai", "TTS_PROVIDER": "gemini"}, "openai", "gemini"),
    ],
)
def test_provider_selection(monkeypatch, env, expected_ai, expected_tts):
    for name in ("OPENAI_API_KEY", "AI_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert ai_provider() == expected_ai
    assert tts_provider() == expected_tts


def test_get_llm_builds_openai_and_can_keep_gemini_for_speech(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk")
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.delenv("TTS_PROVIDER", raising=False)
    assert isinstance(learning_router.get_llm(), OpenAIClient)

    monkeypatch.setenv("TTS_PROVIDER", "gemini")
    split = learning_router.get_llm()
    assert isinstance(split._main, OpenAIClient) and isinstance(split._speech, GeminiClient)


# --- OpenAI embeddings -----------------------------------------------------------------


def test_openai_embeddings_batch_keep_order_and_normalise():
    batches = []

    def handler(request):
        inputs = json.loads(request.content)["input"]
        batches.append(len(inputs))
        # Return out of order to check the index is respected.
        data = [{"index": i, "embedding": [float(i), 1.0]} for i in range(len(inputs))][::-1]
        return httpx.Response(200, json={"data": data})

    svc = OpenAIEmbeddingService(api_key="sk", client=httpx.Client(transport=httpx.MockTransport(handler)))
    vectors = svc.embed_documents([f"t{i}" for i in range(150)])
    assert batches == [100, 50]
    assert vectors.shape == (150, 2)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0)
    # Row i came back as [i, 1] before normalising, so rows must rise within each batch.
    assert vectors[0][0] == 0.0 and vectors[1][0] > 0.0 and vectors[99][0] > vectors[1][0]


def test_openai_embeddings_wait_out_a_rate_limit():
    calls, sleeps = [], []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "7"}, text="slow down")
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]})

    svc = OpenAIEmbeddingService(
        api_key="sk", client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=sleeps.append
    )
    assert svc.embed_query("cell").shape == (2,)
    assert sleeps == [7.0]


def test_openai_embeddings_persistent_failure_raises():
    svc = OpenAIEmbeddingService(
        api_key="sk",
        client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429, text="quota"))),
        sleep=lambda _s: None,
    )
    with pytest.raises(EmbeddingServiceError, match="after retries"):
        svc.embed_query("cell")


def test_auto_embedding_backend_prefers_openai_then_gemini_then_tfidf(monkeypatch):
    for name in ("OPENAI_API_KEY", "GEMINI_API_KEY", "TEXTBOOK_EMBEDDING_BACKEND"):
        monkeypatch.delenv(name, raising=False)
    assert isinstance(build_embedding_service(TextbookConfig()), LocalTfidfEmbeddingService)
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    assert isinstance(build_embedding_service(TextbookConfig()), GeminiEmbeddingService)
    monkeypatch.setenv("OPENAI_API_KEY", "sk")
    assert isinstance(build_embedding_service(TextbookConfig()), OpenAIEmbeddingService)
    # A chapter indexed with Gemini keeps using Gemini for its queries.
    assert isinstance(build_embedding_service(TextbookConfig(), backend_override="gemini"), GeminiEmbeddingService)
