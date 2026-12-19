from fastapi.testclient import TestClient

from app.learning.dev import app
from app.learning.fixtures import CELL_MEMBRANE_REQUEST

client = TestClient(app)


def test_explain_returns_envelope_with_sources():
    res = client.post("/api/learning/explain", json=CELL_MEMBRANE_REQUEST)
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["error"] is None
    assert body["data"]["topic"] == "Cell Membrane"
    assert body["data"]["sources"] == [{"page": 12, "paragraph_id": "p3", "text": None}]


def test_explain_rejects_empty_context():
    res = client.post("/api/learning/explain", json={**CELL_MEMBRANE_REQUEST, "textbook_context": ""})
    assert res.status_code == 422
