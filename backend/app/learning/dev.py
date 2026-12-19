"""Standalone app for developing the learning module on its own.

Run from the backend folder:  uvicorn app.learning.dev:app --reload
The real app (owned by the textbook module) will include `router` instead.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .router import router

app = FastAPI(title="Paalam learning module (dev)")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
