"""Predefined textbook-context fixtures so this module can be built and
tested before the textbook retrieval API exists."""

CELL_MEMBRANE_REQUEST = {
    "topic": "Cell Membrane",
    "textbook_context": "The cell membrane is selectively permeable...",
    "sources": [{"page": 12, "paragraph_id": "p3"}],
    "learning_level": "beginner",
}

# Placeholder output copied from the document's illustrative contract.
# Replace with real Gemini output once the AI service is wired in.
CELL_MEMBRANE_RESPONSE = {
    "topic": "Cell Membrane",
    "explanation_ml": "കോശത്തെ പൊതിഞ്ഞിരിക്കുന്ന നേർത്ത പാളിയാണ്...",
    "key_terms": [{"english": "Cell Membrane", "malayalam": "കോശസ്തരം"}],
    "summary": ["The cell membrane surrounds the cell."],
    "examples": [],
    "sources": [{"page": 12, "paragraph_id": "p3"}],
}
