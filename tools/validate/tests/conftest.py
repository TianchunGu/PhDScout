"""Shared pytest fixtures: build a small PhDScout-like repo in tmp_path."""

from __future__ import annotations

import os
import subprocess

import pytest

VALID_ADVISOR = """---
type: advisor
name: "测试导师"
school: "测试大学"
college: "计算机学院"
city: "成都"
title: "教授"
doctoral_supervisor: "yes"
research_areas:
  - "高性能计算"
research_topics:
  - gpu
homepage: ""
email: ""
status: 待初筛
priority: P2
investigation_status:
last_checked: 2026-08-23
next_action: ""
next_action_date:
score_research_fit:
score_admission_feasibility:
score_research_strength:
score_platform_resources:
score_mentoring:
score_graduation_safety:
score_funding:
score_location:
score_career:
score_total:
score_confidence:
score_profile_version:
score_as_of:
hard_blocker_status:
veto_risk_status:
risk_evidence: []
current_conclusion: ""
tags:
  - phdscout/advisor
---

# 测试导师
"""

VALID_SCORED_ADVISOR = """---
type: advisor
name: "已评分导师"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
research_areas:
  - "高性能计算"
status: 待初筛
priority: P2
last_checked: 2026-08-23
next_action: ""
next_action_date:
score_research_fit: 4
score_admission_feasibility: 2
score_research_strength: 4
score_platform_resources: 4
score_mentoring:
score_graduation_safety:
score_funding: 4
score_location: 2
score_career: 4
score_total: 54
score_confidence: medium
score_profile_version: 2
score_as_of: 2026-08-22
hard_blocker_status: UNRESOLVED
veto_risk_status:
risk_evidence: []
current_conclusion: ""
tags:
  - phdscout/advisor
---

# 已评分导师
"""

VALID_SCHOOL = """---
type: school
name: "测试大学"
province: "四川省"
city: "成都"
institution_type:
school_level: ""
school_url: ""
college: ""
college_url: ""
phd_program: ""
application_mode: ""
english_requirement: ""
application_window: ""
status: 待调查
last_checked:
tags:
  - phdscout/school
---

# 测试大学
"""

VALID_EVIDENCE = """---
type: evidence
subject: "[[测试导师]]"
subject_type: advisor
source_type: "学院官网"
publisher: "测试大学计算机学院"
url: "https://example.com/teacher"
published_at: 2026-08-01
retrieved_at: 2026-08-23
reliability: A-
currentness:
admission_cycle:
applies_to_programs: []
applies_to_units: []
conflicts_with: []
related_subjects: []
web_audit_status:
claim_tags: []
archived_file: ""
tags:
  - phdscout/evidence
---

# 测试证据

## 关键事实
- x
"""

VALID_REGIONAL = """---
type: regional-scan
name: "测试省高校初筛"
province: "测试省"
city:
scan_date: 2026-08-23
scope: "测试"
discovery_mode:
discovery_status:
tags:
  - phdscout/regional-scan
---

# 测试省导师发现扫描

## 1. Scope
- 范围说明
"""

VALID_STATUS_DECISION = """---
type: decision
advisor: "[[测试导师]]"
decision_date: 2026-08-23
from_status: 待初筛
to_status: 初筛通过
score_total:
reason: "测试"
evidence: []
tags:
  - phdscout/decision
---

# 2026-08-23 测试导师 决策记录

## 1. 决策变化

### Advisor Status
- From：待初筛
- To：初筛通过

## 2. 决策原因
- 测试
"""

VALID_NONSTATUS_DECISION = """---
type: decision
advisor: "[[测试导师]]"
decision_date: 2026-08-23
from_status: ""
to_status: ""
score_total:
reason: "P1 -> P3 退出主申"
evidence: []
tags:
  - phdscout/decision
---

# 2026-08-23 测试导师 决策记录

## 1. 决策变化

### 其他策略变化
- 变化字段：priority
- 旧值：P1
- 新值：P3
- 对申请策略的影响：退出主申

## 2. 决策原因
- 测试
"""

VALID_RESEARCH_AREA = """---
type: research-area
name: "高性能计算"
aliases: []
keywords: []
fit_to_profile: unknown
last_checked:
tags:
  - phdscout/research-area
---

# 高性能计算

## 定义
- x
"""

VALID_PROFILE = """---
profile_version: 2
as_of: 2026-08-21
tags:
  - phdscout/profile
---

# 博士申请画像 V2
"""

def write_file(root: str, rel: str, content: str) -> str:
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def build_repo(tmp_path) -> str:
    """Minimal PhDScout-like repo with valid entities.

    NOTE: no `type: contact` file is seeded here. Contact V1 (Phase 7) couples
    record_state / direction with the Advisor's CURRENT status, and the seed
    advisor 测试导师 is 待初筛 (lifecycle-incompatible with any contact). Contact
    tests write their own records against a compatible-status advisor.
    """
    root = str(tmp_path / "repo")
    write_file(root, "03-Advisors/测试导师.md", VALID_ADVISOR)
    write_file(root, "03-Advisors/已评分导师.md", VALID_SCORED_ADVISOR)
    write_file(root, "02-Schools/测试大学.md", VALID_SCHOOL)
    write_file(root, "05-Evidence/2026-08-23_测试大学_测试导师_学院官网.md", VALID_EVIDENCE)
    write_file(root, "04-Research-Areas/高性能计算.md", VALID_RESEARCH_AREA)
    write_file(root, "01-Profile/博士申请画像.md", VALID_PROFILE)
    return root


def git_init(root: str) -> None:
    subprocess.run(["git", "init", "-q", root], check=True)
    subprocess.run(["git", "-C", root, "config", "user.email", "t@t"], check=True)
    subprocess.run(["git", "-C", root, "config", "user.name", "t"], check=True)
    subprocess.run(["git", "-C", root, "add", "-A"], check=True)
    subprocess.run(["git", "-C", root, "commit", "-q", "-m", "init"], check=True)


def git_stage(root: str, *rels: str) -> None:
    for rel in rels:
        subprocess.run(["git", "-C", root, "add", rel], check=True)


@pytest.fixture
def repo_root(tmp_path):
    root = build_repo(tmp_path)
    return root


@pytest.fixture
def git_repo_root(tmp_path):
    root = build_repo(tmp_path)
    git_init(root)
    return root
