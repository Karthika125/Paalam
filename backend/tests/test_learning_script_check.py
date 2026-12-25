import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.learning.config import LearningConfig
from app.learning.gemini import GeminiClient
from app.learning.router import get_llm
from app.learning.schemas import KeyTerm
from app.learning.script_check import problems_in_text, repair_and_check, repair_text
from app.learning.service import _ExplainDraft
from app.main import app
from tests.learning_fakes import EXPLAIN_JSON, REQUEST, FakeLLM

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


# --- detector (strings taken from live gemini-3.5-flash-lite output) -------------------


def test_underscores_between_syllables_are_removed():
    assert repair_text("കോ_ശ_സ്ത_ര_മി_ൽ") == "കോശസ്തരമിൽ"
    assert repair_text("ലി_പി_ഡു_കൾ") == "ലിപിഡുകൾ"


def test_underscores_elsewhere_are_kept():
    assert repair_text("snake_case and ATP_synthase") == "snake_case and ATP_synthase"


def test_latin_letters_inside_malayalam_words_are_reported():
    assert problems_in_text("Cell membrane (കോEll membrane - കോശസ്തരകം)")
    assert problems_in_text("കോen സ്ലില് മെംബ്രേൻ")


@pytest.mark.parametrize(
    "text",
    [
        "Cell Membrane (കോശസ്തരം)",
        "membrane-ൽ lipids ഉണ്ട്",
        "ATPയുടെ രൂപത്തിൽ",  # Malayalam suffix on an English word is normal
        "അപ്\u200cലോഡ് ചെയ്യുക",  # zero-width non-joiner inside a valid word
    ],
)
def test_valid_mixed_text_is_not_flagged(text):
    assert problems_in_text(text) == []
    assert repair_text(text) == text


def test_repair_and_check_fixes_nested_fields_in_place():
    draft = _ExplainDraft(
        context_sufficient=True,
        explanation_ml="കോ_ശം",
        key_terms=[KeyTerm(english="Cell", malayalam="കോ_ശം")],
        summary=["ലി_പി_ഡ്"],
    )
    repair_and_check(draft)
    assert draft.explanation_ml == "കോശം"
    assert draft.key_terms[0].malayalam == "കോശം"
    assert draft.summary == ["ലിപിഡ്"]


def test_repair_and_check_raises_for_mixed_script_anywhere():
    draft = _ExplainDraft(
        context_sufficient=True,
        explanation_ml="ശരി",
        key_terms=[KeyTerm(english="Cell", malayalam="കോEll")],
    )
    with pytest.raises(ValueError, match="corrupted"):
        repair_and_check(draft)


# --- wired into the endpoints ----------------------------------------------------------


def test_explain_returns_repaired_text():
    broken = {**EXPLAIN_JSON, "explanation_ml": "കോ_ശ_സ്ത_രം എന്നാൽ Cell Membrane."}
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExplainDraft": broken})
    data = client.post("/api/learning/explain", json=REQUEST).json()["data"]
    assert data["explanation_ml"] == "കോശസ്തരം എന്നാൽ Cell Membrane."


def test_corrupted_output_is_rejected_so_the_client_regenerates():
    broken = {**EXPLAIN_JSON, "summary": ["Cell membrane (കോEll membrane)"]}
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExplainDraft": broken})
    with pytest.raises(ValueError, match="corrupted"):
        client.post("/api/learning/explain", json=REQUEST)


def _examples(steps):
    return {"context_sufficient": True, "examples": [{"title": "Tea strainer", "steps": steps}]}


def test_balanced_examples_written_in_english_are_rejected():
    english = _examples(["1. Imagine a market gate.", "2. Similarly, the membrane is selective."])
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExamplesDraft": english})
    with pytest.raises(ValueError, match="mainly in Malayalam"):
        client.post("/api/learning/examples", json=REQUEST)


def test_balanced_examples_in_malayalam_pass_and_english_heavy_may_be_english():
    malayalam = _examples(["1. ചായ അരിക്കുമ്പോൾ ചായപ്പൊടി തടയപ്പെടുന്നു.", "2. Cell membrane ഇതുപോലെയാണ്."])
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExamplesDraft": malayalam})
    assert client.post("/api/learning/examples", json=REQUEST).status_code == 200

    english = _examples(["1. Imagine a tea strainer.", "2. The membrane works the same way."])
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExamplesDraft": english})
    res = client.post("/api/learning/examples", json={**REQUEST, "language_balance": "english_heavy"})
    assert res.status_code == 200


def test_duplicate_takeaway_label_is_removed():
    draft = {
        "context_sufficient": True,
        "examples": [
            {"title": "ചായ", "steps": ["1. ചായ അരിക്കുന്നു."], "takeaway": "Takeaway: Cell membrane ഒരു strainer പോലെ."},
            {"title": "എണ്ണ", "steps": ["1. എണ്ണയും വെള്ളവും."], "takeaway": "Lipids ഒരു bilayer ആണ്."},
        ],
    }
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExamplesDraft": draft})
    examples = client.post("/api/learning/examples", json=REQUEST).json()["data"]["examples"]
    assert examples[0]["takeaway"] == "Cell membrane ഒരു strainer പോലെ."
    assert examples[1]["takeaway"] == "Lipids ഒരു bilayer ആണ്."


def test_examples_prompt_spells_out_the_language_mix():
    llm = FakeLLM({"_ExamplesDraft": _examples(["1. ചായ."])})
    app.dependency_overrides[get_llm] = lambda: llm
    client.post("/api/learning/examples", json=REQUEST)
    assert "mainly in Malayalam script" in llm.prompts[0]
    assert "never insert underscores" in llm.prompts[0]


# --- thinking level -------------------------------------------------------------------


def test_thinking_level_is_sent_instead_of_budget(monkeypatch):
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "minimal")
    monkeypatch.setenv("GEMINI_THINKING_BUDGET", "0")
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"a": 1}'}]}}]})

    config = LearningConfig(api_key="k")
    client_ = GeminiClient(config, http=httpx.Client(transport=httpx.MockTransport(handler)))
    client_._generate_text(system="s", prompt="p", json_mode=True)
    assert seen["body"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "minimal"}
