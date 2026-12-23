import pytest
from pydantic import ValidationError

from app.learning.service import _ExplainDraft, _require_malayalam
from app.learning.schemas import QuizQuestionDraft


def test_explanation_without_malayalam_is_rejected():
    draft = _ExplainDraft(context_sufficient=True, explanation_ml="English only")
    with pytest.raises(ValueError, match="Malayalam"):
        _require_malayalam(draft)


def test_insufficient_context_is_allowed_without_malayalam():
    _require_malayalam(_ExplainDraft(context_sufficient=False, explanation_ml="n/a"))


def test_mcq_needs_valid_answer_index():
    base = dict(type="mcq", question="q", question_ml="q", options=["a", "b"], explanation_ml="e")
    QuizQuestionDraft(**base, correct_index=1)
    for bad in (None, 2, -1):
        with pytest.raises(ValidationError):
            QuizQuestionDraft(**base, correct_index=bad)


def test_short_question_needs_model_answer():
    with pytest.raises(ValidationError):
        QuizQuestionDraft(type="short", question="q", question_ml="q", explanation_ml="e")
