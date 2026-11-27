#!/usr/bin/env python3
"""从本地通用母版生成单导师交流 PPTX。"""

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import tempfile
from xml.dom import minidom
from xml.parsers.expat import ExpatError
from zipfile import BadZipFile, ZipFile


P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
SECTIONS = {
    "proposal": ("topic", "question_1", "question_2", "starting_point", "evaluation", "scope"),
    "plan": (
        "early_title", "early_step", "early_check",
        "middle_title", "middle_step", "middle_check",
        "late_title", "late_step", "late_check",
    ),
    "discussion": ("audience", "question_1", "question_2"),
}


def elements(node, namespace, name):
    return node.getElementsByTagNameNS(namespace, name)


def unique(nodes, label):
    if len(nodes) != 1:
        raise ValueError(f"{label}应有且仅有一个，实际找到 {len(nodes)} 个。")
    return nodes[0]


def relationships(deck, part):
    path = PurePosixPath(part)
    rels = path.parent / "_rels" / f"{path.name}.rels"
    doc = minidom.parseString(deck.read(str(rels)))
    return {
        edge.getAttribute("Id"): (
            edge.getAttribute("Type"),
            posixpath.normpath(posixpath.join(
                str(path.parent), edge.getAttribute("Target")
            )).lstrip("/"),
        )
        for edge in doc.getElementsByTagName("Relationship")
        if edge.getAttribute("TargetMode") != "External"
    }


def ordered_slides(deck):
    part = "ppt/presentation.xml"
    index = minidom.parseString(deck.read(part))
    links = relationships(deck, part)
    slide_ids = unique(elements(index, P, "sldIdLst"), "幻灯片顺序列表")
    parts = [
        links[node.getAttributeNS(R, "id")][1]
        for node in elements(slide_ids, P, "sldId")
    ]
    if not parts or len(set(parts)) != len(parts):
        raise ValueError("通用母版应至少有一张幻灯片，且不得重复引用同一页。")
    return parts


def section_slides(deck):
    anchors = {f"phdscout:{section}.{field}": [] for section, fields in SECTIONS.items() for field in fields}
    for position, part in enumerate(ordered_slides(deck), start=1):
        doc = minidom.parseString(deck.read(part))
        for shape in elements(doc, P, "sp"):
            name = elements(shape, P, "cNvPr")[0].getAttribute("name")
            if name in anchors:
                anchors[name].append((position, part))

    sections = {}
    for section, fields in SECTIONS.items():
        names = [f"phdscout:{section}.{field}" for field in fields]
        pages = {unique(anchors[name], name) for name in names}
        if len(pages) != 1:
            raise ValueError(f"{section} 的定制文本框应位于同一张幻灯片。")
        sections[section] = pages.pop()
    if len(set(sections.values())) != len(sections):
        raise ValueError("拟研究问题、阶段计划和交流讨论应使用各自的幻灯片。")
    return sections


def get_content(path):
    content = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(content, dict) or set(content) != set(SECTIONS):
        raise ValueError("定制文案须包含 proposal、plan、discussion 三节。")
    for section, fields in SECTIONS.items():
        values = content[section]
        if not isinstance(values, dict) or set(values) != set(fields) | {"notes"}:
            raise ValueError(f"{section} 的字段与 example.json 不符。")
        for field, text in values.items():
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{section}.{field} 需要填写文字。")
            if field != "notes" and ("\r" in text or "\n" in text):
                raise ValueError(f"{section}.{field} 对应单行文本框。")
    return content


def replace_text(text_nodes, value, label):
    if not text_nodes:
        raise ValueError(f"{label} 缺少可编辑文本。")
    for index, node in enumerate(text_nodes):
        for child in list(node.childNodes):
            node.removeChild(child)
        if index == 0:
            node.appendChild(node.ownerDocument.createTextNode(value))


def update_slide(raw, section, fields, values):
    doc = minidom.parseString(raw)
    shapes = elements(doc, P, "sp")
    for field in fields:
        anchor = f"phdscout:{section}.{field}"
        shape = unique([
            shape for shape in shapes
            if elements(shape, P, "cNvPr")[0].getAttribute("name") == anchor
        ], anchor)
        replace_text(elements(shape, A, "t"), values[field], anchor)
    return doc.toxml(encoding="UTF-8")


def update_notes(raw, text):
    doc = minidom.parseString(raw)
    body = unique([
        shape for shape in elements(doc, P, "sp")
        if any(ph.getAttribute("type") == "body" for ph in elements(shape, P, "ph"))
    ], "讲者备注正文")
    text_body = unique(elements(body, P, "txBody"), "讲者备注文本框")
    paragraphs = list(elements(text_body, A, "p"))
    if not paragraphs:
        raise ValueError("母版讲者备注缺少可复用段落。")
    template = paragraphs[0].cloneNode(deep=True)
    for paragraph in paragraphs:
        text_body.removeChild(paragraph)
    for line in text.splitlines():
        paragraph = template.cloneNode(deep=True)
        replace_text(elements(paragraph, A, "t"), line, "讲者备注")
        text_body.appendChild(paragraph)
    return doc.toxml(encoding="UTF-8")


def customize(master, content, output):
    with ZipFile(master) as deck:
        changes = {}
        for section, (position, slide) in section_slides(deck).items():
            notes = unique([
                target for kind, target in relationships(deck, slide).values()
                if kind == f"{R}/notesSlide"
            ], f"第 {position} 页的讲者备注")
            if notes in changes:
                raise ValueError("定制页的讲者备注必须各自独立。")
            changes[slide] = update_slide(deck.read(slide), section, SECTIONS[section], content[section])
            changes[notes] = update_notes(deck.read(notes), content[section]["notes"])
        for raw in changes.values():
            minidom.parseString(raw)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".pptx") as draft:
            with ZipFile(draft.name, "w") as result:
                for entry in deck.infolist():
                    name = entry.filename
                    data = changes[name] if name in changes else deck.read(name)
                    result.writestr(entry, data)
            os.link(draft.name, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master", type=Path, required=True, help="通用母版 PPTX")
    parser.add_argument("--content", type=Path, required=True, help="单导师定制文案 JSON")
    parser.add_argument("--output", type=Path, required=True, help="新建导师版 PPTX")
    args = parser.parse_args()
    try:
        customize(args.master, get_content(args.content), args.output)
    except (OSError, ValueError, KeyError, ExpatError, BadZipFile) as error:
        parser.exit(1, f"生成失败：{error}\n")
    print(args.output)


if __name__ == "__main__":
    main()
