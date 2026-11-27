"""Static regression tests for the post-Deep-Dive operating contract.

These checks intentionally read repository documents only. They do not parse
Dataview runtime data, inspect live Advisor counts, or access the network.
"""

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]


def _read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_dashboard_exposes_selective_p2_pool_and_operational_queues():
    dashboard = _read("00-Home/深度调查导师总览.md")

    assert "P2 Selective Expansion Pool" in dashboard
    assert "非 active backlog" in dashboard
    assert "申请动作队列" in dashboard
    assert "P1 Trigger / Follow-up Watch" in dashboard
    assert "P0/P1 Deep Dive Backlog" in dashboard
    assert 's(advisor.priority) === "P2"' in dashboard
    assert 's(advisor.investigation_status) !== "COMPLETE"' in dashboard


def test_governance_stops_automatic_serial_p2_deep_dives():
    agents = _read("AGENTS.md")
    workflow = _read("99-System/Agent工作流.md")
    governance = agents + "\n" + workflow

    assert "Post-Deep-Dive Operating Gate" in governance
    assert "P0_P1_INCOMPLETE" in governance
    assert "APPLICATION_PREP_AND_2027_TRIGGER_WATCH" in governance
    assert "NEXT_DEEP_DIVE = NONE" in governance
    assert "SELECTIVE_P2_EXPANSION" in governance
    assert "禁止 P2 backlog drain" in governance
    assert "return to Post-Deep-Dive Operating Gate" in governance
