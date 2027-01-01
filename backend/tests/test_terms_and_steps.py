"""Consistent Malayalam terms across views (glossary) and no double step numbers (live 2027-01-01)."""

import pytest
from fastapi.testclient import TestClient

from app.learning.prompts import SYSTEM
from app.learning.router import get_llm
from app.learning.service import _without_step_number
from app.main import app
from tests.learning_fakes import EXPLAIN_JSON, QUESTIONS_JSON, REQUEST, FakeLLM

client = TestClient(app)

GLOSSARY = [
    {"english": "Active transport", "malayalam": "സജീവ കടത്തൽ"},
    {"english": "ATP", "malayalam": "എടിപി"},
]


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def examples_draft(steps=None, nodes=None):
    nodes = nodes or [
        {"id": "a", "label_en": "Active Transport", "label_ml": "സജീവ ഗതാഗതം"},
        {"id": "b", "label_en": "Sodium potassium pump", "label_ml": "സോഡിയം പൊട്ടാസ്യം പമ്പ്"},
    ]
    return {
        "context_sufficient": True,
        "examples": [{"title": "ചായ അരിപ്പ", "steps": steps or ["1. ചായ അരിക്കുന്നു.", "2. Membrane ഇതുപോലെയാണ്."]}],
        "concept_visual": {
            "type": "concept_map",
            "title": "Active transport",
            "nodes": nodes,
            "edges": [{"source": "a", "target": "b", "label": "seen in"}],
        },
    }


# --- double numbering ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("1. ചായ അരിക്കുന്നു.", "ചായ അരിക്കുന്നു."),  # seen live: shown as "1  1. ..."
        ("2) ATP-യിൽ നിന്നുള്ള energy", "ATP-യിൽ നിന്നുള്ള energy"),
        ("(3) Sodium pump", "Sodium pump"),
        ("Step 1: Imagine a tea strainer", "Imagine a tea strainer"),
        ("ഘട്ടം 2: ചായ അരിക്കുന്നു", "ചായ അരിക്കുന്നു"),
    ],
)
def test_model_step_numbers_are_removed(step, expected):
    assert _without_step_number(step) == expected


@pytest.mark.parametrize(
    "step",
    ["1.5 times more energy is needed", "3-4 molecules move", "10 molecules cross the membrane", "1.", "Energy 1. is used"],
)
def test_numbers_that_are_content_are_kept(step):
    assert _without_step_number(step) == step


def test_examples_endpoint_returns_steps_without_numbers_and_prompt_says_so():
    llm = FakeLLM({"_ExamplesDraft": examples_draft()})
    app.dependency_overrides[get_llm] = lambda: llm
    data = client.post("/api/learning/examples", json=REQUEST).json()["data"]
    assert data["examples"][0]["steps"] == ["ചായ അരിക്കുന്നു.", "Membrane ഇതുപോലെയാണ്."]
    assert "without a number or bullet" in llm.prompts[0]
    assert "numbered steps" not in llm.prompts[0]


# --- consistent terms --------------------------------------------------------------------


def test_system_prompt_asks_for_standard_terms_and_no_invented_translations():
    assert "standard Malayalam term" in SYSTEM
    assert "instead of inventing a one-word translation" in SYSTEM


def test_glossary_is_put_in_the_prompt_only_when_sent():
    llm = FakeLLM({"_SummaryDraft": {"context_sufficient": True, "summary": ["കോശം."], "key_points": ["കോശം."]}})
    app.dependency_overrides[get_llm] = lambda: llm
    client.post("/api/learning/summarise", json=REQUEST)
    client.post("/api/learning/summarise", json={**REQUEST, "glossary": GLOSSARY})
    assert "Use exactly these Malayalam words" not in llm.prompts[0]
    assert "Use exactly these Malayalam words" in llm.prompts[1]
    assert "Active transport = സജീവ കടത്തൽ; ATP = എടിപി" in llm.prompts[1]


def test_offline_pack_passes_the_glossary_to_every_part():
    llm = FakeLLM({"_QuizDraft": QUESTIONS_JSON, "_ExplainDraft": EXPLAIN_JSON, "_ExamplesDraft": examples_draft()})
    app.dependency_overrides[get_llm] = lambda: llm
    res = client.post("/api/learning/offline-pack", json={**REQUEST, "glossary": GLOSSARY, "num_questions": 2,
                                                          "short_answer_count": 1})
    assert res.status_code == 200
    assert len(llm.prompts) == 3
    assert all("Active transport = സജീവ കടത്തൽ" in prompt for prompt in llm.prompts)
    nodes = res.json()["data"]["examples"]["concept_visual"]["nodes"]
    assert nodes[0]["label_ml"] == "സജീവ കടത്തൽ"


def test_concept_map_uses_the_glossary_words_case_insensitively():
    llm = FakeLLM({"_ExamplesDraft": examples_draft()})
    app.dependency_overrides[get_llm] = lambda: llm
    nodes = client.post("/api/learning/examples", json={**REQUEST, "glossary": GLOSSARY}).json()["data"][
        "concept_visual"]["nodes"]
    labels = {node["label_en"]: node["label_ml"] for node in nodes}
    assert labels["Active Transport"] == "സജീവ കടത്തൽ"  # was "സജീവ ഗതാഗതം" ("active traffic")
    assert labels["Sodium potassium pump"] == "സോഡിയം പൊട്ടാസ്യം പമ്പ്"  # not in the glossary: unchanged


def test_without_a_glossary_the_concept_map_is_untouched():
    llm = FakeLLM({"_ExamplesDraft": examples_draft()})
    app.dependency_overrides[get_llm] = lambda: llm
    nodes = client.post("/api/learning/examples", json=REQUEST).json()["data"]["concept_visual"]["nodes"]
    assert nodes[0]["label_ml"] == "സജീവ ഗതാഗതം"


def test_glossary_is_limited_to_30_terms():
    too_many = [{"english": f"term {i}", "malayalam": "പദം"} for i in range(31)]
    app.dependency_overrides[get_llm] = lambda: FakeLLM({})
    assert client.post("/api/learning/summarise", json={**REQUEST, "glossary": too_many}).status_code == 422
