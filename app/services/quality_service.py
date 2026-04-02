from __future__ import annotations

import re

from app.schemas.enums import QualityTag

_HEDGE = re.compile(
    r"\b(i\s+don'?t\s+know|unable to answer|cannot answer|as an ai)\b",
    re.IGNORECASE,
)


class QualityService:
    """Lightweight heuristics for tagging outputs."""

    def __init__(self, min_chars: int = 12) -> None:
        self._min_chars = min_chars

    def classify(self, text: str | None) -> QualityTag:
        if text is None or not str(text).strip():
            return QualityTag.bad
        s = str(text).strip()
        if len(s) < self._min_chars:
            return QualityTag.uncertain
        if _HEDGE.search(s):
            return QualityTag.uncertain
        return QualityTag.good
