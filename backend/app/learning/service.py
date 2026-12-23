"""Learning services: turn textbook context into bilingual, adaptive learning content."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from . import prompts
from .adaptive import adapt
from .gemini import LLM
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


def _require_malayalam(draft: _ExplainDraft) -> None:
    if draft.context_sufficient and not _MALAYALAM.search(draft.explanation_ml):
        raise ValueError("explanation_ml must contain Malayalam script")


class LearningService:
    def __init__(self, llm: LLM) -> None:
        self.llm = llm

    # --- single-topic content ------------------------------------------------------

    def explain(self, req: LearningRequest) -> ExplainResponse:
        draft = self.llm.generate_json(
            system=prompts.SYSTEM,
            prompt=prompts.explain_prompt(req),
            model=_ExplainDraft,
            check=_require_malayalam,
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
        draft = self.llm.generate_json(
            system=prompts.SYSTEM, prompt=prompts.summarise_prompt(req), model=_SummaryDraft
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
        draft = self.llm.generate_json(
            system=prompts.SYSTEM, prompt=prompts.examples_prompt(req), model=_ExamplesDraft
        )
        return ExamplesResponse(
            topic=req.topic,
            examples=draft.examples,
            concept_visual=draft.concept_visual,
            sources=req.sources if draft.context_sufficient else [],
            grounded=draft.context_sufficient,
        )

    # --- quiz --------------------------------------------------------------------------

    def quiz_generate(self, req: QuizGenerateRequest) -> QuizResponse:
        draft = self.llm.generate_json(system=prompts.SYSTEM, prompt=prompts.quiz_prompt(req), model=_QuizDraft)
        questions = [
            QuizQuestion(id=f"q{i}", **q.model_dump()) for i, q in enumerate(draft.questions, start=1)
        ]
        return QuizResponse(
            topic=req.topic,
            questions=questions,
            sources=req.sources if draft.context_sufficient else [],
            grounded=draft.context_sufficient,
        )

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
                system=prompts.SYSTEM, prompt=prompts.grade_prompt(req.topic, to_grade), model=_GradeDraft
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
        with ThreadPoolExecutor(max_workers=3) as pool:
            explanation = pool.submit(self.explain, req)
            examples = pool.submit(self.examples, req)
            quiz = pool.submit(self.quiz_generate, req)
            explanation_result, examples_result, quiz_result = (
                explanation.result(),
                examples.result(),
                quiz.result(),
            )
        return OfflinePack(
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            topic=req.topic,
            language_balance=req.language_balance,
            learning_level=req.learning_level,
            explanation=explanation_result,
            examples=examples_result,
            quiz=quiz_result,
            sources=explanation_result.sources,
        )
