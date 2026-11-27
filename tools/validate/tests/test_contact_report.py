"""Governance V1.3 Phase 7 — Contact report tests (read-only)."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

from .conftest import VALID_ADVISOR, build_repo, write_file

_VALIDATE_ROOT = Path(__file__).resolve().parent.parent


def _load_report_module():
    """Load tools/validate/contact_report.py (package-root CLI module)."""
    path = _VALIDATE_ROOT / "contact_report.py"
    spec = importlib.util.spec_from_file_location("contact_report_cli", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

EVIDENCE_REF = "[[05-Evidence/2026-08-23_测试大学_测试导师_学院官网]]"

DRAFT = f"""---
type: contact
advisor: "[[测试导师]]"
record_state: DRAFT
contact_date:
channel: email
direction: outgoing
basis_evidence_refs:
  - "{EVIDENCE_REF}"
outcome: ""
follow_up_date:
reply_to:
result_evidence_refs: []
tags:
  - phdscout/contact
---

# Draft
"""

ACTUAL = f"""---
type: contact
advisor: "[[测试导师]]"
record_state: ACTUAL
contact_date: 2026-08-23
channel: email
direction: outgoing
basis_evidence_refs:
  - "{EVIDENCE_REF}"
outcome: "email sent; no reply yet"
follow_up_date: 2026-09-02
reply_to:
result_evidence_refs: []
tags:
  - phdscout/contact
---

# Actual
"""


def _repo_with_contacts(tmp_path, advisor_status: str = "已联系"):
    repo = build_repo(tmp_path)
    write_file(repo, "03-Advisors/测试导师.md",
               VALID_ADVISOR.replace("status: 待初筛", f"status: {advisor_status}"))
    write_file(repo, "09-Contacts/2026-08-20_测试大学_测试导师_email_DRAFT.md",
               DRAFT)
    write_file(repo, "09-Contacts/2026-08-23_测试大学_测试导师_email.md",
               ACTUAL)
    return repo


def _run_report(repo: str, as_of: str) -> tuple[int, str]:
    import io
    import sys

    report = _load_report_module()
    old_argv, old_stdout = sys.argv, sys.stdout
    sys.argv = ["contact_report", "--repo", repo, "--as-of", as_of]
    buf = io.StringIO()
    sys.stdout = buf
    try:
        rc = report.main()
    finally:
        sys.stdout = old_stdout
        sys.argv = old_argv
    return rc, buf.getvalue()


def test_contact_report_sections_and_labels(tmp_path):
    repo = _repo_with_contacts(tmp_path)
    rc, out = _run_report(repo, "2026-09-03")
    assert rc == 0
    assert "DRAFTS (1) — NOT SENT" in out
    assert "ACTUAL CONTACTS (1)" in out
    assert "FOLLOW-UPS DUE AS OF 2026-09-03 (1)" in out
    assert "email sent; no reply yet" in out


def test_contact_report_includes_nested_and_legacy_records(tmp_path):
    repo = _repo_with_contacts(tmp_path)
    write_file(repo, "09-Contacts/测试大学/测试导师/另一次联系.md", ACTUAL)
    rc, out = _run_report(repo, "2026-09-03")
    assert rc == 0
    assert "DRAFTS (1) — NOT SENT" in out
    assert "ACTUAL CONTACTS (2)" in out
    assert "FOLLOW-UPS DUE AS OF 2026-09-03 (2)" in out


def test_contact_report_does_not_count_preparation_comparison(tmp_path):
    repo = _repo_with_contacts(tmp_path)
    write_file(repo, "09-Contacts/测试大学/测试导师/交流准备.md",
               "---\ntype: comparison\ncanonical_state: false\n---\n# 交流准备\n")
    rc, out = _run_report(repo, "2026-09-03")
    assert rc == 0
    assert "DRAFTS (1) — NOT SENT" in out
    assert "ACTUAL CONTACTS (1)" in out


def test_contact_report_upcoming_not_due(tmp_path):
    repo = _repo_with_contacts(tmp_path)
    rc, out = _run_report(repo, "2026-09-01")
    assert rc == 0
    assert "FOLLOW-UPS DUE AS OF 2026-09-01 (0)" in out
    assert "UPCOMING FOLLOW-UPS AFTER 2026-09-01 (1)" in out


def test_contact_report_requires_as_of(tmp_path):
    repo = _repo_with_contacts(tmp_path)
    import io
    import sys

    report = _load_report_module()
    old_argv, old_stdout, old_stderr = sys.argv, sys.stdout, sys.stderr
    sys.argv = ["contact_report", "--repo", repo, "--as-of", "2026/09/03"]
    sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
    try:
        rc = report.main()
    finally:
        sys.stderr, sys.stdout = old_stderr, old_stdout
        sys.argv = old_argv
    assert rc == 2


def test_contact_report_read_only(tmp_path):
    repo = _repo_with_contacts(tmp_path)

    def _snapshot(root):
        snap = {}
        for dp, _ds, fs in os.walk(root):
            for fn in fs:
                full = os.path.join(dp, fn)
                snap[full] = (os.path.getsize(full), os.path.getmtime(full))
        return snap

    before = _snapshot(repo)
    rc, _out = _run_report(repo, "2026-09-03")
    import time
    time.sleep(0.05)
    after = _snapshot(repo)
    assert rc == 0
    assert before == after


def test_contact_report_no_contacts(tmp_path):
    repo = build_repo(tmp_path)
    rc, out = _run_report(repo, "2026-09-03")
    assert rc == 0
    assert "DRAFTS (0)" in out
    assert "ACTUAL CONTACTS (0)" in out
    assert "FOLLOW-UPS DUE AS OF 2026-09-03 (0)" in out
