"""Exercise dashboard read-model grouping with controlled dates and Advisor data."""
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


def render_section(path: str, heading: str, advisors: list[dict]) -> dict:
    text = (ROOT / path).read_text(encoding="utf-8")
    section = text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    code = re.search(r"```dataviewjs\n(.*?)\n```", section, re.S).group(1)
    helper = (ROOT / "00-Home/Views/分页表.js").read_text(encoding="utf-8")
    contact_events = (ROOT / "00-Home/Views/联系事件.js").read_text(encoding="utf-8")
    harness = r"""
const input = JSON.parse(process.argv[1]);
class FixedDate extends Date {
  constructor(...args) { super(...(args.length ? args : ['2026-11-15T12:00:00'])); }
}
const output = { paragraphs: [], tables: [], headings: [], pagers: [], sources: [] };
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
Object.defineProperty(input.advisors, 'where', { value: fn => input.advisors.filter(fn) });
const dv = {
  container,
  pages: source => { output.sources.push(source); return input.advisors; },
  page: link => input.advisors.find(p => p.type === 'advisor' &&
    [p.file.path, p.file.name].includes(link?.path ?? link)),
  fileLink: (path, _embed, display) => ({path, display}),
  sectionLink: (path, section, _embed, display) => ({path, section, display}),
  date: value => value ? { toISODate: () => value } : null,
  paragraph: text => output.paragraphs.push(String(text)),
  header: (_level, text) => output.headings.push(text),
  table: (headers, rows) => {
    const table = new Element('table'); table.headers = headers; table.rows = rows;
    output.tables.push({headers, rows}); container.appendChild(table);
  },
  view: async (name, config) => {
    const views = { '00-Home/Views/分页表': input.helper, '00-Home/Views/联系事件': input.contactEvents };
    if (!views[name]) throw new Error('unexpected view: ' + name);
    new Function('dv', 'input', 'document', views[name])(dv, config, document);
  },
};
const AsyncFunction = Object.getPrototypeOf(async function() {}).constructor;
(async () => {
  await new AsyncFunction('dv', 'Date', input.code)(dv, FixedDate);
  await new Promise(resolve => setImmediate(resolve));
  const wrappers = container.children.filter(x => x.tag === 'div' && x.children.length === 5);
  for (const wrapper of wrappers) {
    const [top, feedback, host, bottom, bottomFeedback] = wrapper.children;
    const [prev, info, next, pageInput, go] = top.children;
    const [bottomPrev, bottomInfo, bottomNext, bottomInput, bottomGo] = bottom.children;
    const read = () => ({info: info.textContent, bottomInfo: bottomInfo.textContent,
      page: pageInput.value, bottomPage: bottomInput.value, rows: host.children[0].rows,
      prevDisabled: prev.disabled, nextDisabled: next.disabled,
      bottomPrevDisabled: bottomPrev.disabled, bottomNextDisabled: bottomNext.disabled});
    const pages = [read()];
    while (!bottomNext.disabled) { bottomNext.handlers.click(); pages.push(read()); }
    if (!prev.disabled) prev.handlers.click();
    const back = read();
    bottomInput.value = '0'; bottomGo.handlers.click();
    const invalidMessage = bottomFeedback.textContent;
    const topInvalidMessage = feedback.textContent;
    pageInput.value = '1'; go.handlers.click();
    const jumped = read();
    bottomInput.value = String(pages.length); bottomGo.handlers.click();
    output.pagers.push({pages, back, invalidMessage, topInvalidMessage, jumped, bottomJumped: read()});
  }
  process.stdout.write(JSON.stringify(output));
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    result = subprocess.run(
        [NODE, "-e", harness, json.dumps({
            "code": code, "advisors": advisors, "helper": helper, "contactEvents": contact_events,
        }, ensure_ascii=False)],
        check=True, capture_output=True, text=True,
    )
    return json.loads(result.stdout)


@pytest.fixture
def advisors():
    def item(name, priority, status, action, checked, investigation="PARTIAL", hard=None, veto=None):
        return {
            "type": "advisor", "file": {"name": name, "link": name},
            "school": "测试大学", "priority": priority, "status": status,
            "next_action": "人工复核", "next_action_date": action, "last_checked": checked,
            "investigation_status": investigation, "hard_blocker_status": hard, "veto_risk_status": veto,
        }
    return [
        item("A", "P1", "准备联系", "2026-11-14", "2026-11-10", "COMPLETE", "UNRESOLVED"),
        item("B", "P1", "初筛通过", "2026-11-15", "2026-11-10", "COMPLETE", "PRESENT"),
        item("C", "P2", "准备联系", "2026-11-13", "2026-11-10"),
        item("D", "P2", "待初筛", "2026-11-01", "2026-11-10", veto="UNRESOLVED"),
        item("E", "P2", "待初筛", "2026-12-01", "2026-10-01"),
        item("F", "P2", "待初筛", None, None, investigation=None),
    ]


def test_advisor_dashboard_focus_and_date_groups(advisors):
    path = "00-Home/导师筛选总览.md"
    overview = render_section(path, "当前概览与申请动作", advisors)
    assert "导师总数：**6**" in overview["paragraphs"][0]
    assert {r[0] for r in overview["tables"][0]["rows"]} == {"A", "C"}
    risk = render_section(path, "风险 / 未决", advisors)
    assert "全体风险 / 未决：**3**" in risk["paragraphs"][0]
    assert {r[0] for r in risk["tables"][0]["rows"]} == {"A", "B"}
    due = render_section(path, "待办 / 到期事项", advisors)
    assert "行动已到期：**4**" in due["paragraphs"][0]
    assert "仅超 30 天未核验：**1**" in due["paragraphs"][0]
    assert {r[0] for r in due["tables"][0]["rows"]} == {"A", "B", "C"}


def test_application_dashboard_keeps_p2_due_and_unknown_in_pool(advisors):
    path = "00-Home/申请决策总览.md"
    action = render_section(path, "申请动作队列（P0/P1 且已有行动状态）", advisors)
    assert [r[0] for r in action["tables"][0]["rows"]] == ["A"]
    due = render_section(path, "到期复核", advisors)
    assert "全部到期：**4**" in due["paragraphs"][0]
    assert "其他：**1**" in due["paragraphs"][0]
    assert {r[0] for r in due["tables"][0]["rows"]} == {"A", "B", "C"}
    pool = render_section(path, "P2 Selective Expansion Pool", advisors)
    assert "P2 未完成调查：**4**" in pool["paragraphs"][0]


def test_long_action_and_risk_tables_expose_all_pages():
    records = []
    for i in range(45):
        records.append({
            "type": "advisor", "file": {"name": f"A{i:02}", "link": f"A{i:02}"},
            "school": "测试大学", "priority": "P1", "status": "准备联系",
            "hard_blocker_status": "UNRESOLVED", "next_action": "复核",
            "next_action_date": "2026-11-14", "last_checked": "2026-11-01",
        })
    for path, heading in [
        ("00-Home/导师筛选总览.md", "当前概览与申请动作"),
        ("00-Home/导师筛选总览.md", "风险 / 未决"),
        ("00-Home/导师筛选总览.md", "待办 / 到期事项"),
        ("00-Home/申请决策总览.md", "申请动作队列（P0/P1 且已有行动状态）"),
        ("00-Home/申请决策总览.md", "到期复核"),
    ]:
        pager = render_section(path, heading, records)["pagers"][0]
        pages = pager["pages"]
        rows = [row for page in pages for row in page["rows"]]
        assert [len(p["rows"]) for p in pages] == [20, 20, 5]
        assert len({row[0] for row in rows}) == 45
        assert pages[0]["prevDisabled"] and pages[-1]["nextDisabled"]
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


def test_priority_candidate_pages_keep_all_and_order_by_score():
    records = [{"type": "advisor", "file": {"name": f"candidate{i:02}", "link": f"candidate{i:02}"},
                "status": "重点候选", "score_total": i if i < 24 else None} for i in range(25)]
    pages = render_section("00-Home/导师筛选总览.md", "重点候选", records)["pagers"][0]["pages"]
    rows = [row for page in pages for row in page["rows"]]
    assert [len(p["rows"]) for p in pages] == [20, 5]
    assert [row[0] for row in rows] == [f"candidate{i:02}" for i in reversed(range(24))] + ["candidate24"]


def test_trigger_buckets_have_independent_complete_pagers():
    records = []
    for prefix, date in [("overdue", "2026-11-14"), ("near", "2026-11-20"),
                         ("later", "2027-02-01"), ("undated", None)]:
        for i in range(23):
            name = f"{prefix}{i:02}"
            records.append({"type": "advisor", "file": {"name": name, "link": name},
                            "priority": "P1", "status": "初筛通过", "next_action_date": date})
    out = render_section("00-Home/申请决策总览.md", "2027 Trigger Watch", records)
    assert len(out["headings"]) == len(out["pagers"]) == 4
    for prefix, pager in zip(("overdue", "near", "later", "undated"), out["pagers"]):
        rows = [row for page in pager["pages"] for row in page["rows"]]
        assert [len(p["rows"]) for p in pager["pages"]] == [20, 3]
        assert {r[0] for r in rows} == {f"{prefix}{i:02}" for i in range(23)}


@pytest.mark.parametrize("heading,kind,date_field", [
    ("历史决策", "decision", "decision_date"),
    ("Comparison Snapshots", "comparison", "as_of"),
])
def test_history_tables_can_reach_older_records(heading, kind, date_field):
    records = [{"type": kind, "file": {"name": f"entry{i:02}", "link": f"entry{i:02}"},
                date_field: f"2026-01-{i + 1:02}"} for i in range(25)]
    out = render_section("00-Home/导师筛选总览.md", heading, records)
    pages = out["pagers"][0]["pages"]
    assert [len(p["rows"]) for p in pages] == [20, 5]
    assert [row[0] for page in pages for row in page["rows"]] == [f"entry{i:02}" for i in reversed(range(25))]


def test_comparison_dashboard_includes_contact_preparations():
    records = [
        {"type": "comparison", "file": {"name": "比较", "link": "比较"}, "as_of": "2026-11-15"},
        {"type": "comparison", "file": {"name": "交流准备", "link": "交流准备"}, "as_of": "2026-11-16"},
        {"type": "contact", "file": {"name": "联系", "link": "联系"}},
    ]
    out = render_section("00-Home/导师筛选总览.md", "Comparison Snapshots", records)
    assert out["sources"] == ['"06-Comparisons" or "09-Contacts"']
    assert [row[0] for row in out["pagers"][0]["pages"][0]["rows"]] == ["交流准备", "比较"]


def test_sent_email_pager_keeps_each_date_together():
    def contact(name, date, *, state="ACTUAL", channel="email", direction="outgoing"):
        return {"type": "contact", "record_state": state, "channel": channel,
                "direction": direction, "contact_date": date, "advisor": name,
                "outcome": "已发送", "file": {"link": name}}

    contacts = [contact(f"最近{i:02}", "2026-11-16") for i in range(25)]
    contacts += [contact("较早", "2026-11-14"), contact("缺少日期", None),
                 contact("草稿", None, state="DRAFT"),
                 contact("来信", "2026-11-17", direction="incoming"),
                 contact("电话", "2026-11-17", channel="phone")]
    result = render_section("09-Contacts/00-联系记录索引.md", "每日邮件发送", contacts)
    pager = result["pagers"][0]
    pages = pager["pages"]
    assert [len(page["rows"]) for page in pages] == [25, 1, 1]
    assert [page["rows"][0][0] for page in pages] == ["2026-11-16", "2026-11-14", "日期未记录"]
    assert "2026-11-16" in pages[0]["info"] and "本页 25 条" in pages[0]["info"]
    assert pages[0]["prevDisabled"] and pages[-1]["nextDisabled"]
    assert pager["jumped"]["info"] == pages[0]["info"]
    assert pager["bottomJumped"]["info"] == pages[-1]["info"]
    assert "请输入" in pager["invalidMessage"]
    assert all(page["info"] == page["bottomInfo"] for page in pages)


def test_sent_email_pager_empty_state():
    result = render_section("09-Contacts/00-联系记录索引.md", "每日邮件发送", [])
    assert result["paragraphs"] == ["尚无已记录的邮件发送事件。"]
    assert result["pagers"] == []


def test_received_email_pager_keeps_dates_and_reply_links():
    def contact(name, date, *, direction="incoming", state="ACTUAL", channel="email"):
        return {"type": "contact", "record_state": state, "channel": channel,
                "direction": direction, "contact_date": date, "advisor": name,
                "outcome": "导师回复", "reply_to": f"发送给{name}", "file": {"link": name}}

    contacts = [contact(f"最近{i:02}", "2026-11-16") for i in range(25)]
    contacts += [contact("较早", "2026-11-14"), contact("缺少日期", None),
                 contact("发信", "2026-11-17", direction="outgoing"),
                 contact("草稿", "2026-11-17", state="DRAFT"),
                 contact("电话", "2026-11-17", channel="phone")]
    result = render_section("09-Contacts/00-联系记录索引.md", "每日邮件回复", contacts)
    pager = result["pagers"][0]
    pages = pager["pages"]
    assert [len(page["rows"]) for page in pages] == [25, 1, 1]
    assert [page["rows"][0][0] for page in pages] == ["2026-11-16", "2026-11-14", "日期未记录"]
    assert pages[0]["rows"][0][3] == "发送给最近00"
    assert "2026-11-16" in pages[0]["info"] and "本页 25 条" in pages[0]["info"]
    assert pages[0]["prevDisabled"] and pages[-1]["nextDisabled"]
    assert pager["jumped"]["info"] == pages[0]["info"]
    assert pager["bottomJumped"]["info"] == pages[-1]["info"]
    assert "请输入" in pager["invalidMessage"]
    assert all(page["info"] == page["bottomInfo"] for page in pages)


def test_received_email_pager_empty_state():
    result = render_section("09-Contacts/00-联系记录索引.md", "每日邮件回复", [])
    assert result["paragraphs"] == ["尚无已记录的邮件回复事件。"]
    assert result["pagers"] == []


def test_meeting_team_mail_appears_in_history_without_becoming_stage_evidence():
    section = "会后跟进记录"

    def item(time, direction, text, *, heading=section):
        return {
            "team_mail_at": time, "team_mail_direction": direction,
            "section": {"subpath": heading},
            "text": f"**({time})｜{direction}** {text} [Gmail 邮件](https://mail.google.com/mail/u/0/#all/test)",
        }

    records = [{
        "type": "contact", "record_state": "ACTUAL", "advisor": "导师",
        "channel": "online-meeting", "direction": "bidirectional", "contact_date": "2026-11-20",
        "progress_result": "MEETING_HELD", "outcome": "已完成交流",
        "file": {"path": "会议记录", "lists": [
            item("2026-11-21 11:43", "发信", "向沙老师请教。"),
            item("2026-11-21 11:58", "来信", "沙老师发来资料。"),
            item("2026-11-21 12:16", "发信", "向沙老师致谢。"),
            item("2026-11-21 12:17", "来信", "沙老师再次来信。"),
            item("2026-11-22 10:00", "来信", "其他章节。", heading="跟进顺序"),
            item("日期未明", "来信", "无有效日期。"),
        ]},
    }]
    path = "09-Contacts/00-联系记录索引.md"
    current = render_section(path, "当前联系阶段", records)["tables"][0]["rows"][0]
    assert current[1:3] == [{"path": "会议记录", "display": "已完成交流"}, "2026-11-21"]
    sent = render_section(path, "每日邮件发送", records)["pagers"][0]["pages"][0]["rows"]
    replies = render_section(path, "每日邮件回复", records)["pagers"][0]["pages"][0]["rows"]
    assert [row[:3] for row in sent] == [
        ["2026-11-21", "导师", "向沙老师请教。"], ["2026-11-21", "导师", "向沙老师致谢。"],
    ]
    assert [row[:3] for row in replies] == [
        ["2026-11-21", "导师", "沙老师发来资料。"], ["2026-11-21", "导师", "沙老师再次来信。"],
    ]
    exchanges = render_section(path, "按导师查看交流记录", records)["pagers"][0]["pages"][0]["rows"]
    assert [link.get("section") for link in exchanges[0][1]] == [None] + [section] * 4


def test_contact_stages_group_legacy_records_by_distinct_advisors():
    records = []
    for i in range(45):
        name = f"导师{i:02}"
        records.append({"type": "advisor", "file": {"path": name, "link": name},
                        "next_action": "继续沟通"})
        records.append({"type": "contact", "record_state": "ACTUAL", "channel": "email",
                        "direction": "outgoing", "advisor": name, "contact_date": "2026-11-16",
                        "file": {"path": f"{name}发信"}, "outcome": "已发信"})
        records.append({"type": "contact", "record_state": "ACTUAL", "channel": "email",
                        "direction": "incoming", "advisor": name, "contact_date": "2026-11-16",
                        "file": {"path": f"{name}回复"}, "outcome": "已回信"})
    result = render_section("09-Contacts/00-联系记录索引.md", "当前联系阶段", records)
    assert result["headings"] == ["已回复及后续（45 位）", "沟通与跟进（45 位）"]
    rows = result["tables"][0]["rows"]
    assert [row[0] for row in rows] == [f"导师{i:02}" for i in range(45)]
    assert rows[0][1:] == [{"path": "导师00回复", "display": "已回信"}, "2026-11-16", "继续沟通"]


def test_contact_stages_merge_display_groups_and_keep_same_names_distinct():
    def advisor(school):
        return {"type": "advisor", "name": "同名", "next_action": "继续沟通",
                "file": {"path": f"{school}/同名", "name": f"{school}-同名", "link": school}}

    def contact(ref, outcome, *, day="16", direction="incoming", progress=None, state="ACTUAL"):
        return {"type": "contact", "record_state": state, "advisor": {"path": ref},
                "contact_date": f"2026-11-{day}", "direction": direction,
                "progress_result": progress, "outcome": outcome, "file": {"path": outcome}}

    records = [advisor(school) for school in ("甲校", "乙校", "丙校", "丁校", "戊校", "己校", "庚校", "辛校")]
    records.extend([
        contact("甲校/同名", "更早未能接收", day="15", progress="DECLINED"),
        contact("甲校/同名", "提出交流邀约", progress="AWAITING_MEETING_TIME"),
        contact("甲校/同名", "约定普通交流", progress="MEETING_SCHEDULED"),
        contact("甲校-同名", "致谢", day="18", direction="outgoing"),
        contact("乙校/同名", "正式邀请面试", progress="INTERVIEW_PENDING"),
        contact("丙校/同名", "等团队联系", progress="AWAITING_TEAM_CONTACT"),
        contact("丙校/同名", "明确婉拒", progress="DECLINED"),
        contact("丁校/同名", "仅发信", direction="outgoing"),
        contact("戊校/同名", "仅有草稿", direction="outgoing", state="DRAFT"),
        contact("己校/同名", "等交流时间", progress="AWAITING_MEETING_TIME"),
        contact("己校/同名", "等团队联系", progress="AWAITING_TEAM_CONTACT"),
        contact("庚校/同名", "建议另找导师", progress="SUGGESTED_OTHER_ADVISORS"),
        contact("庚校/同名", "名额已用完", progress="NO_CURRENT_QUOTA"),
        contact("庚校/同名", "明确婉拒", progress="DECLINED"),
        contact("辛校/同名", "此前已交流", day="15", progress="MEETING_HELD"),
        contact("辛校/同名", "导师本轮没有个人名额", progress="NO_CURRENT_QUOTA"),
        contact("辛校/同名", "申请人告知停止推进", direction="outgoing", progress="APPLICANT_WITHDREW"),
    ])
    result = render_section("09-Contacts/00-联系记录索引.md", "当前联系阶段", records)
    assert result["headings"] == [
        "已回复及后续（5 位）", "沟通与跟进（4 位）", "婉拒（1 位）",
        "申请已结束（1 位）", "申请人主动停止推进（1 位）",
        "已发送（1 位）", "未记录回复（1 位）",
    ]
    follow_up, declined, withdrawn = result["tables"][:3]
    rows = {row[0]: row for row in follow_up["rows"]}
    assert set(rows) == {"己校", "甲校", "乙校", "丙校"}
    assert follow_up["rows"][0][0] == "甲校"
    assert {link["path"] for link in rows["己校"][1]} == {"等交流时间", "等团队联系"}
    assert {link["path"] for link in rows["甲校"][1]} == {"提出交流邀约", "约定普通交流"}
    assert rows["甲校"][2] == "2026-11-18"
    assert rows["乙校"][1]["path"] == "正式邀请面试"
    review, *conflicting_links = rows["丙校"][1]
    assert review == "阶段待核对"
    assert {link["path"] for link in conflicting_links} == {"等团队联系", "明确婉拒"}
    assert [row[0] for row in declined["rows"]] == ["庚校"]
    assert {link["path"] for link in declined["rows"][0][1]} == {"建议另找导师", "名额已用完", "明确婉拒"}
    assert [row[0] for row in withdrawn["rows"]] == ["辛校"]
    review, *same_day_links = withdrawn["rows"][0][1]
    assert review == "阶段待核对"
    assert {link["path"] for link in same_day_links} == {"导师本轮没有个人名额", "申请人告知停止推进"}
    assert result["pagers"][0]["pages"][0]["rows"][0][1]["path"] == "仅发信"


def test_all_channel_views_include_bidirectional_other_without_guessing_platform():
    records = [
        {"type": "advisor", "file": {"path": "导师", "link": "导师"}, "next_action": "等待视频时间"},
        {"type": "contact", "record_state": "ACTUAL", "channel": "email", "direction": "incoming",
         "advisor": "导师", "contact_date": "2026-11-15", "outcome": "邮件回复", "file": {"path": "邮件", "link": "邮件"}},
        {"type": "contact", "record_state": "ACTUAL", "channel": "other", "direction": "bidirectional",
         "advisor": "导师", "contact_date": "2026-11-16", "outcome": "QQ 交流", "file": {"path": "QQ 记录", "link": "QQ 记录"}},
        {"type": "contact", "record_state": "DRAFT", "channel": "other", "direction": "outgoing",
         "advisor": "导师", "contact_date": None, "file": {"link": "草稿"}},
    ]
    exchanges = render_section("09-Contacts/00-联系记录索引.md", "按导师查看交流记录", records)
    assert exchanges["pagers"][0]["pages"][0]["rows"] == [["导师", [
        {"path": "邮件", "display": "2026-11-15 · 邮件 · 对方发来 · 邮件回复"},
        {"path": "QQ 记录", "display": "2026-11-16 · 其他 · 双向交流 · QQ 交流"},
    ]]]
    progress = render_section("09-Contacts/00-联系记录索引.md", "当前联系阶段", records)
    assert progress["headings"] == ["已回复及后续（1 位）", "沟通与跟进（1 位）"]
    assert progress["tables"][0]["rows"] == [[
        "导师", {"path": "QQ 记录", "display": "QQ 交流"}, "2026-11-16", "等待视频时间"
    ]]


def test_contact_stages_paginate_unanswered_advisors_ten_at_a_time():
    records = [
        {"type": "contact", "record_state": "ACTUAL", "direction": "outgoing",
         "contact_date": "2026-11-19" if i == 22 else "2026-11-18", "advisor": f"导师{i:02}",
         "file": {"path": f"首封{i:02}"}, "outcome": "已发信"}
        for i in reversed(range(23))
    ]
    result = render_section("09-Contacts/00-联系记录索引.md", "当前联系阶段", records)
    assert result["headings"] == ["已发送（23 位）", "未记录回复（23 位）"]
    pages = result["pagers"][0]["pages"]
    assert [len(page["rows"]) for page in pages] == [10, 10, 3]
    assert [row[0] for page in pages for row in page["rows"]] == [
        "导师22", *(f"导师{i:02}" for i in range(22))
    ]
    assert pages[0]["prevDisabled"] and pages[-1]["nextDisabled"]


def test_advisor_exchange_pager_keeps_complete_threads_and_omits_unanswered_advisors():
    def event(advisor, date, direction, outcome, *, state="ACTUAL"):
        return {"type": "contact", "record_state": state, "advisor": advisor,
                "contact_date": date, "channel": "email", "direction": direction,
                "outcome": outcome, "file": {"path": f"{advisor}/{outcome}"}}

    records = [
        event("未回导师", "2026-11-19", "outgoing", "仅已发送"),
        event("导师22", None, "outgoing", "草稿", state="DRAFT"),
    ]
    for i in reversed(range(23)):
        name = f"导师{i:02}"
        latest = "2026-11-19" if i == 22 else "2026-11-18"
        records.extend([
            event(name, latest, "outgoing", "致谢"),
            event(name, "2026-11-16", "outgoing", "首封"),
            event(name, "2026-11-17", "incoming", "回复"),
        ])
    result = render_section("09-Contacts/00-联系记录索引.md", "按导师查看交流记录", records)
    pages = result["pagers"][0]["pages"]
    assert [len(page["rows"]) for page in pages] == [10, 10, 3]
    rows = [row for page in pages for row in page["rows"]]
    assert [row[0] for row in rows] == ["导师22", *(f"导师{i:02}" for i in range(22))]
    for name, events in rows:
        assert [link["path"] for link in events] == [
            f"{name}/首封", f"{name}/回复", f"{name}/致谢"
        ]


def test_draft_contact_pager_filters_sorts_and_preserves_all():
    records = [{"type": "contact", "record_state": "DRAFT", "advisor": f"导师{i:02}",
                "channel": "email", "file": {"link": f"草稿{i:02}"}}
               for i in reversed(range(45))]
    records.append({"type": "contact", "record_state": "ACTUAL", "advisor": "不显示",
                    "channel": "email", "file": {"link": "实际联系"}})
    result = render_section("09-Contacts/00-联系记录索引.md", "草稿与排期线索（NOT SENT）", records)
    pages = result["pagers"][0]["pages"]
    assert [len(page["rows"]) for page in pages] == [20, 20, 5]
    rows = [row for page in pages for row in page["rows"]]
    assert rows == [[f"导师{i:02}", "email", f"草稿{i:02}"] for i in range(45)]
    assert pages[0]["prevDisabled"] and pages[-1]["nextDisabled"]


@pytest.mark.parametrize("heading,empty_text", [
    ("按导师查看交流记录", "尚无已记录的来信或双向沟通。"),
    ("当前联系阶段", "尚无已记录的真实联系事件。"),
    ("草稿与排期线索（NOT SENT）", "尚无已记录的联系草稿。"),
])
def test_contact_sections_empty(heading, empty_text):
    result = render_section("09-Contacts/00-联系记录索引.md", heading, [])
    assert result["paragraphs"] == [empty_text]
    assert result["pagers"] == []
