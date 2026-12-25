import base64

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.learning.router import get_llm
from app.main import app
from tests.learning_fakes import EXPLAIN_JSON, FAKE_WAV, QUESTIONS_JSON, REQUEST, FakeLLM, failing

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def use(llm) -> FakeLLM:
    app.dependency_overrides[get_llm] = lambda: llm
    return llm


def test_explain_passes_sources_through_and_wraps_envelope():
    use(FakeLLM({"_ExplainDraft": EXPLAIN_JSON}))
    res = client.post("/api/learning/explain", json=REQUEST)
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True and body["error"] is None
    data = body["data"]
    assert data["topic"] == "Cell Membrane"
    assert data["grounded"] is True
    assert data["sources"] == REQUEST["sources"]
    assert data["key_terms"][0]["english"] == "Cell Membrane"


def test_explain_prompt_contains_context_and_language_balance():
    llm = use(FakeLLM({"_ExplainDraft": EXPLAIN_JSON}))
    client.post("/api/learning/explain", json={**REQUEST, "language_balance": "english_heavy"})
    assert "selectively permeable" in llm.prompts[0]
    assert "mostly simple English" in llm.prompts[0]


def test_unsupported_context_returns_no_sources_and_not_grounded():
    unsupported = {"context_sufficient": False, "explanation_ml": "ലഭ്യമായ പാഠഭാഗത്ത് ഇത് ഇല്ല.", "summary": []}
    use(FakeLLM({"_ExplainDraft": unsupported}))
    data = client.post("/api/learning/explain", json=REQUEST).json()["data"]
    assert data["grounded"] is False
    assert data["sources"] == []


def test_model_cannot_inject_sources():
    sneaky = {**EXPLAIN_JSON, "sources": [{"page": 99, "paragraph_id": "p99"}]}
    use(FakeLLM({"_ExplainDraft": sneaky}))
    data = client.post("/api/learning/explain", json=REQUEST).json()["data"]
    assert data["sources"] == REQUEST["sources"]


@pytest.mark.parametrize("path", ["explain", "summarise", "examples", "quiz/generate"])
def test_empty_context_is_ungrounded_without_ai_call(path):
    # /api/textbook/retrieve returns content "" when nothing matched.
    llm = use(FakeLLM())
    res = client.post(f"/api/learning/{path}", json={**REQUEST, "textbook_context": "   "})
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["grounded"] is False
    assert data["sources"] == []
    assert llm.prompts == []


def test_long_context_is_accepted_and_trimmed_before_prompting(monkeypatch):
    monkeypatch.setenv("LEARNING_MAX_CONTEXT_CHARS", "1000")
    llm = use(FakeLLM({"_ExplainDraft": EXPLAIN_JSON}))
    long_context = "cell membrane " * 1500  # about 21000 characters, more than top_k=20 retrieval
    res = client.post("/api/learning/explain", json={**REQUEST, "textbook_context": long_context})
    assert res.status_code == 200
    assert len(llm.prompts[0]) < 3000


def test_invalid_request_is_422_envelope():
    use(FakeLLM())
    res = client.post("/api/learning/explain", json={**REQUEST, "topic": ""})
    assert res.status_code == 422
    assert res.json()["success"] is False


def test_ai_failure_is_502_envelope():
    use(failing())
    res = client.post("/api/learning/explain", json=REQUEST)
    assert res.status_code == 502
    assert res.json() == {"success": False, "data": None, "error": "boom"}


def test_missing_api_key_is_503(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    res = client.post("/api/learning/explain", json=REQUEST)
    assert res.status_code == 503
    assert res.json()["success"] is False


def test_summarise_and_examples():
    use(
        FakeLLM(
            {
                "_SummaryDraft": {
                    "context_sufficient": True,
                    "summary": ["ഇത് കോശത്തെ പൊതിയുന്നു."],
                    "key_points": ["ഇത് selectively permeable ആണ്"],
                    "takeaway": "It controls entry.",
                },
                "_ExamplesDraft": {
                    "context_sufficient": True,
                    "examples": [{"title": "A school gate", "steps": ["വിദ്യാർത്ഥികൾ മാത്രം അകത്ത് കടക്കുന്നു"]}],
                    "concept_visual": {
                        "title": "Membrane",
                        "nodes": [
                            {"id": "a", "label_en": "Cell membrane", "label_ml": "കോശസ്തരം"},
                            {"id": "b", "label_en": "Substances"},
                        ],
                        "edges": [
                            {"source": "a", "target": "b", "label": "controls"},
                            {"source": "a", "target": "missing", "label": "dropped"},
                        ],
                    },
                },
            }
        )
    )
    summary = client.post("/api/learning/summarise", json=REQUEST).json()["data"]
    assert summary["takeaway"] == "It controls entry."
    assert summary["sources"] == REQUEST["sources"]

    examples = client.post("/api/learning/examples", json=REQUEST).json()["data"]
    assert examples["examples"][0]["title"] == "A school gate"
    edges = examples["concept_visual"]["edges"]
    assert [e["target"] for e in edges] == ["b"]  # edge to an unknown node is dropped


def test_quiz_generate_assigns_ids_and_validates_request():
    use(FakeLLM({"_QuizDraft": QUESTIONS_JSON}))
    data = client.post("/api/learning/quiz/generate", json={**REQUEST, "num_questions": 2}).json()["data"]
    assert [q["id"] for q in data["questions"]] == ["q1", "q2"]
    assert data["questions"][0]["correct_index"] == 0

    bad = client.post("/api/learning/quiz/generate", json={**REQUEST, "num_questions": 2, "short_answer_count": 3})
    assert bad.status_code == 422


def test_quiz_generate_rejects_malformed_mcq():
    broken = {
        "context_sufficient": True,
        "questions": [{**QUESTIONS_JSON["questions"][0], "correct_index": 9}],
    }
    use(FakeLLM({"_QuizDraft": broken}))
    # The fake validates like the real client; an out-of-range answer index never reaches the student.
    with pytest.raises(ValidationError):
        client.post("/api/learning/quiz/generate", json={**REQUEST, "num_questions": 1})


def test_quiz_with_wrong_question_count_is_rejected():
    use(FakeLLM({"_QuizDraft": QUESTIONS_JSON}))  # 2 questions, 1 short
    # The check rejects it; the real client then retries once and returns 502.
    with pytest.raises(ValueError, match="expected 5 questions"):
        client.post("/api/learning/quiz/generate", json={**REQUEST, "num_questions": 5})


def test_ungrounded_quiz_has_no_questions():
    use(FakeLLM({"_QuizDraft": {**QUESTIONS_JSON, "context_sufficient": False}}))
    data = client.post("/api/learning/quiz/generate", json={**REQUEST, "num_questions": 2}).json()["data"]
    assert data["grounded"] is False
    assert data["questions"] == [] and data["sources"] == []


def test_evaluate_rejects_duplicate_question_ids():
    quiz = _quiz_for_evaluation()
    quiz["questions"].append({**quiz["questions"][0]})
    use(FakeLLM())
    assert client.post("/api/learning/quiz/evaluate", json=quiz).status_code == 422
    twice = {**_quiz_for_evaluation(), "answers": [{"question_id": "q1", "selected_index": 0}] * 2}
    assert client.post("/api/learning/quiz/evaluate", json=twice).status_code == 422


def _quiz_for_evaluation():
    questions = [
        {"id": f"q{i}", **q} for i, q in enumerate(QUESTIONS_JSON["questions"], start=1)
    ]
    return {"topic": "Cell Membrane", "questions": questions}


def test_evaluate_scores_mcq_and_short_answers():
    use(
        FakeLLM(
            {
                "_GradeDraft": {
                    "grades": [{"question_id": "q2", "verdict": "partial", "feedback_ml": "ഏതാണ്ട് ശരി."}]
                }
            }
        )
    )
    payload = {
        **_quiz_for_evaluation(),
        "answers": [
            {"question_id": "q1", "selected_index": 0},
            {"question_id": "q2", "answer_text": "some things pass"},
        ],
    }
    data = client.post("/api/learning/quiz/evaluate", json=payload).json()["data"]
    assert data["score_percent"] == 75.0
    assert data["correct_count"] == 1 and data["total"] == 2
    assert data["results"][0]["correct"] is True
    assert data["results"][1]["score"] == 0.5
    assert data["results"][1]["correct_answer"] == "Only some substances can pass through."
    assert data["adaptation"]["language_balance"] == "english_heavy"


def test_evaluate_wrong_and_unanswered_need_no_ai_call():
    llm = use(FakeLLM())
    payload = {**_quiz_for_evaluation(), "answers": [{"question_id": "q1", "selected_index": 2}]}
    data = client.post("/api/learning/quiz/evaluate", json=payload).json()["data"]
    assert data["score_percent"] == 0.0
    assert data["results"][0]["correct_answer"] == "Controls what enters the cell"
    assert data["adaptation"]["language_balance"] == "malayalam_heavy"
    assert llm.prompts == []


def test_evaluate_when_model_skips_a_grade_does_not_invent_a_score():
    use(FakeLLM({"_GradeDraft": {"grades": []}}))
    payload = {
        **_quiz_for_evaluation(),
        "answers": [{"question_id": "q1", "selected_index": 0}, {"question_id": "q2", "answer_text": "x"}],
    }
    data = client.post("/api/learning/quiz/evaluate", json=payload).json()["data"]
    assert data["results"][1]["score"] == 0.0
    assert data["score_percent"] == 50.0


@pytest.mark.parametrize(
    "score, balance, level, extra",
    [
        (0, "malayalam_heavy", "beginner", True),
        (39.9, "malayalam_heavy", "beginner", True),
        (40, "balanced", "intermediate", False),
        (70, "balanced", "intermediate", False),
        (70.1, "english_heavy", "advanced", False),
        (100, "english_heavy", "advanced", False),
    ],
)
def test_adapt_rules(score, balance, level, extra):
    use(FakeLLM())
    data = client.post("/api/learning/adapt", json={"score_percent": score}).json()["data"]
    assert (data["language_balance"], data["learning_level"], data["extra_examples"]) == (balance, level, extra)


def test_adapt_works_without_api_key_and_validates_range(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert client.post("/api/learning/adapt", json={"score_percent": 50}).status_code == 200
    assert client.post("/api/learning/adapt", json={"score_percent": 101}).status_code == 422


def test_offline_pack_combines_everything():
    use(
        FakeLLM(
            {
                "_ExplainDraft": EXPLAIN_JSON,
                "_ExamplesDraft": {"context_sufficient": True, "examples": [], "concept_visual": None},
                "_QuizDraft": QUESTIONS_JSON,
            }
        )
    )
    data = client.post("/api/learning/offline-pack", json={**REQUEST, "num_questions": 2}).json()["data"]
    assert data["pack_version"] == 1
    assert data["explanation"]["topic"] == "Cell Membrane"
    assert len(data["quiz"]["questions"]) == 2
    assert data["sources"] == REQUEST["sources"]
    assert data["generated_at"]


def test_offline_pack_keeps_sources_when_only_part_is_grounded():
    use(
        FakeLLM(
            {
                "_ExplainDraft": {"context_sufficient": False, "explanation_ml": "ഇല്ല", "summary": []},
                "_ExamplesDraft": {"context_sufficient": True, "examples": []},
                "_QuizDraft": QUESTIONS_JSON,
            }
        )
    )
    data = client.post("/api/learning/offline-pack", json={**REQUEST, "num_questions": 2}).json()["data"]
    assert data["explanation"]["grounded"] is False
    assert data["quiz"]["sources"] == REQUEST["sources"]
    assert data["sources"] == REQUEST["sources"]


def test_offline_pack_fails_with_502_when_one_part_fails():
    from app.learning.gemini import GeminiError

    use(
        FakeLLM(
            {
                "_ExplainDraft": EXPLAIN_JSON,
                "_ExamplesDraft": GeminiError("examples failed"),
                "_QuizDraft": QUESTIONS_JSON,
            }
        )
    )
    res = client.post("/api/learning/offline-pack", json={**REQUEST, "num_questions": 2})
    assert res.status_code == 502
    assert res.json()["error"] == "examples failed"


# --- speech -----------------------------------------------------------------------------


def test_transcribe_reads_raw_audio_body_and_keeps_nothing_on_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    llm = use(FakeLLM())
    res = client.post(
        "/api/speech/transcribe", content=b"\x01\x02\x03", headers={"Content-Type": "audio/x-wav"}
    )
    assert res.status_code == 200
    assert res.json()["data"]["text"] == "കോശസ്തരം എന്നാൽ എന്ത്?"
    assert llm.transcribed == [(3, "audio/wav")]  # alias normalised to the documented type
    assert llm.ran_on_event_loop is False
    assert list(tmp_path.iterdir()) == []


def test_transcribe_rejects_unsupported_types_including_browser_webm():
    use(FakeLLM())
    for content_type in ("text/plain", "audio/webm;codecs=opus", "audio/mp4", ""):
        res = client.post("/api/speech/transcribe", content=b"x", headers={"Content-Type": content_type})
        assert res.status_code == 415, content_type
        assert res.json()["success"] is False


def test_transcribe_rejects_empty_and_oversized_audio(monkeypatch):
    use(FakeLLM())
    assert client.post("/api/speech/transcribe", content=b"", headers={"Content-Type": "audio/wav"}).status_code == 400
    monkeypatch.setenv("SPEECH_MAX_AUDIO_MB", "1")
    big = b"x" * (1024 * 1024 + 1)
    assert client.post("/api/speech/transcribe", content=big, headers={"Content-Type": "audio/wav"}).status_code == 413


def test_transcribe_size_limit_applies_without_content_length(monkeypatch):
    use(FakeLLM())
    monkeypatch.setenv("SPEECH_MAX_AUDIO_MB", "1")

    def chunks():
        for _ in range(3):
            yield b"x" * (512 * 1024)

    res = client.post("/api/speech/transcribe", content=chunks(), headers={"Content-Type": "audio/wav"})
    assert res.status_code == 413


def test_transcribe_ai_failure_is_502():
    use(failing())
    res = client.post("/api/speech/transcribe", content=b"abc", headers={"Content-Type": "audio/wav"})
    assert res.status_code == 502


def test_synthesize_returns_base64_audio():
    use(FakeLLM())
    data = client.post("/api/speech/synthesize", json={"text": "കോശസ്തരം"}).json()["data"]
    assert base64.b64decode(data["audio_base64"]) == FAKE_WAV
    assert data["sample_rate"] == 22050  # read from the WAV, not assumed
    assert data["mime_type"] == "audio/wav"
    assert client.post("/api/speech/synthesize", json={"text": ""}).status_code == 422
