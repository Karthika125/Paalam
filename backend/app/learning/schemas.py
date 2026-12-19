"""Request and response contracts for the AI learning module (Developer 2).

These mirror section 4.5 of the team work allocation document. Source
identifiers are passed through from the textbook module unchanged so the
frontend never has to invent references.
"""

from typing import Any, Generic, Literal, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    """Shared response envelope used by every backend endpoint."""

    success: bool
    data: Optional[T] = None
    error: Optional[str] = None


class SourceRef(BaseModel):
    page: int
    paragraph_id: str
    text: Optional[str] = None


class KeyTerm(BaseModel):
    english: str
    malayalam: str
    definition: Optional[str] = None


class LearningRequest(BaseModel):
    """Input fixture shape, later filled by the textbook retrieval API."""

    topic: str
    textbook_context: str = Field(min_length=1)
    sources: list[SourceRef] = Field(default_factory=list)
    learning_level: Literal["beginner", "intermediate", "advanced"] = "beginner"


class ExplainResponse(BaseModel):
    topic: str
    explanation_ml: str
    key_terms: list[KeyTerm] = Field(default_factory=list)
    summary: list[str] = Field(default_factory=list)
    examples: list[Any] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
