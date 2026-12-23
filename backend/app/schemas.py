"""Shared response schemas across Paalam backend modules."""

from typing import Generic, Optional, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    """Shared response envelope used by every backend endpoint."""

    success: bool
    data: Optional[T] = None
    error: Optional[str] = None


def ok(data: T) -> Envelope[T]:
    """Build a successful envelope response."""
    return Envelope[T](success=True, data=data, error=None)


def fail(error: str) -> dict:
    """Build an error envelope dictionary for exception handlers."""
    return {"success": False, "data": None, "error": error}
