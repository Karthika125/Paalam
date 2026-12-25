"""Fake model used by the learning tests so nothing touches the network."""

import asyncio
from typing import Callable, Optional

from app.learning.gemini import GeminiError, pcm_to_wav

FAKE_WAV = pcm_to_wav(b"\x00\x00" * 100, 22050)

REQUEST = {
    "topic": "Cell Membrane",
    "textbook_context": "The cell membrane is selectively permeable...",
    "sources": [{"page": 12, "paragraph_id": "p3", "text": "The cell membrane is selectively permeable."}],
    "learning_level": "beginner",
}

EXPLAIN_JSON = {
    "context_sufficient": True,
    "explanation_ml": "കോശത്തെ പൊതിഞ്ഞിരിക്കുന്ന നേർത്ത പാളിയാണ് Cell Membrane.",
    "key_terms": [{"english": "Cell Membrane", "malayalam": "കോശസ്തരം", "definition": "Outer layer of a cell"}],
    "summary": ["The cell membrane surrounds the cell."],
}

QUESTIONS_JSON = {
    "context_sufficient": True,
    "questions": [
        {
            "type": "mcq",
            "question": "What does the cell membrane do?",
            "question_ml": "കോശസ്തരം എന്താണ് ചെയ്യുന്നത്?",
            "options": ["Controls what enters the cell", "Makes energy", "Stores DNA", "Makes proteins"],
            "correct_index": 0,
            "explanation_ml": "കോശസ്തരം കോശത്തിലേക്കുള്ളവയെ നിയന്ത്രിക്കുന്നു.",
        },
        {
            "type": "short",
            "question": "What does selectively permeable mean?",
            "question_ml": "selectively permeable എന്നാൽ എന്ത്?",
            "model_answer": "Only some substances can pass through.",
            "explanation_ml": "ചില പദാർത്ഥങ്ങൾ മാത്രം കടന്നുപോകുന്നു.",
        },
    ],
}


class FakeLLM:
    """Returns canned dicts keyed by the draft model's name (order independent, so it is
    safe with the offline pack's parallel calls). Validates like the real client does."""

    def __init__(self, responses: Optional[dict] = None, error: Optional[Exception] = None) -> None:
        self.responses = {k: (list(v) if isinstance(v, list) else [v]) for k, v in (responses or {}).items()}
        self.error = error
        self.prompts: list[str] = []
        self.transcribed: list[tuple[int, str]] = []

    def generate_json(self, *, system, prompt, model, check: Optional[Callable] = None):
        if self.error:
            raise self.error
        self.prompts.append(prompt)
        queue = self.responses[model.__name__]
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        parsed = model.model_validate(item)
        if check is not None:
            check(parsed)
        return parsed

    def transcribe(self, audio: bytes, mime_type: str) -> str:
        if self.error:
            raise self.error
        self.transcribed.append((len(audio), mime_type))
        try:
            asyncio.get_running_loop()
            self.ran_on_event_loop = True  # a blocking call here would stall the whole server
        except RuntimeError:
            self.ran_on_event_loop = False
        return "കോശസ്തരം എന്നാൽ എന്ത്?"

    def synthesize(self, text: str, voice=None) -> bytes:
        if self.error:
            raise self.error
        return FAKE_WAV


def failing() -> FakeLLM:
    return FakeLLM(error=GeminiError("boom"))
