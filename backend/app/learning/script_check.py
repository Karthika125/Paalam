"""Detect and repair corrupted Malayalam script in model output.

Seen live with gemini-3.5-flash-lite (2026-12-25):
- underscores between syllables: "കോ_ശ_സ്ത_ര_മി_ൽ"
- Latin letters glued inside a Malayalam word: "കോEll membrane", "കോen സ്ലില്"

Underscores between Malayalam characters are never meaningful, so they are removed.
Mixed-script words cannot be repaired safely, so they are reported and the caller
regenerates the answer.
"""

import re
from typing import Any

from pydantic import BaseModel

_ML = "\u0D00-\u0D7F"
# Zero-width joiners appear inside valid Malayalam words; treat them as part of the word.
_ML_WORD = f"{_ML}\u200c\u200d"

_UNDERSCORE_INSIDE = re.compile(f"(?<=[{_ML_WORD}])_+(?=[{_ML_WORD}])")
# A Malayalam character immediately followed by a Latin letter ("കോEll"). The reverse
# order is legitimate: Malayalam suffixes attach to English words ("ATPയുടെ", "membrane-ൽ").
_MIXED_WORD = re.compile(f"[{_ML}][A-Za-z]")


def repair_text(text: str) -> str:
    text = _UNDERSCORE_INSIDE.sub("", text)
    return text.replace("\ufffd", "")


def problems_in_text(text: str) -> list[str]:
    found = []
    for match in _MIXED_WORD.finditer(text):
        start, end = max(match.start() - 8, 0), min(match.end() + 8, len(text))
        found.append(f"mixed-script word near '{text[start:end]}'")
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
            "Malayalam text is corrupted (Latin letters inside Malayalam words): "
            + "; ".join(problems[:3])
            + ". Write every Malayalam word fully in Malayalam script, and put English words "
            "next to it separated by a space, hyphen or brackets."
        )
