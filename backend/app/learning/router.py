from fastapi import APIRouter

from .fixtures import CELL_MEMBRANE_RESPONSE
from .schemas import Envelope, ExplainResponse, LearningRequest

router = APIRouter(prefix="/api/learning", tags=["learning"])


@router.post("/explain", response_model=Envelope[ExplainResponse])
def explain(request: LearningRequest) -> Envelope[ExplainResponse]:
    """STUB: returns fixture content so the frontend can integrate early.

    Replace the body with the Gemini-backed explanation service. The request
    and response shapes are the contract and should not change.
    """
    data = ExplainResponse(**{**CELL_MEMBRANE_RESPONSE, "topic": request.topic,
                              "sources": [s.model_dump() for s in request.sources]})
    return Envelope[ExplainResponse](success=True, data=data, error=None)
