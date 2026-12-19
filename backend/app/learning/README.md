# Learning module (Developer 2)

Owns `/api/learning/*` and `/api/speech/*`. See section 4 of the team work allocation document.

- `schemas.py`: request and response contracts and the shared `{success, data, error}` envelope.
- `fixtures.py`: textbook-context fixtures used until the retrieval API is ready.
- `router.py`: endpoints. `/explain` is currently a stub returning fixture content.
- `dev.py`: standalone app for working on this module alone.

Run: `cd backend && uvicorn app.learning.dev:app --reload`
Test: `cd backend && pytest`

Integration: the textbook module's FastAPI app should `include_router(router)` from `router.py`. Do not change contract shapes without telling the frontend and textbook owners.
