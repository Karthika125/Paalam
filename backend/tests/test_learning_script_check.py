import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.learning.config import LearningConfig
from app.learning.gemini import GeminiClient
from app.learning.router import get_llm
from app.learning.schemas import KeyTerm
from app.learning.script_check import problems_in_text, repair_and_check, repair_text
from app.learning.prompts import SYSTEM
from app.learning.service import _ExplainDraft, _is_mainly_malayalam, _without_greeting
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
        "α-helix, β-sheet, ΔG, 5 µm, 1 Å",  # Greek letters and symbols used in science
        "Schrödinger, naïve",  # accented Latin letters in names
        "H₂O, CO₂, 10⁻³ m",  # sub- and superscript digits are not letters
        "ൽ ൻ ർ ൾ ൺ ൿ ഊർജ്ജം",  # chillu letters and conjuncts
    ],
)
def test_valid_mixed_text_is_not_flagged(text):
    assert problems_in_text(text) == []
    assert repair_text(text) == text


@pytest.mark.parametrize(
    ("text", "word"),
    [
        ("Здесь lipids-ൽ (ഇവിടെ ലിപിഡുകളിൽ)", "Здесь"),  # seen live: Russian "here"
        ("नमस्ते, cell membrane", "नमस्ते"),  # Devanagari, vowel signs kept in the word
        ("இது cell membrane", "இது"),  # Tamil
        ("细胞 membrane", "细胞"),  # Chinese
    ],
)
def test_words_in_other_scripts_are_reported(text, word):
    problems = problems_in_text(text)
    assert len(problems) == 1
    assert f"'{word}'" in problems[0]


def test_foreign_word_output_is_rejected_so_the_client_regenerates():
    broken = {**EXPLAIN_JSON, "explanation_ml": "Здесь lipids-ൽ polar heads പുറത്തേക്ക് നോക്കുന്നു."}
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExplainDraft": broken})
    with pytest.raises(ValueError, match="another language"):
        client.post("/api/learning/explain", json=REQUEST)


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


# --- greetings and the student's question (integration run 2026-12-31) ---------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ഹലോ! Cell Membrane എല്ലാ കോശങ്ങളെയും പൊതിയുന്നു.", "Cell Membrane എല്ലാ കോശങ്ങളെയും പൊതിയുന്നു."),
        ("ഹലോ കൂട്ടുകാരേ, നമുക്ക് Cell Membrane പഠിക്കാം.", "നമുക്ക് Cell Membrane പഠിക്കാം."),
        ("Hello! Let us study the Cell Membrane.", "Let us study the Cell Membrane."),
    ],
)
def test_opening_greeting_is_removed(text, expected):
    assert _without_greeting(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Hydrogen bonds hold the strands together.",  # starts like "hi"/"h" but is not a greeting
        "Cell Membrane (കോശസ്തരം) കോശത്തെ പൊതിയുന്നു. ഹലോ!",  # only an opening greeting is removed
        "ഹലോ!",  # nothing left after the greeting, so keep the text
    ],
)
def test_text_without_an_opening_greeting_is_kept(text):
    assert _without_greeting(text) == text


def test_explain_endpoint_removes_the_greeting():
    greeted = {**EXPLAIN_JSON, "explanation_ml": "ഹലോ കൂട്ടുകാരേ, Cell Membrane കോശത്തെ പൊതിയുന്നു."}
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExplainDraft": greeted})
    data = client.post("/api/learning/explain", json=REQUEST).json()["data"]
    assert data["explanation_ml"] == "Cell Membrane കോശത്തെ പൊതിയുന്നു."


def test_prompts_focus_on_the_question_and_forbid_greetings_and_extra_claims():
    llm = FakeLLM({"_ExplainDraft": EXPLAIN_JSON})
    app.dependency_overrides[get_llm] = lambda: llm
    client.post("/api/learning/explain", json={**REQUEST, "topic": "What is active transport?"})
    assert "Topic or student's question: What is active transport?" in llm.prompts[0]
    assert "Focus on this topic or question" in llm.prompts[0]
    assert "Do not greet the student" in SYSTEM
    assert "Do not add general knowledge" in SYSTEM
    assert "Never mention \"the context\"" in SYSTEM


# --- balanced recap must be Malayalam, not English with glosses (live run 2026-12-31) --


@pytest.mark.parametrize(
    "sentence",
    [  # real balanced output that read well, including the lowest-scoring ones
        "Active transport-ന് ഉദാഹരണമാണ് sodium potassium pump.",
        "Plasma membrane-ന്റെ ഒരു പ്രധാന function ആണ് transport of molecules across it.",
        "Fluid nature cell growth (കോശ വളർച്ച), secretion, cell division എന്നിവയ്ക്ക് വളരെ പ്രധാനമാണ്.",
        "Plasma membrane എന്നത് selectively permeable (തിരഞ്ഞെടുത്തവയെ മാത്രം കടത്തിവിടുന്ന) ഒന്നാണ്.",
    ],
)
def test_balanced_malayalam_sentences_with_english_terms_count_as_malayalam(sentence):
    assert _is_mainly_malayalam(sentence)


@pytest.mark.parametrize(
    "sentence",
    [  # the recap seen live: English sentences with Malayalam only in brackets
        "Active transport (സജീവ കടത്തൽ) is seen in the sodium potassium pump (സോഡിയം പൊട്ടാസ്യം പമ്പ്).",
        "Plasma membrane (പ്ലാസ്മ സ്തരം) helps in the transport of molecules across it.",
        "Movement against the gradient needs energy from ATP [ഊർജ്ജം].",
        # one Malayalam word outside brackets in an otherwise English sentence (1 of 14 words)
        "Movement against the concentration gradient needs energy from ATP and is called active transport ആണ്.",
        "",
    ],
)
def test_english_sentences_with_bracketed_glosses_do_not_count(sentence):
    assert not _is_mainly_malayalam(sentence)


GLOSSED_RECAP = [
    "Movement against the gradient needs energy from ATP and is called active transport (സജീവ കടത്തൽ).",
    "Active transport (സജീവ കടത്തൽ) is seen in the sodium potassium pump (സോഡിയം പൊട്ടാസ്യം പമ്പ്).",
    "Plasma membrane (പ്ലാസ്മ സ്തരം) helps in the transport of molecules across it.",
]


def test_balanced_explain_with_glossed_english_recap_is_regenerated():
    draft = {**EXPLAIN_JSON, "summary": GLOSSED_RECAP}
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExplainDraft": draft})
    with pytest.raises(ValueError, match="only in brackets"):
        client.post("/api/learning/explain", json=REQUEST)


def test_english_heavy_explain_may_have_an_english_recap():
    draft = {**EXPLAIN_JSON, "summary": GLOSSED_RECAP}
    app.dependency_overrides[get_llm] = lambda: FakeLLM({"_ExplainDraft": draft})
    res = client.post("/api/learning/explain", json={**REQUEST, "language_balance": "english_heavy"})
    assert res.status_code == 200


def test_summary_prompts_say_bracketed_glosses_do_not_count():
    llm = FakeLLM({"_ExplainDraft": EXPLAIN_JSON})
    app.dependency_overrides[get_llm] = lambda: llm
    client.post("/api/learning/explain", json=REQUEST)
    assert "does not make an English sentence Malayalam" in llm.prompts[0]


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
