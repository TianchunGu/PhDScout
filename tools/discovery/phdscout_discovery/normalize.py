"""Small deterministic normalization helpers."""

from __future__ import annotations

import re
import unicodedata

_SPACE = re.compile(r"\s+")


def clean_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return _SPACE.sub(" ", unicodedata.normalize("NFC", value).strip())


def normalized_name(value: object) -> str:
    return clean_text(value).casefold()


def canonical_openalex_id(value: object, prefix: str) -> str:
    text = clean_text(value)
    if not text:
        return ""
    token = text.rsplit("/", 1)[-1].upper()
    if not re.fullmatch(rf"{re.escape(prefix.upper())}\d+", token):
        return ""
    return f"https://openalex.org/{token}"
