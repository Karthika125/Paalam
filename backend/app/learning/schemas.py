"""Request and response contracts for the AI learning and speech modules (Developer 2).

Source identifiers are passed through from the textbook module unchanged.
The language model never produces `sources`; they are copied from the request
so the frontend can never display a reference that was not actually retrieved.
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

LanguageBalance = Literal["malayalam_heavy", "balanced", "english_heavy"]
LearningLevel = Literal["beginner", "intermediate", "advanced"]


# --- shared building blocks -------------------------------------------------


class SourceRef(BaseModel):
    page: int
    paragraph_id: str
    text: Optional[str] = None


class KeyTerm(BaseModel):
    english: str
    malayalam: str
    definition: Optional[str] = None


class WorkedExample(BaseModel):
    title: str
    steps: list[str] = Field(default_factory=list)
    takeaway: Optional[str] = None


class VisualNode(BaseModel):
    id: str
    label_en: str
    label_ml: Optional[str] = None


class VisualEdge(BaseModel):
    source: str
    target: str
    label: Optional[str] = None


class ConceptVisual(BaseModel):
    """Structured concept map the frontend renders itself (no generated images)."""

    type: Literal["concept_map"] = "concept_map"
    title: str
    nodes: list[VisualNode] = Field(default_factory=list)
    edges: list[VisualEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def _edges_reference_nodes(self) -> "ConceptVisual":
        ids = {n.id for n in self.nodes}
        self.edges = [e for e in self.edges if e.source in ids and e.target in ids]
        return self


# --- learning requests -------------------------------------------------------


class GlossaryTerm(BaseModel):
    """An English term and the Malayalam word the lesson already uses for it."""

    english: str = Field(min_length=1, max_length=80)
    malayalam: str = Field(min_length=1, max_length=120)


class LearningRequest(BaseModel):
    """Textbook context for a topic. Filled from POST /api/textbook/retrieve:
    `data.content` becomes `textbook_context`, `data.sources` is passed through.

    An empty context is allowed (retrieve returns "" when nothing matched); the
    response is then `grounded: false` and no AI call is made. Long context is
    accepted and trimmed before prompting."""

    topic: str = Field(min_length=1, max_length=200)
    textbook_context: str = Field(default="", max_length=60000)
    sources: list[SourceRef] = Field(default_factory=list)
    learning_level: LearningLevel = "beginner"
    language_balance: LanguageBalance = "balanced"
    # Optional: the key terms from this topic's explanation. Summary, examples, concept map and
    # quiz then use the same Malayalam word for each term instead of translating it afresh
    # (seen live: one term got three different Malayalam words on three screens).
    glossary: list[GlossaryTerm] = Field(default_factory=list, max_length=30)


class QuizGenerateRequest(LearningRequest):
    num_questions: int = Field(default=5, ge=1, le=10)
    short_answer_count: int = Field(default=1, ge=0, le=5)

    @model_validator(mode="after")
    def _short_not_above_total(self) -> "QuizGenerateRequest":
        if self.short_answer_count > self.num_questions:
            raise ValueError("short_answer_count cannot exceed num_questions")
        return self


class OfflinePackRequest(QuizGenerateRequest):
    pass


# --- learning responses ------------------------------------------------------


class ExplainResponse(BaseModel):
    topic: str
    explanation_ml: str
    key_terms: list[KeyTerm] = Field(default_factory=list)
    summary: list[str] = Field(default_factory=list)
    examples: list[WorkedExample] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    # False when the supplied textbook context did not support the topic.
    # In that case `sources` is empty and nothing is presented as textbook-backed.
    grounded: bool = True
    language_balance: LanguageBalance = "balanced"


class SummariseResponse(BaseModel):
    topic: str
    summary: list[str] = Field(default_factory=list)
    key_points: list[str] = Field(default_factory=list)
    takeaway: Optional[str] = None
    sources: list[SourceRef] = Field(default_factory=list)
    grounded: bool = True


class ExamplesResponse(BaseModel):
    topic: str
    examples: list[WorkedExample] = Field(default_factory=list)
    concept_visual: Optional[ConceptVisual] = None
    sources: list[SourceRef] = Field(default_factory=list)
    grounded: bool = True


# --- quiz ----------------------------------------------------------------------


class QuizQuestionDraft(BaseModel):
    """Question as written by the model, before an id is assigned."""

    type: Literal["mcq", "short"]
    question: str
    question_ml: str
    options: list[str] = Field(default_factory=list)
    correct_index: Optional[int] = None
    model_answer: Optional[str] = None
    explanation_ml: str

    @model_validator(mode="after")
    def _shape_matches_type(self) -> "QuizQuestionDraft":
        if self.type == "mcq":
            if len(self.options) < 2:
                raise ValueError("mcq question needs at least 2 options")
            if self.correct_index is None or not 0 <= self.correct_index < len(self.options):
                raise ValueError("mcq correct_index must point at an option")
        else:
            if not (self.model_answer or "").strip():
                raise ValueError("short question needs a model_answer")
        return self


class QuizQuestion(QuizQuestionDraft):
    id: str


class QuizResponse(BaseModel):
    topic: str
    questions: list[QuizQuestion] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    grounded: bool = True


class StudentAnswer(BaseModel):
    question_id: str
    selected_index: Optional[int] = None  # mcq
    answer_text: Optional[str] = None  # short


class QuizEvaluateRequest(BaseModel):
    """The client sends back the questions it received, so the server stays stateless."""

    topic: str = Field(min_length=1, max_length=200)
    questions: list[QuizQuestion] = Field(min_length=1)
    answers: list[StudentAnswer] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_ids(self) -> "QuizEvaluateRequest":
        question_ids = [q.id for q in self.questions]
        if len(set(question_ids)) != len(question_ids):
            raise ValueError("question ids must be unique")
        answer_ids = [a.question_id for a in self.answers]
        if len(set(answer_ids)) != len(answer_ids):
            raise ValueError("each question can only be answered once")
        return self


class QuestionResult(BaseModel):
    question_id: str
    correct: bool
    score: float = Field(ge=0.0, le=1.0)
    feedback_ml: str
    correct_answer: str


class AdaptRequest(BaseModel):
    score_percent: float = Field(ge=0.0, le=100.0)


class AdaptResponse(BaseModel):
    score_percent: float
    language_balance: LanguageBalance
    learning_level: LearningLevel
    extra_examples: bool
    rule: str


class QuizEvaluateResponse(BaseModel):
    topic: str
    score_percent: float
    correct_count: int
    total: int
    results: list[QuestionResult]
    adaptation: AdaptResponse


# --- offline pack ----------------------------------------------------------------


class OfflinePack(BaseModel):
    """Everything the frontend caches in IndexedDB for one lesson.

    Audio is not included. The frontend can call /api/speech/synthesize while
    online and cache the result next to the pack."""

    pack_version: int = 1
    generated_at: str
    topic: str
    language_balance: LanguageBalance
    learning_level: LearningLevel
    explanation: ExplainResponse
    examples: ExamplesResponse
    quiz: QuizResponse
    sources: list[SourceRef] = Field(default_factory=list)


# --- speech ------------------------------------------------------------------------


class TranscribeResponse(BaseModel):
    text: str
    language: str = "ml-IN"


class SynthesizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    voice: Optional[str] = None


class SynthesizeResponse(BaseModel):
    audio_base64: str
    mime_type: str = "audio/wav"
    sample_rate: int = 24000
