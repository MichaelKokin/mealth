"""Words MEALTH never says in its own voice: advice, and anything that turns numbers or a document into a diagnosis.

A document's own words may say anything: they are quoted («…» or "…") and labelled as the document's wording, so the
check looks only at the text outside quotes.
"""
from __future__ import annotations

import re

BANNED = {
    "en": (r"\bshould\b", r"\bbetter\b", r"\brecommend", r"\bnormal\b", r"\bdiagnos", r"\byou have\b", r"\bsuffer",
           r"\bsign of\b", r"\bindicates?\b", r"\bmeans that\b", r"\bcaused by\b", r"\bdue to\b"),
    "ru": (r"стоит", r"лучше", r"советуем", r"рекоменд", r"норм", r"диагноз", r"у вас\b", r"страда", r"означает",
           r"признак", r"из-за", r"вызван"),
    "es": (r"deber[ií]a", r"\bmejor", r"recomend", r"\bnormal\b", r"diagn[oó]s", r"\btienes\b", r"padece", r"significa",
           r"se[ñn]al de", r"debido a", r"causad"),
}
QUOTES = re.compile(r"«[^»]*»|\"[^\"]*\"|“[^”]*”")


def outside_quotes(text: str) -> str:
    return QUOTES.sub(" ", str(text or ""))


def problems(text: str) -> list:
    """The banned patterns found in the text outside quotes, in any of the languages."""
    plain = outside_quotes(text).lower()
    return [pattern for patterns in BANNED.values() for pattern in patterns if re.search(pattern, plain)]
