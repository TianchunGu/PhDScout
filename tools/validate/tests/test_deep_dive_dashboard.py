"""Exercise Deep Dive dashboard grouping and its lazy full-detail view."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is required for DataviewJS checks")


def render(advisors, logs, evidence):
    text = (ROOT / "00-Home/深度调查导师总览.md").read_text(encoding="utf-8")
    code = re.search(r"```dataviewjs\n(.*?)\n```", text, re.S).group(1)
    harness = r"""
const input = JSON.parse(process.argv[1]);
const output = {paragraphs: [], headings: [], initial: [], expanded: [], repeated: [], pagers: []};
let details;
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.handlers = {}; this.textContent = ''; }
  get lastElementChild() { return this.children.at(-1); }
  appendChild(child) {
    if (child.parent) child.parent.children.splice(child.parent.children.indexOf(child), 1);
    child.parent = this; this.children.push(child); return child;
  }
  append(...children) { children.forEach(child => this.appendChild(child)); }
  replaceChildren(...children) { this.children.forEach(child => { child.parent = null; }); this.children = []; this.append(...children); }
  setAttribute(name, value) { this[name] = value; }
  addEventListener(event, callback) { this.handlers[event] = callback; }
}
const container = new Element('container');
const document = { createElement: tag => new Element(tag) };
const dv = {
  container,
  pages: query => query.includes('03-Advisors') ? input.advisors : query.includes('08-Logs') ? input.logs : input.evidence,
  io: {load: async () => ''},
  header: (_level, text) => output.headings.push(text),
  paragraph: text => output.paragraphs.push(String(text)),
  el: tag => { details = new Element(tag); container.appendChild(details); return details; },
  table: (headers, rows) => { const table = new Element('table'); table.headers = headers; table.rows = rows; container.appendChild(table); },
};
const AsyncFunction = Object.getPrototypeOf(async function() {}).constructor;
const tables = el => el.children.filter(x => x.tag === 'table').map(x => ({headers: x.headers, rows: x.rows}));
(async () => {
  await new AsyncFunction('dv', 'document', input.code)(dv, document);
  await new Promise(resolve => setImmediate(resolve));
  output.initial = tables(container);
  if (details) {
    details.open = true;
    await details.handlers.toggle();
    output.expanded = details.children.filter(x => x.tag === 'div').flatMap(x => tables(x.children[2]));
    await details.handlers.toggle();
    output.repeated = details.children.filter(x => x.tag === 'div').flatMap(x => tables(x.children[2]));
  }
  const wrappers = [...container.children, ...(details ? details.children : [])]
    .filter(x => x.tag === 'div' && x.children.length === 5 && x.children[0].children.length === 5);
  for (const wrapper of wrappers) {
    const [top, feedback, tableHost, bottom, bottomFeedback] = wrapper.children;
    const [prev, info, next, input, go] = top.children;
    const [bottomPrev, bottomInfo, bottomNext, bottomInput, bottomGo] = bottom.children;
    const read = () => ({info: info.textContent, bottomInfo: bottomInfo.textContent,
      page: input.value, bottomPage: bottomInput.value, rows: tables(tableHost)[0].rows,
      prevDisabled: prev.disabled, nextDisabled: next.disabled,
      bottomPrevDisabled: bottomPrev.disabled, bottomNextDisabled: bottomNext.disabled});
    const pages = [read()];
    while (!bottomNext.disabled) { await bottomNext.handlers.click(); pages.push(read()); }
    if (!prev.disabled) { await prev.handlers.click(); }
    const back = read();
    bottomInput.value = '0'; await bottomGo.handlers.click();
    const invalidMessage = bottomFeedback.textContent;
    const topInvalidMessage = feedback.textContent;
    input.value = '1'; await go.handlers.click();
    const jumped = read();
    bottomInput.value = String(pages.length); await bottomGo.handlers.click();
    const bottomJumped = read();
    output.pagers.push({pages, back, invalidMessage, topInvalidMessage, jumped, bottomJumped});
  }
  process.stdout.write(JSON.stringify(output));
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    proc = subprocess.run(
        [NODE, "-e", harness, json.dumps({"code": code, "advisors": advisors, "logs": logs, "evidence": evidence}, ensure_ascii=False)],
        check=True, capture_output=True, text=True,
    )
    return json.loads(proc.stdout)


def advisor(name, priority, investigation, status="待初筛"):
    path = f"03-Advisors/测试大学-{name}"
    return {
        "type": "advisor", "name": name, "school": "测试大学", "priority": priority,
        "investigation_status": investigation, "status": status,
        "file": {"name": f"测试大学-{name}", "path": path + ".md", "link": name},
        "next_action": "复核", "current_conclusion": "DIRECT_FIT: HIGH",
    }


def test_lazy_details_preserve_groups_and_typed_then_legacy():
    records = [
        advisor("A", "P1", "COMPLETE", "准备联系"),
        advisor("B", "P1", "COMPLETE"),
        advisor("C", "P2", None),
        advisor("D", "P2", "PARTIAL"),
        advisor("E", "P2", "COMPLETE"),
        advisor("F", "P1", "PARTIAL"),
    ]
    logs = [
        {"type": "deep-dive-log", "advisor": "[[03-Advisors/测试大学-A]]", "assessed_at": date,
         "file": {"name": f"{date}_A_Deep_Dive", "path": f"08-Logs/{date}_A.md", "link": link}}
        for date, link in [("2026-01-01", "typed-old"), ("2026-02-01", "typed-new")]
    ]
    evidence = [{"type": "evidence", "retrieved_at": "2026-03-01",
                 "file": {"name": "2026-03-01_测试大学-B_深度调查",
                          "path": "05-Evidence/2026-03-01_测试大学-B_深度调查.md", "link": "legacy"}}]
    out = render(records, logs, evidence)
    assert any("HIGH_PRIORITY_DEEP_DIVE" in p for p in out["paragraphs"])
    assert any("P2 incomplete（selective pool）：**2**" in p for p in out["paragraphs"])
    assert any("已完成调查：**3**" in p for p in out["paragraphs"])
    assert not any(len(t["headers"]) == 15 for t in out["initial"])
    assert len(out["expanded"]) == len(out["repeated"]) == 1
    table = out["expanded"][0]
    assert len(table["headers"]) == 15
    rows = {row[0]: row for row in table["rows"]}
    assert set(rows) == {"A", "B", "E"}
    assert rows["A"][10:14] == ["V1.2 Contract", "2026-02-01", "—", "typed-new"]
    assert rows["B"][1] == "COMPLETE（Legacy COMPLETE）"
    assert rows["B"][10:14] == ["Legacy Evidence", "2026-03-01", "—", "legacy"]
    assert rows["E"][10] == "—"


def test_no_completed_does_not_create_detail_table():
    out = render([advisor("A", "P2", None)], [], [])
    assert any("APPLICATION_PREP_AND_2027_TRIGGER_WATCH" in p for p in out["paragraphs"])
    assert any("暂无已完成 Deep Dive" in p for p in out["paragraphs"])
    assert out["expanded"] == []


def test_p3_summary_keeps_all_including_unknown_investigation():
    records = [
        advisor("A", "P3", "COMPLETE"),
        advisor("B", "P3", "PARTIAL"),
        advisor("C", "P3", None),
        advisor("D", "P2", "PARTIAL"),
    ]
    out = render(records, [], [])
    assert any("P3 total：**3**；其中 incomplete：**2**" in p for p in out["paragraphs"])
    assert any("P3 / Future Watch”视图" in p for p in out["paragraphs"])
    assert len(out["pagers"][1]["pages"][0]["rows"]) == 3


def test_pagination_reaches_every_record_and_handles_boundaries():
    records = ([advisor(f"p2-{i:03}", "P2", None) for i in range(45)]
               + [advisor(f"p3-{i:03}", "P3", "PARTIAL") for i in range(41)]
               + [advisor(f"done-{i:03}", "P1", "COMPLETE") for i in range(23)])
    out = render(records, [], [])
    assert len(out["pagers"]) == 3
    for pager, expected in zip(out["pagers"], (45, 41, 23)):
        pages = pager["pages"]
        rows = [row for page in pages for row in page["rows"]]
        assert len(rows) == expected
        assert len({row[0] for row in rows}) == expected
        assert len(pages[0]["rows"]) == 20
        assert pages[0]["prevDisabled"] is True
        assert pages[-1]["nextDisabled"] is True
        assert f"共 {expected} 条" in pages[-1]["info"]
        assert "上一页" not in pager["invalidMessage"]
        assert "请输入" in pager["invalidMessage"]
        assert pager["topInvalidMessage"] == pager["invalidMessage"]
        assert pager["bottomJumped"]["info"] == pages[-1]["info"]
        for page in pages:
            assert page["info"] == page["bottomInfo"]
            assert page["page"] == page["bottomPage"]
            assert page["prevDisabled"] == page["bottomPrevDisabled"]
            assert page["nextDisabled"] == page["bottomNextDisabled"]
        assert pager["jumped"]["info"] == pages[0]["info"]
        assert pager["back"]["info"] == pages[-2]["info"]
