"""Anonymous Reputation Signals V1 (ARS V1) — focused validator rules.

ARS artifacts (``type: reputation-signal``) are a parallel NONCANONICAL
intelligence family (99-System/Anonymous-Reputation-Signals-V1.md). They are
NOT Evidence, carry no reliability grade, and must never influence scores,
ranking, priority, status, hard blocker, veto risk or Decisions directly.

This module enforces the mechanical part of that contract:

- required minimal frontmatter schema (RS001)
- directory boundary (RS002): 10-Reputation-Signals/ (or 90-Templates/)
- ``canonical_state`` forced to ``false`` (RS003)
- ``advisor`` must resolve to a real Advisor (RS004)
- source/date contracts (RS005–RS007)
- frozen enums for source_class / dimensions / direction / signal_state
  (RS008–RS011)
- independence cluster presence (RS012)
- ``canonical_impact`` forced to exactly ``NONE`` (RS013)
- forbidden second-system fields (RS014) and numeric reputation-score fields
  (RS015)

What this module deliberately does NOT judge (validator boundary): whether an
anonymous claim is true, who the anonymous author is, or whether an
independence cluster assignment is semantically correct.
"""

from __future__ import annotations

from datetime import date
import re


from .links import LinkIndex
from .model import (
    Doc,
    Finding,
    Severity,
    REPUTATION_DIMENSIONS,
    REPUTATION_DIRECTIONS,
    REPUTATION_FORBIDDEN_FIELDS,
    REPUTATION_FORBIDDEN_SCORE_FIELDS,
    REPUTATION_SIGNALS_DIR,
    REPUTATION_SIGNAL_STATES,
    REPUTATION_SOURCE_CLASSES,
)

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL_RE = re.compile(r"^https?://\S+$")

def _is_iso_date(value) -> bool:
    """Accept YAML's native ``date`` scalar and explicit ISO date strings."""
    return (
        type(value) is date
        or isinstance(value, str) and ISO_DATE_RE.fullmatch(value) is not None
    )

ARS_REQUIRED_FIELDS = (
    "type", "canonical_state", "advisor", "source_url", "platform",
    "retrieved_at", "source_class", "dimensions", "direction",
    "signal_state", "independence_cluster", "canonical_impact",
)


def _f(doc: Doc, rule: str, message: str, *, field: str | None = None,
       details: dict | None = None) -> Finding:
    return Finding(rule, Severity.ERROR, doc.relpath, message,
                   field=field, details=details)


def _blank(value) -> bool:
    return value is None or value == "" or value == []


def _is_template(doc: Doc) -> bool:
    return doc.relpath.startswith("90-Templates/")


def check_reputation_signal(doc: Doc, link_index: LinkIndex) -> list[Finding]:
    """ARS V1 focused checker (rule family ``RS*``)."""
    out: list[Finding] = []
    d = doc.data
    template = _is_template(doc)

    # RS002 — directory boundary: real signals live in 10-Reputation-Signals/.
    if not template and not doc.relpath.startswith(f"{REPUTATION_SIGNALS_DIR}/"):
        out.append(_f(
            doc, "RS002",
            f"reputation-signal artifact must live under {REPUTATION_SIGNALS_DIR}/",
            field="type",
        ))

    # RS001 — required minimal schema.
    missing = [k for k in ARS_REQUIRED_FIELDS if k not in d]
    if missing:
        out.append(_f(
            doc, "RS001", "missing required field(s)",
            details={"missing": missing},
        ))

    # RS003 — canonical_state forced false.
    if d.get("canonical_state") is not False:
        out.append(_f(
            doc, "RS003", "canonical_state must be false",
            field="canonical_state",
        ))

    # RS004 — advisor must resolve to a real Advisor (template may stay blank).
    advisor = d.get("advisor")
    if _blank(advisor):
        if not template:
            out.append(_f(
                doc, "RS004", "advisor link required (nonblank)", field="advisor",
            ))
    else:
        resolved = link_index.resolve(str(advisor), type_filter="advisor",
                                      allowed_dirs=["03-Advisors"])
        if not resolved.ok:
            out.append(_f(
                doc, "RS004",
                f"advisor link unresolvable to 03-Advisors advisor: {advisor!r} "
                f"({resolved.reason})",
                field="advisor",
            ))

    # RS005 — source_url http/https (template may stay blank).
    url = d.get("source_url")
    if _blank(url):
        if not template:
            out.append(_f(
                doc, "RS005", "source_url must be an http/https URL (nonblank)",
                field="source_url",
            ))
    elif not isinstance(url, str) or not URL_RE.fullmatch(url.strip()):
        out.append(_f(
            doc, "RS005", f"source_url not http/https: {url!r}",
            field="source_url",
        ))

    # RS016 — platform is required metadata for a real signal.
    platform = d.get("platform")
    if not template and (not isinstance(platform, str) or not platform.strip()):
        out.append(_f(
            doc, "RS016", "platform must be a nonblank string (non-template artifact)",
            field="platform",
        ))

    # RS006 — retrieved_at ISO (template may stay blank).
    retrieved = d.get("retrieved_at")
    if _blank(retrieved):
        if not template:
            out.append(_f(
                doc, "RS006", "retrieved_at must be ISO YYYY-MM-DD (nonblank)",
                field="retrieved_at",
            ))
    elif not _is_iso_date(retrieved):
        out.append(_f(
            doc, "RS006", f"retrieved_at not ISO YYYY-MM-DD: {retrieved!r}",
            field="retrieved_at",
        ))

    # RS007 — published_at blank or ISO.
    published = d.get("published_at")
    if not _blank(published) and not _is_iso_date(published):
        out.append(_f(
            doc, "RS007", f"published_at must be blank or ISO YYYY-MM-DD: {published!r}",
            field="published_at",
        ))

    # RS008 — source_class enum (template may stay blank).
    sclass = d.get("source_class")
    if _blank(sclass):
        if not template:
            out.append(_f(
                doc, "RS008", "source_class required", field="source_class",
            ))
    elif not isinstance(sclass, str) or sclass not in REPUTATION_SOURCE_CLASSES:
        out.append(_f(
            doc, "RS008",
            f"illegal source_class: {sclass!r} (allowed: "
            "ANONYMOUS_FIRST_HAND/PSEUDONYMOUS_FIRST_HAND/SECOND_HAND/"
            "AGGREGATED_OR_REPOST; identified/official sources belong to "
            "05-Evidence, not ARS)",
            field="source_class",
        ))

    # RS009 — dimensions: nonempty list, subset of frozen taxonomy.
    dims = d.get("dimensions")
    if _blank(dims):
        if not template:
            out.append(_f(
                doc, "RS009", "dimensions must be a nonempty list", field="dimensions",
            ))
    else:
        if not isinstance(dims, list):
            out.append(_f(
                doc, "RS009", "dimensions must be a list", field="dimensions",
            ))
        else:
            illegal = [
                x for x in dims
                if not isinstance(x, str) or x not in REPUTATION_DIMENSIONS
            ]
            if illegal:
                out.append(_f(
                    doc, "RS009",
                    f"illegal dimension(s): {illegal!r} (frozen MLCI taxonomy only)",
                    field="dimensions",
                ))

    # RS010 — direction enum (template may stay blank).
    direction = d.get("direction")
    if _blank(direction):
        if not template:
            out.append(_f(
                doc, "RS010", "direction required", field="direction",
            ))
    elif not isinstance(direction, str) or direction not in REPUTATION_DIRECTIONS:
        out.append(_f(
            doc, "RS010",
            f"illegal direction: {direction!r} (allowed: POSITIVE/NEGATIVE/MIXED/NEUTRAL; "
            "positive and negative signals use the identical bar)",
            field="direction",
        ))

    # RS011 — signal_state enum; multi-source states never live on a
    # single-source artifact (they belong to future noncanonical synthesis).
    state = d.get("signal_state")
    if _blank(state):
        if not template:
            out.append(_f(
                doc, "RS011", "signal_state required", field="signal_state",
            ))
    elif not isinstance(state, str) or state not in REPUTATION_SIGNAL_STATES:
        out.append(_f(
            doc, "RS011",
            f"illegal signal_state: {state!r} (allowed: LEAD_ONLY/"
            "SINGLE_SOURCE_SIGNAL/SERIOUS_ALLEGATION_HOLD; multi-source pattern "
            "states are future noncanonical synthesis, not per-file facts)",
            field="signal_state",
        ))

    # RS012 — independence_cluster must be a nonblank string (template may stay blank).
    cluster = d.get("independence_cluster")
    if not template and (not isinstance(cluster, str) or not cluster.strip()):
        out.append(_f(
            doc, "RS012", "independence_cluster required (nonblank string)",
            field="independence_cluster",
        ))

    # RS013 — canonical_impact exactly NONE (template: blank or NONE).
    impact = d.get("canonical_impact")
    if _blank(impact):
        if not template:
            out.append(_f(
                doc, "RS013", "canonical_impact required and must be NONE",
                field="canonical_impact",
            ))
    elif not isinstance(impact, str) or impact != "NONE":
        out.append(_f(
            doc, "RS013",
            f"canonical_impact must be exactly NONE (got {impact!r}); ARS has no "
            "direct score/ranking/priority/status/blocker/veto edge",
            field="canonical_impact",
        ))

    # RS014 — forbidden second-system fields (Advisor/Evidence/Decision clone).
    forbidden = sorted(REPUTATION_FORBIDDEN_FIELDS.intersection(d))
    forbidden.extend(sorted(
        k for k in d
        if isinstance(k, str) and k.startswith("score_") and k not in forbidden
    ))
    if forbidden:
        out.append(_f(
            doc, "RS014",
            "reputation-signal defines forbidden field(s) (ARS is not a second "
            "Advisor/Evidence/Decision system)",
            details={"fields": sorted(set(forbidden))},
        ))

    # RS015 — numeric reputation-score style fields are never legal.
    score_like = sorted(REPUTATION_FORBIDDEN_SCORE_FIELDS.intersection(d))
    if score_like:
        out.append(_f(
            doc, "RS015",
            "reputation-signal defines forbidden numeric reputation-score field(s)",
            details={"fields": score_like},
        ))

    return out
