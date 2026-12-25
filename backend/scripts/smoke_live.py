"""Live smoke test: every learning/speech endpoint against real Gemini, plus one
end-to-end run (rendered textbook page -> OCR -> retrieve -> explain).

This makes real, billed Gemini calls (about 20), so it is a manual check, not part of pytest.
Needs GEMINI_API_KEY in backend/.env.

Usage (from backend/):  python scripts/smoke_live.py [out_dir]
Prints one line per call; writes full responses (and synth.wav) to out_dir, by default a
new temporary folder, so nothing is written into the repo. Never prints the API key.
"""

import base64
import json
import os
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
backend_dir = Path(__file__).resolve().parents[1]
out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="paalam-smoke-"))
out_dir.mkdir(parents=True, exist_ok=True)
os.environ["TEXTBOOK_DATA_DIR"] = str(out_dir / "data")  # keep test data out of the repo
sys.path.insert(0, str(backend_dir))
os.chdir(backend_dir)

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app, raise_server_exceptions=False)
results: dict = {}
report: list[str] = []

PASSAGE = (
    "8.5.1 Cell Membrane\n\n"
    "The cell membrane is composed of lipids that are arranged in a bilayer. The lipids are arranged "
    "within the membrane with the polar head towards the outer sides and the hydrophobic tails towards "
    "the inner part. Later, biochemical investigation showed that the cell membrane also possesses "
    "protein and carbohydrate. The fluid nature of the membrane is important for functions like cell "
    "growth, formation of intercellular junctions, secretion, endocytosis and cell division. One of the "
    "most important functions of the plasma membrane is the transport of molecules across it. The "
    "membrane is selectively permeable to some molecules present on either side of it."
)
SOURCES = [{"page": 12, "paragraph_id": "p2", "text": PASSAGE.split("\n\n")[1][:200]}]
BASE = {"topic": "Cell Membrane", "textbook_context": PASSAGE, "sources": SOURCES, "learning_level": "beginner"}


def call(name, method, path, **kwargs):
    started = time.monotonic()
    res = getattr(client, method)(path, **kwargs)
    took = time.monotonic() - started
    try:
        body = res.json()
    except ValueError:
        body = {"raw": res.text[:500]}
    results[name] = {"status": res.status_code, "seconds": round(took, 1), "body": body}
    ok = res.status_code < 400 and body.get("success") is True
    err = "" if ok else f"  error: {body.get('error')}"
    report.append(f"{'OK  ' if ok else 'FAIL'} {name:<22} {res.status_code}  {took:5.1f}s{err}")
    return body.get("data") if ok else None


# 1. content endpoints
explain = call("explain", "post", "/api/learning/explain", json=BASE)
call("explain_english_heavy", "post", "/api/learning/explain", json={**BASE, "language_balance": "english_heavy"})
call("summarise", "post", "/api/learning/summarise", json=BASE)
call("examples", "post", "/api/learning/examples", json=BASE)
quiz = call("quiz_generate", "post", "/api/learning/quiz/generate", json={**BASE, "num_questions": 4, "short_answer_count": 1})

# 2. grounding: a topic the passage does not cover
call("explain_off_topic", "post", "/api/learning/explain",
     json={**BASE, "topic": "Photosynthesis in C4 plants"})

# 3. evaluation with one right, one wrong, and a short answer
if quiz and quiz.get("questions"):
    answers = []
    for i, q in enumerate(quiz["questions"]):
        if q["type"] == "mcq":
            pick = q["correct_index"] if i == 0 else (q["correct_index"] + 1) % len(q["options"])
            answers.append({"question_id": q["id"], "selected_index": pick})
        else:
            answers.append({"question_id": q["id"], "answer_text": "ചില തന്മാത്രകൾ മാത്രം കടന്നുപോകാൻ അനുവദിക്കുന്നു"})
    call("quiz_evaluate", "post", "/api/learning/quiz/evaluate",
         json={"topic": "Cell Membrane", "questions": quiz["questions"], "answers": answers})

call("offline_pack", "post", "/api/learning/offline-pack", json={**BASE, "num_questions": 3})

# 4. speech round trip: synthesize Malayalam, then transcribe it back
speech_text = (explain or {}).get("explanation_ml", "കോശസ്തരം കോശത്തെ പൊതിയുന്നു.")[:300]
synth = call("synthesize", "post", "/api/speech/synthesize", json={"text": speech_text})
if synth:
    wav = base64.b64decode(synth["audio_base64"])
    (out_dir / "synth.wav").write_bytes(wav)
    results["synthesize"]["body"]["data"]["audio_base64"] = f"<{len(wav)} bytes, saved to synth.wav>"
    call("transcribe", "post", "/api/speech/transcribe", content=wav, headers={"Content-Type": "audio/wav"})

# 5. end to end: render a page image -> upload -> process (OCR + embeddings) -> retrieve -> explain
img = Image.new("RGB", (1400, 1000), "white")
draw = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("arial.ttf", 26)
except OSError:
    font = ImageFont.load_default()
y = 40
for para in PASSAGE.split("\n\n"):
    words, line = para.split(), ""
    for w in words:
        if draw.textlength(line + " " + w, font=font) > 1300:
            draw.text((50, y), line, fill="black", font=font)
            y, line = y + 38, w
        else:
            line = (line + " " + w).strip()
    draw.text((50, y), line, fill="black", font=font)
    y += 70
buf = BytesIO()
img.save(buf, format="PNG")
up = call("e2e_upload", "post", "/api/textbook/upload",
          data={"chapter_id": "smoke-cell", "chapter_title": "Cell: The Unit of Life", "page": "12"},
          files={"file": ("page12.png", buf.getvalue(), "image/png")})
if up:
    proc = call("e2e_process", "post", "/api/textbook/process", json={"chapter_id": "smoke-cell"})
    if proc:
        ret = call("e2e_retrieve", "post", "/api/textbook/retrieve",
                   json={"chapter_id": "smoke-cell", "query": "What is the function of the cell membrane?", "top_k": 3})
        if ret:
            call("e2e_explain", "post", "/api/learning/explain", json={
                "topic": ret["topic"], "textbook_context": ret["content"], "sources": ret["sources"],
            })

(out_dir / "responses.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n".join(report))
print(f"\nFull responses: {out_dir}")
