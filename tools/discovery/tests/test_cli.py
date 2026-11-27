from __future__ import annotations

import json
from pathlib import Path

from phdscout_discovery.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_analyze_json_and_text_deterministic(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    snapshot = str(FIXTURES / "snapshot.json")
    before = list(repo.rglob("*"))
    assert main(["analyze", "--snapshot", snapshot, "--repo", str(repo),
                 "--format", "json"]) == 0
    json_one = capsys.readouterr().out
    assert main(["analyze", "--snapshot", snapshot, "--repo", str(repo),
                 "--format", "json"]) == 0
    assert json_one == capsys.readouterr().out
    parsed = json.loads(json_one)
    assert parsed["non_canonical_lead"] is True

    assert main(["analyze", "--snapshot", snapshot, "--repo", str(repo),
                 "--format", "text"]) == 0
    text_one = capsys.readouterr().out
    assert main(["analyze", "--snapshot", snapshot, "--repo", str(repo),
                 "--format", "text"]) == 0
    assert text_one == capsys.readouterr().out
    assert "NOT FIT RANKING" in text_one
    assert "TRUNCATED_QUERY" in text_one
    assert list(repo.rglob("*")) == before


def test_analyze_explicit_output(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    output = tmp_path / "runtime" / "leads.json"
    output.parent.mkdir()
    rc = main(["analyze", "--snapshot", str(FIXTURES / "snapshot.json"),
               "--repo", str(repo), "--format", "json", "--output", str(output)])
    assert rc == 0
    assert json.loads(output.read_text())["format"] == "phdscout-openalex-leads-v1"


def test_analyze_refuses_output_inside_repo(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    for output in (repo / "leads.json", repo / "tmp" / "leads.json"):
        rc = main(["analyze", "--snapshot", str(FIXTURES / "snapshot.json"),
                   "--repo", str(repo), "--format", "json", "--output", str(output)])
        assert rc == 2
        assert "analyze output inside PhDScout repo is refused" in capsys.readouterr().err
        assert not output.exists()


def test_fetch_refuses_snapshot_inside_repo(tmp_path, capsys):
    rc = main(["fetch", "--query", str(FIXTURES / "query.json"),
               "--snapshot-out", str(tmp_path / "snapshot.json"),
               "--repo", str(tmp_path)])
    assert rc == 2
    assert "inside PhDScout repo is refused" in capsys.readouterr().err
