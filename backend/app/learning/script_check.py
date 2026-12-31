"""Detect and repair corrupted Malayalam script in model output.

Seen live with gemini-3.5-flash-lite (2026-12-25):
- underscores between syllables: "കോ_ശ_സ്ത_ര_മി_ൽ"
- Latin letters glued inside a Malayalam word: "കോEll membrane", "കോen സ്ലില്"

Seen live in the integration run (2026-12-31):
- a word from another language mid-sentence: "Здесь lipids-ൽ" (Russian for "here")

Underscores between Malayalam characters are never meaningful, so they are removed.
Mixed-script words and words in other scripts cannot be repaired safely, so they are
reported and the caller regenerates the answer.
"""

import re
import unicodedata
from typing import Any

from pydantic import BaseModel

_ML = "\u0D00-\u0D7F"
# Zero-width joiners appear inside valid Malayalam words; treat them as part of the word.
_ML_WORD = f"{_ML}\u200c\u200d"

_UNDERSCORE_INSIDE = re.compile(f"(?<=[{_ML_WORD}])_+(?=[{_ML_WORD}])")
# A Malayalam character immediately followed by a Latin letter ("കോEll"). The reverse
# order is legitimate: Malayalam suffixes attach to English words ("ATPയുടെ", "membrane-ൽ").
_MIXED_WORD = re.compile(f"[{_ML}][A-Za-z]")

# Letters a Paalam answer may use: Latin (with accents, for names like Schrödinger),
# Greek (alpha-helix, beta, delta, mu in science), the micro sign, letterlike symbols
# (Å, ℓ) and Malayalam.
# Any other letter (Cyrillic, Devanagari, Tamil, Arabic, CJK, ...) is a foreign script.
_ALLOWED_LETTER = re.compile(
    f"[A-Za-z\u00aa\u00b5\u00ba\u00c0-\u024f\u1e00-\u1eff\u0370-\u03ff\u1f00-\u1fff\u2100-\u214f{_ML}]"
)


def _foreign_words(text: str) -> list[tuple[int, int]]:
    """Spans of letters from a script other than the allowed ones. Works on Unicode
    categories, so digits such as H₂O or 10⁻³ are never counted as letters."""
    spans: list[tuple[int, int]] = []
    start = None
    for i, ch in enumerate(text + " "):
        category = unicodedata.category(ch)
        foreign_letter = category.startswith("L") and not _ALLOWED_LETTER.match(ch)
        # Vowel signs and other marks belong to the foreign word they follow.
        if foreign_letter or (start is not None and category.startswith("M")):
            if start is None:
                start = i
        elif start is not None:
            spans.append((start, i))
            start = None
    return spans


def repair_text(text: str) -> str:
    text = _UNDERSCORE_INSIDE.sub("", text)
    return text.replace("\ufffd", "")


def _near(text: str, start: int, end: int) -> str:
    return text[max(start - 8, 0) : min(end + 8, len(text))]


def problems_in_text(text: str) -> list[str]:
    found = []
    for match in _MIXED_WORD.finditer(text):
        found.append(f"mixed-script word near '{_near(text, match.start(), match.end())}'")
    for start, end in _foreign_words(text):
        found.append(f"word in another language's script '{text[start:end]}' near '{_near(text, start, end)}'")
    return found


def _walk(value: Any, problems: list[str]) -> Any:
    if isinstance(value, str):
        fixed = repair_text(value)
        problems.extend(problems_in_text(fixed))
        return fixed
    if isinstance(value, list):
        return [_walk(item, problems) for item in value]
    if isinstance(value, BaseModel):
        for name in type(value).model_fields:
            setattr(value, name, _walk(getattr(value, name), problems))
        return value
    return value


def repair_and_check(model: BaseModel) -> None:
    """Repair underscores in every text field in place; raise ValueError for corrupted words.

    Used as a `check` for generate_json, so a ValueError triggers one regeneration."""
    problems: list[str] = []
    _walk(model, problems)
    if problems:
        raise ValueError(
            "Malayalam text is corrupted: "
            + "; ".join(problems[:3])
            + ". Write every Malayalam word fully in Malayalam script, and put English words "
            "next to it separated by a space, hyphen or brackets. Use only Malayalam and English; "
            "never use words or letters from any other language."
        )
