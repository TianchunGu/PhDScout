"""PhDScout knowledge-base deterministic validator (shared model constants and types)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Enums frozen by V1.1 Governance (single source of truth lives in 99-System/
# 数据模型与字段规范.md; these constants mirror it for mechanical checks).
# ---------------------------------------------------------------------------

class Severity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"


ADVISOR_STATUS = frozenset({
    "待初筛", "初筛通过", "深度调查", "准备联系",
    "已联系", "已回复", "进一步沟通", "重点候选", "排除",
})

ADVISOR_PRIORITY = frozenset({"P0", "P1", "P2", "P3", "PX"})

DOCTORAL_SUPERVISOR = frozenset({"yes", "no", "unknown"})

INVESTIGATION_STATUS = frozenset({"NOT_STARTED", "PARTIAL", "COMPLETE", "STALE"})

TRIPLE_STATE = frozenset({"CLEAR", "PRESENT", "UNRESOLVED"})

FORBIDDEN_TRIPLE_STATES = frozenset({
    "NOT_APPLICABLE", "YES", "NO", "YES（条件性）", "POSSIBLE", "LIKELY",
})

RESEARCH_TOPICS_VOCAB = frozenset({
    "gpu", "parallel-computing", "heterogeneous-computing", "computer-architecture",
    "accelerator-architecture", "distributed-systems", "storage-systems",
    "operating-systems", "system-software", "compiler", "runtime", "edge-systems",
    "resource-scheduling", "ml-systems", "llm-inference", "ai-infrastructure",
    "serving-systems",
})

SCORE_DIMENSIONS = (
    "score_research_fit",
    "score_admission_feasibility",
    "score_research_strength",
    "score_platform_resources",
    "score_mentoring",
    "score_graduation_safety",
    "score_funding",
    "score_location",
    "score_career",
)

SCORE_WEIGHTS = {
    "score_research_fit": 20,
    "score_admission_feasibility": 20,
    "score_research_strength": 15,
    "score_platform_resources": 10,
    "score_mentoring": 10,
    "score_graduation_safety": 10,
    "score_funding": 5,
    "score_location": 5,
    "score_career": 5,
}

SCORE_CONFIDENCE = frozenset({"low", "medium", "high"})

SCHOOL_INSTITUTION_TYPE = frozenset({"高校", "科研院所", "军事院校", "其他博士招生单位"})

EVIDENCE_RELIABILITY = frozenset({"A", "A-", "B", "C", "D"})

EVIDENCE_CURRENTNESS = frozenset({"CURRENT", "HISTORICAL", "SUPERSEDED", "UNKNOWN"})

WEB_AUDIT_STATUS = frozenset({"PASS", "PARTIAL", "UNKNOWN", "FAILED"})

DISCOVERY_MODE = frozenset({
    "HIGH_YIELD_DISCOVERY", "PROVINCE_CENSUS", "CITY_EXPANSION",
    "RESIDUAL_SCAN", "REFRESH",
})

DISCOVERY_STATUS = frozenset({"NOT_STARTED", "PARTIAL", "COMPLETE", "STALE"})

# Entities recognized by the validator. "index" pages and pure prose pages are
# allowed to exist without type, but real entity files must use one of these.
RECOGNIZED_TYPES = frozenset({
    "advisor", "school", "regional-scan", "evidence", "decision", "contact",
    "research-area", "profile", "dashboard", "system-spec", "changelog",
    "index", "deep-dive-log", "comparison", "reputation-signal",
})

# ---------------------------------------------------------------------------
# Anonymous Reputation Signals V1 (ARS V1) — parallel NONCANONICAL intelligence.
# Canonical ownership lives in 99-System/Anonymous-Reputation-Signals-V1.md;
# these constants mirror it for mechanical checks. ARS artifacts are NOT
# Evidence: they carry no reliability, no score impact, no decision impact.
# ---------------------------------------------------------------------------

REPUTATION_SIGNALS_DIR = "10-Reputation-Signals"

REPUTATION_SOURCE_CLASSES = frozenset({
    "ANONYMOUS_FIRST_HAND", "PSEUDONYMOUS_FIRST_HAND",
    "SECOND_HAND", "AGGREGATED_OR_REPOST",
})

REPUTATION_DIMENSIONS = frozenset({
    "SUPERVISION_FEEDBACK", "AUTONOMY", "WORKLOAD_BOUNDARIES",
    "AUTHORSHIP_CREDIT", "PROJECT_BURDEN", "GRADUATION_PRACTICE",
    "RESPECT_CONFLICT", "CAREER_SUPPORT", "FINANCIAL_PRACTICE",
})

REPUTATION_DIRECTIONS = frozenset({"POSITIVE", "NEGATIVE", "MIXED", "NEUTRAL"})

REPUTATION_SIGNAL_STATES = frozenset({
    "LEAD_ONLY", "SINGLE_SOURCE_SIGNAL", "SERIOUS_ALLEGATION_HOLD",
})

# Fields that would turn a reputation signal into a second Advisor/Evidence/
# Decision system. Presence in a reputation-signal artifact is an ERROR.
REPUTATION_FORBIDDEN_FIELDS = frozenset({
    "evidence_mode", "reliability", "source_refs",
    "status", "priority",
    "score_total", "score_confidence", "score_profile_version", "score_as_of",
    *SCORE_DIMENSIONS,
    "hard_blocker_status", "veto_risk_status", "risk_evidence",
    "decision_date", "from_status", "to_status",
})

# Numeric reputation-score style fields (never legal in any ARS artifact).
REPUTATION_FORBIDDEN_SCORE_FIELDS = frozenset({
    "reputation_score", "culture_score", "negative_count_score",
    "risk_probability", "sentiment_score", "score_delta",
})

# Regional shadow status keys (V1.1 governance: 禁止省份/区域专属 YAML 状态字段).
#
# Detection is STRUCTURAL, not a whitelist of known region prefixes: a shadow
# key is an independent uppercase snake-case status/progress field anchored on
# the STATUS suffix (e.g. SHAANXI_CORE_SCAN_STATUS, ANHUI_CORE_SCAN_STATUS,
# TOTALLY_NEW_REGION_STATUS). This is future-proof: scanning a brand-new
# region never requires a validator whitelist update, while harmless uppercase
# non-status keys (e.g. API_URL) are deliberately NOT flagged.
#
# Legacy keys already present in real files are preserved as LEGACY (full
# mode -> WARNING); newly staged shadow keys are forbidden (ERROR). The
# canonical Regional Scan fields (type/name/province/city/scan_date/scope/
# discovery_mode/discovery_status/tags) are all lower-case and never match.
REGIONAL_SHADOW_STATUS_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*STATUS$")


def is_regional_shadow_status_key(key: str) -> bool:
    """True if `key` has the form of a forbidden province/region shadow
    status field (uppercase snake-case, STATUS suffix)."""
    return isinstance(key, str) and bool(REGIONAL_SHADOW_STATUS_KEY_RE.match(key))

# Keys that are forbidden in active template YAML (deferred / not-planned).
FORBIDDEN_TEMPLATE_KEYS = (
    "schema_version", "decision_kind", "decision_topic",
    "doctoral_units", "phd_programs",
)

FORBIDDEN_ACTIVE_TYPES = ("institute",)

# Runtime / cache files that should never be tracked by git.
TRACKED_RUNTIME_PATTERNS = (
    ".DS_Store",
    ".obsidian/workspace.json",
    ".obsidian/workspace-mobile.json",
    ".obsidian/plugins/recent-files-obsidian/data.json",
    ".trash/",
    ".cache/web-audit/",
    ".venv",
    "__pycache__",
    ".pytest_cache",
)


@dataclass
class Finding:
    rule_id: str
    severity: Severity
    path: str
    message: str
    field: Optional[str] = None
    line: Optional[int] = None
    details: Optional[dict[str, Any]] = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "path": self.path,
            "message": self.message,
        }
        if self.field is not None:
            d["field"] = self.field
        if self.line is not None:
            d["line"] = self.line
        if self.details is not None:
            d["details"] = self.details
        return d


@dataclass
class Doc:
    """A Markdown file with parsed frontmatter."""

    path: str
    relpath: str
    frontmatter_raw: str
    data: dict[str, Any]
    yaml_ok: bool
    duplicate_keys: list[str] = field(default_factory=list)
    parse_error: Optional[str] = None
    has_frontmatter: bool = True


@dataclass
class Options:
    repo: str = "."
    staged: bool = False
    json: bool = False
