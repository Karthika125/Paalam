import pytest
from pydantic import ValidationError

from app.learning.schemas import LearningRequest, QuizQuestionDraft
from app.learning.service import _ExplainDraft, _explain_checks, _SummaryDraft, _summary_checks

BALANCED = LearningRequest(topic="Cell", textbook_context="ctx")
ENGLISH_HEAVY = LearningRequest(topic="Cell", textbook_context="ctx", language_balance="english_heavy")


def test_explanation_without_malayalam_is_rejected():
    draft = _ExplainDraft(context_sufficient=True, explanation_ml="English only")
    with pytest.raises(ValueError, match="Malayalam"):
        _explain_checks(BALANCED)(draft)


def test_insufficient_context_is_allowed_without_malayalam():
    _explain_checks(BALANCED)(_ExplainDraft(context_sufficient=False, explanation_ml="n/a"))


def test_balanced_explanation_summary_in_english_is_rejected():
    # Seen live: summary came back all English although the explanation was Malayalam.
    draft = _ExplainDraft(
        context_sufficient=True,
        explanation_ml="കോശസ്തരം",
        summary=["Cell membrane is made of lipids.", "It is selectively permeable."],
    )
    with pytest.raises(ValueError, match="summary sentences"):
        _explain_checks(BALANCED)(draft)
    _explain_checks(ENGLISH_HEAVY)(draft)  # English is fine in english_heavy mode


def test_summary_card_needs_mostly_malayalam_in_balanced_mode():
    english = _SummaryDraft(context_sufficient=True, summary=["It surrounds the cell."], key_points=["Bilayer.", "Proteins."])
    with pytest.raises(ValueError, match="key points"):
        _summary_checks(BALANCED)(english)
    mixed = _SummaryDraft(
        context_sufficient=True,
        summary=["Cell membrane lipids കൊണ്ട് നിർമ്മിച്ചതാണ്."],
        key_points=["ഇത് selectively permeable ആണ്.", "Fluid nature."],
    )
    _summary_checks(BALANCED)(mixed)


def test_mcq_needs_valid_answer_index():
    base = dict(type="mcq", question="q", question_ml="q", options=["a", "b"], explanation_ml="e")
    QuizQuestionDraft(**base, correct_index=1)
    for bad in (None, 2, -1):
        with pytest.raises(ValidationError):
            QuizQuestionDraft(**base, correct_index=bad)


def test_short_question_needs_model_answer():
    with pytest.raises(ValidationError):
        QuizQuestionDraft(type="short", question="q", question_ml="q", explanation_ml="e")
