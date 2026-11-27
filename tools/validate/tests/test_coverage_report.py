"""Governance V1.3 Phase 5 — read-only coverage report tests.

Requirement (canonical §20.11): the report must be read-only (no repo writes,
no network), correct for DECLARED_SET counting (OUT_OF_SCOPE excluded from the
denominator), N/A for OPEN_WORLD, and must ignore legacy regional scans that
have no coverage audit contract.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

from tests.conftest import build_repo, write_file

_VALIDATE_ROOT = Path(__file__).resolve().parent.parent


def _load_report_module():
    """Load tools/validate/coverage_report.py (package-root CLI module)."""
    path = _VALIDATE_ROOT / "coverage_report.py"
    spec = importlib.util.spec_from_file_location("coverage_report_cli", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

_DECLARED_SCAN = """---
type: regional-scan
name: "测试省高校初筛"
province: "测试省"
city:
scan_date: 2026-09-03
scope: "用户指定的测试省 4 所单位"
discovery_mode: HIGH_YIELD_DISCOVERY
discovery_status: COMPLETE
coverage_audit_version: 1
coverage_audit:
  assessed_at: 2026-09-03
  universe_kind: DECLARED_SET
  universe_description: "用户指定的测试省 4 所单位"
  search_protocol:
    - "official doctoral program pages"
    - "college faculty rosters"
  units:
    - unit_name: "测试大学"
      school_ref: "[[测试大学]]"
      coverage_state: COVERED
      advisor_refs: ["[[测试导师]]"]
      evidence_refs: ["[[测试大学证据]]"]
      note: "protocol-complete"
    - unit_name: "测试大学2"
      coverage_state: COVERED
      evidence_refs: ["[[测试大学证据]]"]
      note: "protocol-complete"
    - unit_name: "测试大学3"
      coverage_state: BLOCKED
      evidence_refs: ["[[测试大学证据]]"]
      note: "官方页经 fallback 后仍不可访问"
    - unit_name: "测试大学4"
      coverage_state: OUT_OF_SCOPE
      note: "当前 profile 明确排除"
  stop_reason: "all declared in-scope units COVERED"
  residuals: []
tags:
  - phdscout/regional-scan
---

# 测试省高校初筛
"""

_OPEN_SCAN = """---
type: regional-scan
name: "测试省开放发现"
province: "测试省"
city:
scan_date: 2026-09-03
scope: "测试省高收益发现"
discovery_mode: HIGH_YIELD_DISCOVERY
discovery_status: COMPLETE
coverage_audit_version: 1
coverage_audit:
  assessed_at: 2026-09-03
  universe_kind: OPEN_WORLD
  universe_description: "测试省高收益发现，无法证明母集闭合"
  search_protocol:
    - "official doctoral program pages"
  units:
    - unit_name: "测试大学"
      school_ref: "[[测试大学]]"
      coverage_state: COVERED
      evidence_refs: ["[[测试大学证据]]"]
      note: "wave-complete"
  stop_reason: "open-world discovery reached protocol saturation"
  residuals: []
tags:
  - phdscout/regional-scan
---

# 测试省开放发现
"""

_LEGACY_SCAN = """---
type: regional-scan
name: "旧扫描"
province: "测试省"
city:
scan_date: 2026-08-21
scope: "旧扫描"
discovery_status: COMPLETE
tags:
  - phdscout/regional-scan
---

# 旧扫描
"""

_EVIDENCE = """---
type: evidence
evidence_mode: SOURCE
subject: "[[测试大学]]"
subject_type: school
source_type: "测试"
publisher: "测试大学"
url: ""
retrieved_at: 2026-09-03
reliability: A
currentness: CURRENT
admission_cycle:
applies_to_programs: []
applies_to_units: []
conflicts_with: []
related_subjects: []
web_audit_status:
claim_tags: []
archived_file: ""
tags: [phdscout/evidence]
---

# 测试大学证据
"""


@pytest.fixture
def coverage_repo(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "02-Schools/测试省高校初筛.md", _DECLARED_SCAN)
    write_file(root, "02-Schools/测试省开放发现.md", _OPEN_SCAN)
    write_file(root, "02-Schools/旧扫描.md", _LEGACY_SCAN)
    write_file(root, "05-Evidence/2026-09-03_测试大学_证据.md", _EVIDENCE)
    # Link resolution: point the evidence ref at the real evidence file name
    # used by the fixture scan ([[测试大学证据]] resolves by basename in the
    # real index; keep both files so basename resolution works).
    return root


def _scans(repo):
    return _load_report_module()._collect_scans(repo)


def test_declared_set_counts_correct(coverage_repo):
    scans = {s.data.get("name"): s for s in _scans(coverage_repo)}
    scan = scans["测试省高校初筛"]
    audit = scan.data["coverage_audit"]
    units = audit["units"]
    assert len(units) == 4
    states = {u["unit_name"]: u["coverage_state"] for u in units}
    assert states == {"测试大学": "COVERED", "测试大学2": "COVERED",
                      "测试大学3": "BLOCKED", "测试大学4": "OUT_OF_SCOPE"}


def test_out_of_scope_excluded_from_denominator(coverage_repo):
    mod = _load_report_module()
    scans = {s.data.get("name"): s for s in _scans(coverage_repo)}
    audit = scans["测试省高校初筛"].data["coverage_audit"]
    # 2 COVERED / 3 in-scope (OUT_OF_SCOPE excluded) -> "2/3 (67%)"
    frac = mod._declared_coverage(audit["units"])
    assert frac == "2/3 (67%)"


def test_open_world_ratio_na(coverage_repo):
    mod = _load_report_module()
    scans = {s.data.get("name"): s for s in _scans(coverage_repo)}
    scan = scans["测试省开放发现"]
    rendered = mod._render(scan)
    assert "OPEN_WORLD coverage fraction: N/A" in rendered
    assert "DECLARED_SCOPE_COVERAGE" not in rendered


def test_legacy_scan_ignored(coverage_repo):
    names = {s.data.get("name") for s in _scans(coverage_repo)}
    assert names == {"测试省高校初筛", "测试省开放发现"}
    assert "旧扫描" not in names


def test_template_scan_ignored(tmp_path):
    from tests.conftest import build_repo as _build
    root = _build(tmp_path)
    # 区域扫描模板含 blank coverage skeleton；report 不得把它当真实 scan。
    write_file(root, "90-Templates/区域扫描模板.md",
               "---\ntype: regional-scan\nname: \"\"\nprovince: \"\"\n"
               "scan_date: \"\"\nscope: \"\"\ncoverage_audit_version: 1\n"
               "coverage_audit:\n  universe_kind:\n  universe_description: \"\"\n"
               "  search_protocol: []\n  units: []\n  stop_reason: \"\"\n"
               "  residuals: []\ntags: [phdscout/regional-scan]\n---\n\n# 模板\n")
    assert _scans(root) == []


def test_report_renders_all_fields(coverage_repo):
    mod = _load_report_module()
    scans = {s.data.get("name"): s for s in _scans(coverage_repo)}
    rendered = mod._render(scans["测试省高校初筛"])
    for expected in ["universe_kind: DECLARED_SET", "units total: 4",
                     "COVERED: 2", "BLOCKED: 1", "OUT_OF_SCOPE: 1",
                     "DECLARED_SCOPE_COVERAGE: 2/3 (67%)",
                     "coverage assessed_at: 2026-09-03",
                     "formal Advisor refs count: 1", "residual count: 0"]:
        assert expected in rendered, expected


def test_report_no_writes_and_no_network(coverage_repo, tmp_path):
    """Running the report CLI must not modify the repo (read-only gate)."""
    from pathlib import Path

    mod = _load_report_module()

    before = {}
    for dirpath, _dirs, files in os.walk(coverage_repo):
        for fn in files:
            p = os.path.join(dirpath, fn)
            before[p] = os.path.getmtime(p)

    # The report imports no network client; enforce by asserting the module
    # does not import urllib/requests/http modules.
    source = Path(mod.__file__).read_text(encoding="utf-8")
    assert "urllib" not in source
    assert "requests" not in source
    assert "http" not in source

    rc = mod.main(["--repo", coverage_repo])
    assert rc == 0

    after = {}
    for dirpath, _dirs, files in os.walk(coverage_repo):
        for fn in files:
            p = os.path.join(dirpath, fn)
            after[p] = os.path.getmtime(p)
    assert before == after


def test_git_status_unchanged_after_report(git_repo_with_coverage):
    """CLI run must leave a git repo completely clean (read-only proof)."""
    mod = _load_report_module()
    root = git_repo_with_coverage
    subprocess.run(["git", "-C", root, "add", "-A"], check=True)
    subprocess.run(["git", "-C", root, "commit", "-q", "-m", "coverage"],
                   check=True)
    rc = mod.main(["--repo", root])
    assert rc == 0
    out = subprocess.run(["git", "-C", root, "status", "--porcelain"],
                         capture_output=True, text=True, check=True).stdout
    assert out.strip() == ""


@pytest.fixture
def git_repo_with_coverage(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "02-Schools/测试省高校初筛.md", _DECLARED_SCAN)
    write_file(root, "05-Evidence/2026-09-03_测试大学_证据.md", _EVIDENCE)
    subprocess.run(["git", "init", "-q", root], check=True)
    subprocess.run(["git", "-C", root, "config", "user.email", "t@t"], check=True)
    subprocess.run(["git", "-C", root, "config", "user.name", "t"], check=True)
    return root
