"""Governance V1.3 Phase 7 — Contact / Feedback V1 validator tests."""

from __future__ import annotations

import pytest

from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Severity
from phdscout_validate.contact_feedback import check_contact

from .conftest import VALID_ADVISOR, VALID_EVIDENCE, build_repo, git_init, git_stage, write_file


def _load(text, relpath="09-Contacts/c.md"):
    return load_frontmatter_text(text, relpath, relpath)


def _idx(repo):
    from phdscout_validate.frontmatter import load_all_markdown
    docs = load_all_markdown(repo, [
        "00-Home", "01-Profile", "02-Schools", "03-Advisors",
        "04-Research-Areas", "05-Evidence", "06-Comparisons",
        "07-Decisions", "08-Logs", "09-Contacts", "90-Templates", "99-System",
    ])
    by_rel = {d.relpath: d for d in docs if d.has_frontmatter}
    return LinkIndex(by_rel)


def _advisor_with_status(repo, status: str) -> None:
    """Overwrite the fixture advisor's current status on disk."""
    text = VALID_ADVISOR.replace("status: 待初筛", f"status: {status}")
    write_file(repo, "03-Advisors/测试导师.md", text)


def _errors(findings):
    return [f for f in findings if f.severity == Severity.ERROR]


def _ids(findings):
    return {f.rule_id for f in findings if f.severity == Severity.ERROR}


EVIDENCE_REF = "[[05-Evidence/2026-08-23_测试大学_测试导师_学院官网]]"

BASE_DRAFT = f"""---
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

# Contact Draft
"""

BASE_ACTUAL = f"""---
type: contact
advisor: "[[测试导师]]"
record_state: ACTUAL
contact_date: 2026-08-23
channel: email
direction: outgoing
basis_evidence_refs:
  - "{EVIDENCE_REF}"
outcome: "email sent; no reply yet"
follow_up_date:
reply_to:
result_evidence_refs: []
tags:
  - phdscout/contact
---

# Contact Record
"""


def _check(text, repo, relpath="09-Contacts/c.md"):
    return check_contact(_load(text, relpath), _idx(repo))


# --- valid shapes -------------------------------------------------------------

def test_valid_draft_pass(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    assert _errors(_check(BASE_DRAFT, repo)) == []


def test_valid_actual_outgoing_pass(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    assert _errors(_check(BASE_ACTUAL, repo)) == []


def test_valid_actual_incoming_pass(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已回复")
    text = BASE_ACTUAL.replace("direction: outgoing", "direction: incoming")
    assert _errors(_check(text, repo)) == []


def test_valid_actual_bidirectional_pass(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "进一步沟通")
    text = (BASE_ACTUAL.replace("direction: outgoing",
                                "direction: bidirectional")
            .replace('outcome: "email sent; no reply yet"',
                     'outcome: "online meeting completed"'))
    assert _errors(_check(text, repo)) == []


@pytest.mark.parametrize(("progress", "direction", "advisor_status"), [
    ("AWAITING_MEETING_TIME", "incoming", "已回复"),
    ("INTERVIEW_PENDING", "incoming", "已回复"),
    ("NO_CURRENT_QUOTA", "incoming", "已回复"),
    ("APPLICANT_WITHDREW", "outgoing", "排除"),
])
def test_actual_can_record_progress_result(tmp_path, progress, direction, advisor_status):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, advisor_status)
    text = BASE_ACTUAL.replace("direction: outgoing", f"direction: {direction}")
    text = text.replace("follow_up_date:", f"progress_result: {progress}\nfollow_up_date:")
    assert _errors(_check(text, repo)) == []


@pytest.mark.parametrize("progress", ["UNKNOWN", "[DECLINED]", "false"])
def test_actual_rejects_invalid_progress_result(tmp_path, progress):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    text = BASE_ACTUAL.replace("follow_up_date:", f"progress_result: {progress}\nfollow_up_date:")
    assert _ids(_check(text, repo)) == {"CT024"}


def test_draft_progress_result_must_be_blank(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    blank = BASE_DRAFT.replace("follow_up_date:", "progress_result:\nfollow_up_date:")
    marked = blank.replace("progress_result:", "progress_result: INTERVIEW_PENDING")
    assert _errors(_check(blank, repo)) == []
    assert _ids(_check(marked, repo)) == {"CT024"}


def test_historical_outgoing_plus_current_key_candidate_pass(tmp_path):
    """An old ACTUAL outgoing contact + current Advisor status 重点候选 is legal:
    current status may be ahead of historical contact events."""
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "重点候选")
    assert _errors(_check(BASE_ACTUAL, repo)) == []


def test_reply_to_same_advisor_ok(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已回复")
    write_file(repo, "09-Contacts/2026-08-20_测试大学_测试导师_email.md",
               BASE_ACTUAL.replace("contact_date: 2026-08-23",
                                   "contact_date: 2026-08-20"))
    reply = (BASE_ACTUAL
             .replace("record_state: ACTUAL", "record_state: ACTUAL")
             .replace("direction: outgoing", "direction: incoming")
             .replace("contact_date: 2026-08-23", "contact_date: 2026-08-25")
             .replace("outcome: \"email sent; no reply yet\"",
                      "outcome: \"advisor replied: interested, contact in Nov\"")
             .replace("reply_to:",
                      'reply_to: "[[09-Contacts/2026-08-20_测试大学_测试导师_email]]"'))
    assert _errors(_check(reply, repo, "09-Contacts/2026-08-25_测试大学_测试导师_email.md")) == []


# --- enum / field errors --------------------------------------------------------

def test_invalid_record_state_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    assert "CT002" in _ids(_check(BASE_DRAFT.replace("record_state: DRAFT",
                                                     "record_state: SENT"), repo))


def test_invalid_channel_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    assert "CT003" in _ids(_check(BASE_DRAFT.replace("channel: email",
                                                     "channel: whatsapp"), repo))


def test_invalid_direction_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    assert "CT004" in _ids(_check(BASE_ACTUAL.replace("direction: outgoing",
                                                      "direction: sideways"), repo))


def test_draft_with_contact_date_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    text = BASE_DRAFT.replace("contact_date:", "contact_date: 2026-09-03")
    assert "CT005" in _ids(_check(text, repo))


def test_draft_with_outcome_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    text = BASE_DRAFT.replace('outcome: ""', 'outcome: "likely positive"')
    assert "CT006" in _ids(_check(text, repo))


def test_draft_with_result_evidence_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    text = BASE_DRAFT.replace(
        "result_evidence_refs: []",
        f'result_evidence_refs:\n  - "{EVIDENCE_REF}"')
    assert "CT007" in _ids(_check(text, repo))


def test_draft_no_basis_evidence_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    text = BASE_DRAFT.replace(f'  - "{EVIDENCE_REF}"\n', "")
    assert "CT009" in _ids(_check(text, repo))


def test_draft_direction_must_be_outgoing(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    text = BASE_DRAFT.replace("direction: outgoing", "direction: incoming")
    assert "CT008" in _ids(_check(text, repo))


def test_draft_for_early_stage_advisor_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "待初筛")  # build_repo default
    assert "CT023" in _ids(_check(BASE_DRAFT, repo))


def test_draft_for_excluded_advisor_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "排除")
    assert "CT023" in _ids(_check(BASE_DRAFT, repo))


def test_actual_missing_contact_date_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    text = BASE_ACTUAL.replace("contact_date: 2026-08-23", "contact_date:")
    assert "CT010" in _ids(_check(text, repo))


def test_actual_blank_outcome_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    text = BASE_ACTUAL.replace('outcome: "email sent; no reply yet"',
                               'outcome: ""')
    assert "CT012" in _ids(_check(text, repo))


def test_invalid_follow_up_date_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    text = BASE_ACTUAL.replace("follow_up_date:", "follow_up_date: 2026/09/30")
    assert "CT014" in _ids(_check(text, repo))


def test_follow_up_before_contact_date_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    text = BASE_ACTUAL.replace("follow_up_date:", "follow_up_date: 2026-08-20")
    assert "CT015" in _ids(_check(text, repo))


# --- resolution errors ------------------------------------------------------------

def test_unresolvable_advisor_error(tmp_path):
    repo = build_repo(tmp_path)
    text = BASE_DRAFT.replace("[[测试导师]]", "[[不存在]]")
    assert "CT016" in _ids(_check(text, repo))


def test_unresolvable_basis_evidence_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    text = BASE_DRAFT.replace(EVIDENCE_REF, "[[05-Evidence/不存在的证据]]")
    assert "CT017" in _ids(_check(text, repo))


def test_unresolvable_result_evidence_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    text = BASE_ACTUAL.replace(
        "result_evidence_refs: []",
        'result_evidence_refs:\n  - "[[05-Evidence/不存在的证据]]"')
    assert "CT018" in _ids(_check(text, repo))


def test_reply_to_unresolvable_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已回复")
    text = (BASE_ACTUAL.replace("direction: outgoing", "direction: incoming")
            .replace("reply_to:",
                     'reply_to: "[[09-Contacts/不存在的联系]]"'))
    assert "CT019" in _ids(_check(text, repo))


def test_reply_to_self_reference_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已回复")
    rel = "09-Contacts/2026-08-25_测试大学_测试导师_email.md"
    text = (BASE_ACTUAL.replace("direction: outgoing", "direction: incoming")
            .replace("outcome: \"email sent; no reply yet\"",
                     "outcome: \"advisor replied\"")
            .replace("reply_to:",
                     'reply_to: "[[09-Contacts/2026-08-25_测试大学_测试导师_email]]"'))
    write_file(repo, rel, text)
    from phdscout_validate.frontmatter import load_frontmatter
    findings = check_contact(load_frontmatter(str(tmp_path / "repo" / rel), rel),
                             _idx(repo))
    assert "CT021" in _ids(findings)


def test_reply_to_different_advisor_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已回复")
    # Another advisor exists with a compatible contact record.
    other = VALID_ADVISOR.replace("name: \"测试导师\"", "name: \"其他导师\"")
    write_file(repo, "03-Advisors/其他导师.md", other)
    write_file(repo, "09-Contacts/2026-08-20_测试大学_其他导师_email.md",
               BASE_ACTUAL.replace("[[测试导师]]", "[[其他导师]]")
               .replace("contact_date: 2026-08-23", "contact_date: 2026-08-20"))
    text = (BASE_ACTUAL.replace("direction: outgoing", "direction: incoming")
            .replace("reply_to:",
                     'reply_to: "[[09-Contacts/2026-08-20_测试大学_其他导师_email]]"'))
    assert "CT020" in _ids(_check(text, repo))


def test_contact_status_forbidden_error(tmp_path):
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "准备联系")
    text = BASE_DRAFT.replace("tags:", "status: 已联系\ntags:")
    assert "CT022" in _ids(_check(text, repo))


# --- full-runner wiring -----------------------------------------------------------

def test_full_runner_scans_canonical_contact_directory(tmp_path):
    """The canonical contact directory is active and invokes Contact V1 rules."""
    from phdscout_validate.model import Options
    from phdscout_validate.runner import ENTITY_SUBDIRS, run_full
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    write_file(repo, "09-Contacts/2026-09-03_测试大学_测试导师_email.md",
               BASE_ACTUAL.replace("[[测试导师]]", "[[不存在]]"))
    findings = run_full(Options(repo=repo))
    assert "09-Contacts" in ENTITY_SUBDIRS
    assert any(f.rule_id == "CT016"
               and f.path == "09-Contacts/2026-09-03_测试大学_测试导师_email.md"
               for f in findings)


def test_contact_valid_no_errors_full_runner(tmp_path):
    from phdscout_validate.model import Options
    from phdscout_validate.runner import run_full
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    write_file(repo, "09-Contacts/2026-08-23_测试大学_测试导师_email.md",
               BASE_ACTUAL)
    findings = run_full(Options(repo=repo))
    assert not any(f.path.startswith("09-Contacts/")
                   and f.severity == Severity.ERROR for f in findings)


def test_full_runner_scans_nested_contact_and_resolves_reply(tmp_path):
    from phdscout_validate.model import Options
    from phdscout_validate.runner import run_full
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已回复")
    original = "09-Contacts/测试大学/测试导师/原联系.md"
    reply = "09-Contacts/测试大学/测试导师/回复.md"
    write_file(repo, original, BASE_ACTUAL)
    write_file(repo, reply, BASE_ACTUAL.replace("direction: outgoing", "direction: incoming")
               .replace("reply_to:", f'reply_to: "[[{original[:-3]}]]"'))
    findings = run_full(Options(repo=repo))
    assert not any(f.path in (original, reply) and f.severity == Severity.ERROR
                   for f in findings)
    write_file(repo, reply, BASE_ACTUAL.replace("[[测试导师]]", "[[不存在]]"))
    assert any(f.path == reply and f.rule_id == "CT016"
               for f in run_full(Options(repo=repo)))


def test_staged_runner_resolves_nested_reply_from_index(tmp_path):
    from phdscout_validate.model import Options
    from phdscout_validate.runner import run_staged
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已回复")
    original = "09-Contacts/测试大学/测试导师/原联系.md"
    write_file(repo, original, BASE_ACTUAL)
    git_init(repo)
    reply = "09-Contacts/测试大学/测试导师/回复.md"
    write_file(repo, reply, BASE_ACTUAL.replace("direction: outgoing", "direction: incoming")
               .replace("reply_to:", f'reply_to: "[[{original[:-3]}]]"'))
    git_stage(repo, reply)
    assert not any(f.path == reply and f.severity == Severity.ERROR
                   for f in run_staged(Options(repo=repo)))


def test_contact_resolves_advisor_in_category_and_school(tmp_path):
    from pathlib import Path
    repo = build_repo(tmp_path)
    _advisor_with_status(repo, "已联系")
    old = Path(repo, "03-Advisors/测试导师.md")
    path = Path(repo, "03-Advisors/985高校/测试大学/测试导师.md")
    path.parent.mkdir(parents=True)
    old.rename(path)
    text = BASE_ACTUAL.replace("[[测试导师]]", "[[03-Advisors/985高校/测试大学/测试导师]]")
    assert not _errors(_check(text, repo))
