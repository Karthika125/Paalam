import base64
import io
import json
import wave

import httpx
import pytest
from pydantic import BaseModel

from app.learning.config import LearningConfig
from app.learning.gemini import GeminiClient, GeminiError, GeminiNotConfigured, pcm_to_wav


class Answer(BaseModel):
    value: int


def make_client(handler, *, key="test-key"):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    config = LearningConfig(api_key=key, model="m-text", tts_model="m-tts", stt_model="m-stt")
    return GeminiClient(config, http=http, sleep=lambda _s: None)


def text_reply(text, finish="STOP"):
    return httpx.Response(
        200, json={"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}]}
    )


def test_requires_api_key():
    with pytest.raises(GeminiNotConfigured):
        GeminiClient(LearningConfig(api_key=""))


def test_generate_json_sends_key_header_and_json_mode_and_parses_fences():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers["x-goog-api-key"]
        seen["body"] = json.loads(request.content)
        return text_reply('```json\n{"value": 7}\n```')

    result = make_client(handler).generate_json(system="sys", prompt="p", model=Answer)
    assert result.value == 7
    assert seen["url"].endswith("/models/m-text:generateContent")
    assert seen["key"] == "test-key"
    assert "test-key" not in seen["url"]
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "sys"
    assert "JSON Schema" in seen["body"]["contents"][0]["parts"][0]["text"]


def test_invalid_json_is_retried_once_with_the_error_then_succeeds():
    calls = []

    def handler(request):
        calls.append(json.loads(request.content)["contents"][0]["parts"][0]["text"])
        return text_reply("not json" if len(calls) == 1 else '{"value": 1}')

    assert make_client(handler).generate_json(system="s", prompt="p", model=Answer).value == 1
    assert len(calls) == 2
    assert "rejected" in calls[1]


def test_invalid_json_twice_raises():
    with pytest.raises(GeminiError):
        make_client(lambda r: text_reply('{"value": "x"}')).generate_json(system="s", prompt="p", model=Answer)


def test_check_failure_triggers_retry():
    replies = iter(['{"value": 1}', '{"value": 2}'])

    def check(parsed):
        if parsed.value < 2:
            raise ValueError("too small")

    client = make_client(lambda r: text_reply(next(replies)))
    assert client.generate_json(system="s", prompt="p", model=Answer, check=check).value == 2


def test_retries_transient_status_then_succeeds():
    statuses = iter([429, 503])

    def handler(request):
        status = next(statuses, 200)
        return httpx.Response(status) if status != 200 else text_reply('{"value": 3}')

    assert make_client(handler).generate_json(system="s", prompt="p", model=Answer).value == 3


def test_rate_limit_waits_longer_and_honours_retry_after():
    waits = []
    statuses = iter([httpx.Response(429, headers={"Retry-After": "3"}), httpx.Response(429)])

    def handler(request):
        return next(statuses, None) or text_reply('{"value": 5}')

    http = httpx.Client(transport=httpx.MockTransport(handler))
    config = LearningConfig(api_key="k", model="m")
    client = GeminiClient(config, http=http, sleep=waits.append)
    assert client.generate_json(system="s", prompt="p", model=Answer).value == 5
    assert waits == [3.0, 4.0]  # Retry-After, then 2 s x attempt


def test_retry_after_is_capped_and_persistent_rate_limit_has_a_clear_message():
    waits = []
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429, headers={"Retry-After": "120"})))
    client = GeminiClient(LearningConfig(api_key="k", model="m"), http=http, sleep=waits.append)
    with pytest.raises(GeminiError, match="busy"):
        client.generate_json(system="s", prompt="p", model=Answer)
    assert waits == [10.0, 10.0]


def test_server_errors_keep_short_waits():
    waits = []
    statuses = iter([httpx.Response(503)])
    http = httpx.Client(transport=httpx.MockTransport(lambda r: next(statuses, None) or text_reply('{"value": 1}')))
    client = GeminiClient(LearningConfig(api_key="k", model="m"), http=http, sleep=waits.append)
    client.generate_json(system="s", prompt="p", model=Answer)
    assert waits == [0.5]


def test_permanent_error_is_not_retried():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(400, json={"error": {"message": "secret detail"}})

    with pytest.raises(GeminiError) as info:
        make_client(handler).generate_json(system="s", prompt="p", model=Answer)
    assert len(calls) == 1
    assert "secret detail" not in str(info.value)


def test_truncated_output_is_reported_clearly():
    with pytest.raises(GeminiError, match="MAX_TOKENS"):
        make_client(lambda r: text_reply('{"value":', finish="MAX_TOKENS")).generate_json(
            system="s", prompt="p", model=Answer
        )


def test_blocked_prompt_is_an_error():
    handler = lambda r: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(GeminiError, match="blocked"):
        make_client(handler).generate_json(system="s", prompt="p", model=Answer)


def test_transcribe_sends_inline_audio():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return text_reply("  കോശം  ")

    text = make_client(handler).transcribe(b"abc", "audio/webm")
    assert text == "കോശം"
    assert seen["url"].endswith("/models/m-stt:generateContent")
    inline = seen["body"]["contents"][0]["parts"][1]["inlineData"]
    assert inline == {"mimeType": "audio/webm", "data": base64.b64encode(b"abc").decode()}


def test_synthesize_wraps_pcm_in_wav():
    pcm = b"\x00\x01" * 100
    reply = {
        "candidates": [
            {"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}
        ]
    }
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=reply)

    wav = make_client(handler).synthesize("hello", voice="Puck")
    assert seen["body"]["generationConfig"]["responseModalities"] == ["AUDIO"]
    assert seen["body"]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Puck"
    with wave.open(io.BytesIO(wav)) as f:
        assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, 24000)
        assert f.readframes(100) == pcm


def _speech_config_sent(monkeypatch, language_env):
    """Build a client with GEMINI_TTS_LANGUAGE set (or unset) and return the speechConfig it sends."""
    if language_env is None:
        monkeypatch.delenv("GEMINI_TTS_LANGUAGE", raising=False)
    else:
        monkeypatch.setenv("GEMINI_TTS_LANGUAGE", language_env)
    reply = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;rate=24000",
                                                                  "data": base64.b64encode(b"\x00\x00").decode()}}]}}]}
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=reply)

    make_client(handler).synthesize("ഹലോ")
    return seen["body"]["generationConfig"]["speechConfig"]


def test_speech_is_requested_in_malayalam_by_default(monkeypatch):
    # Without it the model read Malayalam with an English accent (live check 2027-01-01).
    assert _speech_config_sent(monkeypatch, None)["languageCode"] == "ml-IN"


def test_speech_language_can_be_changed_or_turned_off(monkeypatch):
    assert _speech_config_sent(monkeypatch, "en-IN")["languageCode"] == "en-IN"
    assert "languageCode" not in _speech_config_sent(monkeypatch, "off")


def test_unreadable_200_body_is_a_gemini_error():
    handler = lambda r: httpx.Response(200, content=b"<html>proxy error</html>")
    with pytest.raises(GeminiError, match="unreadable"):
        make_client(handler).generate_json(system="s", prompt="p", model=Answer)


def test_bad_base64_audio_is_a_gemini_error():
    reply = {"candidates": [{"content": {"parts": [{"inlineData": {"data": "not base64!!"}}]}}]}
    with pytest.raises(GeminiError, match="unreadable audio"):
        make_client(lambda r: httpx.Response(200, json=reply)).synthesize("hi")


def test_no_thinking_setting_is_sent_by_default(monkeypatch):
    # gemini-3.5-flash-lite rejects thinkingBudget 0 with a 400, so nothing is sent unless configured.
    monkeypatch.delenv("GEMINI_THINKING_BUDGET", raising=False)
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return text_reply('{"value": 1}')

    config = LearningConfig(api_key="k")
    assert config.thinking_budget is None
    client = GeminiClient(config, http=httpx.Client(transport=httpx.MockTransport(handler)))
    client.generate_json(system="s", prompt="p", model=Answer)
    client.transcribe(b"a", "audio/wav")
    for body in bodies:
        assert "thinkingConfig" not in body["generationConfig"]


def test_thinking_budget_is_sent_when_configured(monkeypatch):
    monkeypatch.setenv("GEMINI_THINKING_BUDGET", "0")
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return text_reply('{"value": 1}')

    config = LearningConfig(api_key="k")
    GeminiClient(config, http=httpx.Client(transport=httpx.MockTransport(handler))).generate_json(
        system="s", prompt="p", model=Answer
    )
    assert seen["body"]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}


def test_thinking_setting_can_be_omitted(monkeypatch):
    monkeypatch.setenv("GEMINI_THINKING_BUDGET", "off")
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return text_reply('{"value": 1}')

    config = LearningConfig(api_key="k")
    assert config.thinking_budget is None
    GeminiClient(config, http=httpx.Client(transport=httpx.MockTransport(handler))).generate_json(
        system="s", prompt="p", model=Answer
    )
    assert "thinkingConfig" not in seen["body"]["generationConfig"]


def test_blank_model_env_falls_back_for_speech_to_text(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "")
    monkeypatch.delenv("GEMINI_STT_MODEL", raising=False)
    config = LearningConfig(api_key="k")
    assert config.model == "gemini-3.5-flash-lite"
    assert config.stt_model == "gemini-3.5-flash-lite"


def test_tts_model_that_returns_wav_is_not_wrapped_twice():
    wav = pcm_to_wav(b"\x00\x01" * 50, 22050)
    reply = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode()}}]}}]}
    out = make_client(lambda r: httpx.Response(200, json=reply)).synthesize("hi")
    assert out == wav
    with wave.open(io.BytesIO(out)) as f:
        assert f.getframerate() == 22050


def test_pcm_sample_rate_is_taken_from_the_mime_type():
    pcm = b"\x00\x01" * 50
    reply = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/l16; rate=16000; channels=1", "data": base64.b64encode(pcm).decode()}}]}}]}
    out = make_client(lambda r: httpx.Response(200, json=reply)).synthesize("hi")
    with wave.open(io.BytesIO(out)) as f:
        assert f.getframerate() == 16000
        assert f.readframes(50) == pcm


def test_audio_labelled_wav_that_is_not_wav_is_an_error():
    reply = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(b"junk").decode()}}]}}]}
    with pytest.raises(GeminiError, match="not a WAV"):
        make_client(lambda r: httpx.Response(200, json=reply)).synthesize("hi")


def test_synthesize_without_audio_raises():
    with pytest.raises(GeminiError, match="no audio"):
        make_client(lambda r: text_reply("only text")).synthesize("hi")
