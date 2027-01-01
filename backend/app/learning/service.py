"""Learning services: turn textbook context into bilingual, adaptive learning content."""

import re
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from typing import Callable, Literal, Optional, TypeVar

from pydantic import BaseModel, Field

from . import prompts
from .adaptive import adapt
from .gemini import LLM
from .script_check import repair_and_check
from .schemas import (
    AdaptResponse,
    ConceptVisual,
    ExamplesResponse,
    ExplainResponse,
    KeyTerm,
    LearningRequest,
    OfflinePack,
    OfflinePackRequest,
    QuestionResult,
    QuizEvaluateRequest,
    QuizEvaluateResponse,
    QuizGenerateRequest,
    QuizQuestion,
    QuizQuestionDraft,
    QuizResponse,
    SummariseResponse,
    WorkedExample,
)

_MALAYALAM = re.compile(r"[\u0D00-\u0D7F]")

R = TypeVar("R", bound=LearningRequest)


# --- what the model is asked to return (never includes sources) ----------------------


class _ExplainDraft(BaseModel):
    context_sufficient: bool
    explanation_ml: str
    key_terms: list[KeyTerm] = Field(default_factory=list)
    summary: list[str] = Field(default_factory=list)


class _SummaryDraft(BaseModel):
    context_sufficient: bool
    summary: list[str] = Field(default_factory=list)
    key_points: list[str] = Field(default_factory=list)
    takeaway: str = ""


class _ExamplesDraft(BaseModel):
    context_sufficient: bool
    examples: list[WorkedExample] = Field(default_factory=list)
    concept_visual: ConceptVisual | None = None


class _QuizDraft(BaseModel):
    context_sufficient: bool
    questions: list[QuizQuestionDraft] = Field(default_factory=list)


class _ShortGrade(BaseModel):
    question_id: str
    verdict: Literal["correct", "partial", "incorrect"]
    feedback_ml: str


class _GradeDraft(BaseModel):
    grades: list[_ShortGrade] = Field(default_factory=list)


_VERDICT_SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}


_BRACKETED = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
_WORD_LETTER = re.compile(r"[A-Za-z\u0D00-\u0D7F]")
# Share of words (outside brackets) that must be Malayalam for a sentence to count as
# Malayalam. Real balanced sentences from the 2026-12-31 runs scored 0.30 to 0.71, because
# English terms are kept; English sentences with only bracketed glosses scored 0.
_MIN_MALAYALAM_WORD_SHARE = 0.25


def _is_mainly_malayalam(item: str) -> bool:
    """True when the sentence itself is Malayalam, not English with Malayalam glosses
    in brackets ("Active transport (സജീവ കടത്തൽ) is seen in the sodium potassium pump")."""
    words = [w for w in _BRACKETED.sub(" ", item).split() if _WORD_LETTER.search(w)]
    if not words:
        return False
    malayalam_words = sum(1 for w in words if _MALAYALAM.search(w))
    return malayalam_words >= _MIN_MALAYALAM_WORD_SHARE * len(words)


def _require_mostly_malayalam(req: LearningRequest, items: list[str], label: str) -> None:
    """In live tests summaries and examples drifted into English even in balanced mode,
    sometimes with Malayalam only as glosses in brackets. Outside english_heavy, at least
    half of the items must be written mainly in Malayalam (see _is_mainly_malayalam)."""
    if req.language_balance == "english_heavy" or not items:
        return
    in_malayalam = sum(1 for item in items if _is_mainly_malayalam(item))
    if in_malayalam * 2 < len(items):
        raise ValueError(
            f"only {in_malayalam} of {len(items)} {label} are written in Malayalam; with language balance "
            f"'{req.language_balance}' the {label} must be written mainly in Malayalam script. Malayalam "
            "only in brackets after English words does not count: write the sentence itself in Malayalam "
            "and keep just the scientific terms in English"
        )


_TAKEAWAY_LABEL = re.compile(r"^\s*(?:takeaway|key takeaway)\s*[:\-]\s*", re.IGNORECASE)


# A number the model put in front of a step ("1. ", "2) ", "(3) ", "Step 1: ", "ഘട്ടം 1:"). The app
# numbers steps itself, so these showed as "1  1. ..." (seen live). Not "1.5 times" or "3-4".
_STEP_NUMBER = re.compile(r"^\s*(?:(?:step|ഘട്ടം)\s*\d{1,2}\s*[.):\-]?|\(?\d{1,2}\s*[.):\-](?!\d))\s*", re.IGNORECASE)


def _without_step_number(step: str) -> str:
    rest = _STEP_NUMBER.sub("", step, count=1)
    return rest if rest.strip() else step


def _without_label(example: WorkedExample) -> WorkedExample:
    """Remove labels the frontend already shows: a "Takeaway:" prefix on the takeaway
    ("Takeaway: Takeaway: ..." was seen live) and the model's own step numbers."""
    if example.takeaway:
        example.takeaway = _TAKEAWAY_LABEL.sub("", example.takeaway).strip() or None
    example.steps = [_without_step_number(step) for step in example.steps]
    return example


def _with_glossary(visual: Optional[ConceptVisual], glossary: list) -> Optional[ConceptVisual]:
    """Give concept-map nodes the Malayalam word the lesson already uses for the same term."""
    if visual is None or not glossary:
        return visual
    by_english = {term.english.strip().lower(): term.malayalam for term in glossary}
    for node in visual.nodes:
        malayalam = by_english.get(node.label_en.strip().lower())
        if malayalam:
            node.label_ml = malayalam
    return visual


# A greeting at the very start, up to three words, ending in punctuation. Seen live:
# "ഹലോ! Cell Membrane ...", "ഹലോ കൂട്ടുകാരേ, നമുക്ക് ...", "Hello! Let us study ...".
_GREETING = re.compile(
    r"^\s*(?:hello|hi|hey|ഹലോ|ഹായ്|നമസ്കാരം)(?:\s+[^\s.!?,]+){0,2}\s*[!,.]\s*",
    re.IGNORECASE,
)


def _without_greeting(text: str) -> str:
    rest = _GREETING.sub("", text, count=1)
    return rest if rest.strip() else text


def _explain_checks(req: LearningRequest) -> Callable[[_ExplainDraft], None]:
    def check(draft: _ExplainDraft) -> None:
        repair_and_check(draft)
        draft.explanation_ml = _without_greeting(draft.explanation_ml)
        if not draft.context_sufficient:
            return
        if not _MALAYALAM.search(draft.explanation_ml):
            raise ValueError("explanation_ml must contain Malayalam script")
        _require_mostly_malayalam(req, draft.summary, "summary sentences")

    return check


def _summary_checks(req: LearningRequest) -> Callable[[_SummaryDraft], None]:
    def check(draft: _SummaryDraft) -> None:
        repair_and_check(draft)
        if draft.context_sufficient:
            _require_mostly_malayalam(req, draft.summary + draft.key_points, "summary sentences and key points")

    return check


def _examples_language(req: LearningRequest) -> Callable[[_ExamplesDraft], None]:
    def check(draft: _ExamplesDraft) -> None:
        repair_and_check(draft)
        if draft.context_sufficient:
            steps = [step for example in draft.examples for step in example.steps]
            _require_mostly_malayalam(req, steps, "steps")

    return check


NOT_IN_TEXTBOOK_ML = (
    "ഈ വിഷയം കണ്ടെത്തിയ പാഠപുസ്തക ഭാഗത്ത് ഇല്ല. "
    "മറ്റൊരു ചോദ്യം ചോദിക്കുക അല്ലെങ്കിൽ ശരിയായ പേജ് അപ്‌ലോഡ് ചെയ്യുക."
)


def _has_context(req: LearningRequest) -> bool:
    return bool(req.textbook_context.strip())


def _quiz_matches(req: QuizGenerateRequest) -> Callable[[_QuizDraft], None]:
    def check(draft: _QuizDraft) -> None:
        repair_and_check(draft)
        if not draft.context_sufficient:
            return
        shorts = sum(1 for q in draft.questions if q.type == "short")
        if len(draft.questions) != req.num_questions or shorts != req.short_answer_count:
            raise ValueError(
                f"expected {req.num_questions} questions with {req.short_answer_count} short answer, "
                f"got {len(draft.questions)} with {shorts}"
            )

    return check


class LearningService:
    def __init__(self, llm: LLM, max_context_chars: int = 16000) -> None:
        self.llm = llm
        self.max_context_chars = max_context_chars

    def _trimmed(self, req: R) -> R:
        """Cap the textbook context so prompts stay within a sensible size."""
        if len(req.textbook_context) <= self.max_context_chars:
            return req
        return req.model_copy(update={"textbook_context": req.textbook_context[: self.max_context_chars]})

    # --- single-topic content ------------------------------------------------------

    def explain(self, req: LearningRequest) -> ExplainResponse:
        if not _has_context(req):
            return ExplainResponse(
                topic=req.topic,
                explanation_ml=NOT_IN_TEXTBOOK_ML,
                grounded=False,
                language_balance=req.language_balance,
            )
        req = self._trimmed(req)
        draft = self.llm.generate_json(
            system=prompts.SYSTEM,
            prompt=prompts.explain_prompt(req),
            model=_ExplainDraft,
            check=_explain_checks(req),
        )
        return ExplainResponse(
            topic=req.topic,
            explanation_ml=draft.explanation_ml,
            key_terms=draft.key_terms,
            summary=draft.summary,
            sources=req.sources if draft.context_sufficient else [],
            grounded=draft.context_sufficient,
            language_balance=req.language_balance,
        )

    def summarise(self, req: LearningRequest) -> SummariseResponse:
        if not _has_context(req):
            return SummariseResponse(topic=req.topic, grounded=False)
        req = self._trimmed(req)
        draft = self.llm.generate_json(
            system=prompts.SYSTEM, prompt=prompts.summarise_prompt(req), model=_SummaryDraft,
            check=_summary_checks(req),
        )
        return SummariseResponse(
            topic=req.topic,
            summary=draft.summary,
            key_points=draft.key_points,
            takeaway=draft.takeaway or None,
            sources=req.sources if draft.context_sufficient else [],
            grounded=draft.context_sufficient,
        )

    def examples(self, req: LearningRequest) -> ExamplesResponse:
        if not _has_context(req):
            return ExamplesResponse(topic=req.topic, grounded=False)
        req = self._trimmed(req)
        draft = self.llm.generate_json(
            system=prompts.SYSTEM, prompt=prompts.examples_prompt(req), model=_ExamplesDraft,
            check=_examples_language(req),
        )
        if not draft.context_sufficient:
            # Never present examples or a diagram for content the textbook did not support.
            return ExamplesResponse(topic=req.topic, grounded=False)
        return ExamplesResponse(
            topic=req.topic,
            examples=[_without_label(example) for example in draft.examples],
            concept_visual=_with_glossary(draft.concept_visual, req.glossary),
            sources=req.sources,
            grounded=True,
        )

    # --- quiz --------------------------------------------------------------------------

    def quiz_generate(self, req: QuizGenerateRequest) -> QuizResponse:
        if not _has_context(req):
            return QuizResponse(topic=req.topic, grounded=False)
        req = self._trimmed(req)
        draft = self.llm.generate_json(
            system=prompts.SYSTEM,
            prompt=prompts.quiz_prompt(req),
            model=_QuizDraft,
            check=_quiz_matches(req),
        )
        if not draft.context_sufficient:
            # Never quiz a student on content the textbook did not support.
            return QuizResponse(topic=req.topic, grounded=False)
        questions = [
            QuizQuestion(id=f"q{i}", **q.model_dump()) for i, q in enumerate(draft.questions, start=1)
        ]
        return QuizResponse(topic=req.topic, questions=questions, sources=req.sources, grounded=True)

    def quiz_evaluate(self, req: QuizEvaluateRequest) -> QuizEvaluateResponse:
        answers = {a.question_id: a for a in req.answers}
        results: dict[str, QuestionResult] = {}
        to_grade: list[dict] = []

        for q in req.questions:
            answer = answers.get(q.id)
            if q.type == "mcq":
                results[q.id] = self._grade_mcq(q, answer.selected_index if answer else None)
            else:
                text = (answer.answer_text or "").strip() if answer else ""
                if not text:
                    results[q.id] = QuestionResult(
                        question_id=q.id,
                        correct=False,
                        score=0.0,
                        feedback_ml="ഉത്തരം നൽകിയിട്ടില്ല. ശരിയായ ഉത്തരം താഴെ കാണാം.",
                        correct_answer=q.model_answer or "",
                    )
                else:
                    to_grade.append(
                        {"id": q.id, "question": q.question, "model_answer": q.model_answer, "student_answer": text}
                    )

        if to_grade:
            draft = self.llm.generate_json(
                system=prompts.SYSTEM,
                prompt=prompts.grade_prompt(req.topic, to_grade),
                model=_GradeDraft,
                check=repair_and_check,
            )
            grades = {g.question_id: g for g in draft.grades}
            by_id = {q.id: q for q in req.questions}
            for item in to_grade:
                grade = grades.get(item["id"])
                question = by_id[item["id"]]
                if grade is None:
                    # The model skipped this answer. Do not invent a score for it.
                    results[item["id"]] = QuestionResult(
                        question_id=item["id"],
                        correct=False,
                        score=0.0,
                        feedback_ml="ഈ ഉത്തരം വിലയിരുത്താൻ കഴിഞ്ഞില്ല. വീണ്ടും ശ്രമിക്കുക.",
                        correct_answer=question.model_answer or "",
                    )
                    continue
                results[item["id"]] = QuestionResult(
                    question_id=item["id"],
                    correct=grade.verdict == "correct",
                    score=_VERDICT_SCORE[grade.verdict],
                    feedback_ml=grade.feedback_ml,
                    correct_answer=question.model_answer or "",
                )

        ordered = [results[q.id] for q in req.questions]
        percent = round(100.0 * sum(r.score for r in ordered) / len(ordered), 1)
        return QuizEvaluateResponse(
            topic=req.topic,
            score_percent=percent,
            correct_count=sum(1 for r in ordered if r.correct),
            total=len(ordered),
            results=ordered,
            adaptation=adapt(percent),
        )

    @staticmethod
    def _grade_mcq(question: QuizQuestion, selected: int | None) -> QuestionResult:
        correct_text = question.options[question.correct_index]  # validated at construction
        is_correct = selected is not None and selected == question.correct_index
        return QuestionResult(
            question_id=question.id,
            correct=is_correct,
            score=1.0 if is_correct else 0.0,
            feedback_ml=question.explanation_ml,
            correct_answer=correct_text,
        )

    # --- adaptation and offline pack --------------------------------------------------

    @staticmethod
    def adapt(score_percent: float) -> AdaptResponse:
        return adapt(score_percent)

    def offline_pack(self, req: OfflinePackRequest) -> OfflinePack:
        pool = ThreadPoolExecutor(max_workers=3)
        try:
            futures = [
                pool.submit(self.explain, req),
                pool.submit(self.examples, req),
                pool.submit(self.quiz_generate, req),
            ]
            done, _pending = wait(futures, return_when=FIRST_EXCEPTION)
            for future in done:
                if future.exception() is not None:
                    raise future.exception()  # fail fast; do not wait for the others
            explanation_result, examples_result, quiz_result = (f.result() for f in futures)
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        grounded_any = explanation_result.grounded or examples_result.grounded or quiz_result.grounded
        return OfflinePack(
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            topic=req.topic,
            language_balance=req.language_balance,
            learning_level=req.learning_level,
            explanation=explanation_result,
            examples=examples_result,
            quiz=quiz_result,
            sources=req.sources if grounded_any else [],
        )
