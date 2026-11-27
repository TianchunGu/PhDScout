"""Publication Research Engine V1 - deterministic title normalization.

Only deterministic, lossless-ish text cleaning. NO semantic rewriting, NO LLM
title correction, NO fuzzy replacement. The formal bibliographic title in
Evidence always comes from the authoritative source; normalization exists only
to make deterministic dedupe possible across snapshot variants.
"""

from __future__ import annotations

import re
import unicodedata

_WS_RE = re.compile(r"\s+")


def normalize_title(title: str) -> str:
    """Deterministic title normalization for dedupe comparison."""
    if not title:
        return ""
    # Unicode NFC normalize.
    t = unicodedata.normalize("NFC", title)
    # XML entities were already decoded by the parser; collapse whitespace.
    t = _WS_RE.sub(" ", t).strip()
    # Normalize trivial punctuation spacing (e.g. "foo ," -> "foo,").
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r"([(])\s+", r"\1", t)
    t = re.sub(r"\s+([)])", r"\1", t)
    # P6-F9: strip exactly ONE terminal ASCII period (bibliographic source
    # variant: DBLP "Paper title." vs ledger "Paper title"). Deliberately NOT
    # applied to ".." / "..." endings (ellipsis is meaningful) and never to
    # "?" / "!" / ":" / ";" endings (semantically meaningful). This is a
    # deterministic lossless-ish bibliographic variant, NOT fuzzy matching.
    if t.endswith(".") and not t.endswith(".."):
        t = t[:-1]
    # Collapse multiple punctuation repeats caused by source quirks is NOT done
    # here (that can hide real differences); keep it deterministic & minimal.
    return t.lower()


def normalize_doi(doi: str) -> str:
    """Deterministic DOI normalization: strip URL prefixes -> bare DOI.

    Accepts: '10.xxxx/yyy', 'https://doi.org/10.xxxx/yyy',
    'http://dx.doi.org/10.xxxx/yyy'. Returns lowercase trimmed bare DOI.
    No fuzzy logic; a value that is not deterministically a DOI returns ''.
    """
    if not doi:
        return ""
    d = doi.strip()
    # Strip known URL prefixes (both with/without trailing '/').
    lowered = d.lower()
    for prefix in ("https://doi.org/", "http://doi.org/",
                   "https://dx.doi.org/", "http://dx.doi.org/"):
        if lowered.startswith(prefix):
            d = d[len(prefix):]
            break
    d = d.strip()
    if not d:
        return ""
    # A DOI must start with '10.' (prefix). Keep only if it looks like a DOI.
    if not d.lower().startswith("10."):
        return ""
    return d.lower()


def safe_xml_text(value: str | None) -> str:
    """Decode common XML entities deterministically (parser usually does it)."""
    if not value:
        return ""
    return value.replace("&amp;", "&").replace("&lt;", "<").replace(
        "&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")
