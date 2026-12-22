"""Shared FastAPI entrypoint for the Paalam backend."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas import Envelope, fail, ok
from app.textbook.config import get_config
from app.textbook.router import router as textbook_router

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    config = get_config()
    config.ensure_dirs()

    app = FastAPI(
        title="Paalam Backend API",
        version="0.1.0",
        description=(
            "Paalam hackathon prototype backend. "
            "Includes Developer 1 textbook processing & retrieval routes under /api/textbook."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        return JSONResponse(status_code=exc.status_code, content=fail(message))

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        messages = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            msg = err.get("msg", "Invalid value")
            messages.append(f"{loc}: {msg}" if loc else msg)
        detail = "; ".join(messages) or "Invalid request payload."
        return JSONResponse(status_code=422, content=fail(detail))

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled backend error: %s", exc)
        return JSONResponse(status_code=500, content=fail("Internal server error."))

    @app.get("/api/health", response_model=Envelope[dict], tags=["health"])
    def health_check() -> Envelope[dict]:
        return ok({"status": "ok", "service": "paalam-backend"})

    # Developer 1: Textbook Processing & Retrieval
    app.include_router(textbook_router)

    # -------------------------------------------------------------------------
    # Integration point for Developer 2 (Ashwin) — AI Learning Engine:
    # Once `feature/ai-learning-engine` is merged onto this branch, mount it:
    #
    # from app.learning.router import router as learning_router
    # app.include_router(learning_router)
    #
    # Note on contract mapping:
    #   POST /api/textbook/retrieve returns `data.content`.
    #   POST /api/learning/explain expects `textbook_context`.
    #   The integration layer must map `retrieve_data.content -> textbook_context`
    #   and pass `retrieve_data.sources` through unchanged.
    # -------------------------------------------------------------------------

    return app


app = create_app()
