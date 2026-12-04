#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""docx 排版手术：表格永不跨页、表格外观统一、页脚页码补齐、图片与图题不分家。

用法：
    python polish_docx.py 说明书.docx            # 就地修，自动 .bak_docx 备份
    python polish_docx.py 说明书.docx --check    # 只体检，不改文件
    python polish_docx.py <目录>                 # 递归处理目录下所有 .docx
    python polish_docx.py 说明书.docx --no-borders

依赖：python-docx
"""
import argparse
import shutil
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

BORDER_EDGES = ("top", "left", "bottom", "right", "insideH", "insideV")


def _has(el, tag):
    return el.find(qn("w:" + tag)) is not None


def unsplit_tables(doc):
    """每行 cantSplit；除末行外段落 keep_with_next —— 整表不跨页。返回处理表数。"""
    n = 0
    for tbl in doc.tables:
        rows = tbl.rows
        for i, row in enumerate(rows):
            trPr = row._tr.get_or_add_trPr()
            if not _has(trPr, "cantSplit"):
                trPr.append(OxmlElement("w:cantSplit"))
            if i < len(rows) - 1:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        p.paragraph_format.keep_with_next = True
        # 表头行跨页重复
        if len(rows) > 1:
            trPr = rows[0]._tr.get_or_add_trPr()
            if not _has(trPr, "tblHeader"):
                trPr.append(OxmlElement("w:tblHeader"))
        n += 1
    return n


def unify_tables(doc):
    """宽度 100%、六边 0.5pt 单线黑框、表头加粗居中。"""
    n = 0
    for tbl in doc.tables:
        tblPr = tbl._tbl.tblPr
        for tag in ("tblW", "tblBorders"):
            old = tblPr.find(qn("w:" + tag))
            if old is not None:
                tblPr.remove(old)
        tblW = OxmlElement("w:tblW")
        tblW.set(qn("w:w"), "5000")
        tblW.set(qn("w:type"), "pct")
        tblPr.append(tblW)
        borders = OxmlElement("w:tblBorders")
        for edge in BORDER_EDGES:
            el = OxmlElement("w:" + edge)
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), "4")
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), "000000")
            borders.append(el)
        tblPr.append(borders)
        for cell in tbl.rows[0].cells:
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for r in p.runs:
                    r.font.bold = True
        n += 1
    return n


def ensure_footer_page_number(doc):
    """页脚居中「第 N 页」；已有 PAGE 域则跳过。返回是否新增。"""
    sec = doc.sections[0]
    footer = sec.footer
    for p in footer.paragraphs:
        if p._p.findall(".//" + qn("w:instrText")):
            return False
    p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for text, is_field in (("第 ", False), (None, True), (" 页", False)):
        if is_field:
            run = p.add_run()
            for kind, payload in (("begin", None), ("instr", " PAGE "), ("end", None)):
                if kind == "instr":
                    el = OxmlElement("w:instrText")
                    el.set(qn("xml:space"), "preserve")
                    el.text = payload
                    run._r.append(el)
                else:
                    el = OxmlElement("w:fldChar")
                    el.set(qn("w:fldCharType"), kind)
                    run._r.append(el)
        else:
            p.add_run(text)
    return True


def _is_image_paragraph(p):
    return bool(p._p.findall(".//" + qn("w:drawing")) or p._p.findall(".//" + qn("w:pict")))


def keep_figure_with_caption(doc):
    """图片段落 keep_with_next，避免图与图题被拆到两页。返回处理段落数。"""
    n = 0
    for p in doc.paragraphs:
        if _is_image_paragraph(p):
            p.paragraph_format.keep_with_next = True
            n += 1
    return n


def inspect(doc):
    """体检：返回问题列表。"""
    issues = []
    for i, tbl in enumerate(doc.tables, 1):
        missing = 0
        for row in tbl.rows:
            trPr = row._tr.find(qn("w:trPr"))
            if trPr is None or trPr.find(qn("w:cantSplit")) is None:
                missing += 1
        if missing:
            issues.append("表 %d：%d 行缺 cantSplit" % (i, missing))
    has_page_field = any(
        p._p.findall(".//" + qn("w:instrText")) for p in doc.sections[0].footer.paragraphs
    )
    if not has_page_field:
        issues.append("页脚缺 PAGE 域")
    loose = sum(
        1 for p in doc.paragraphs
        if _is_image_paragraph(p) and not p.text.strip()          # 图片独占一段
        and not p.paragraph_format.keep_with_next
    )
    if loose:
        issues.append("%d 张图片与图题可能被拆到两页" % loose)
    return issues


def process(path: Path, check_only=False, borders=True):
    doc = Document(str(path))
    problems = inspect(doc)
    if check_only:
        print("[check] %s" % path.name)
        if problems:
            for it in problems:
                print("        - %s" % it)
            return 1
        print("        - 表格防跨页 / 页码域 / 图片同页：全部正常")
        return 0

    ntbl = unsplit_tables(doc)
    if borders:
        unify_tables(doc)
    footer_added = ensure_footer_page_number(doc)
    nfig = keep_figure_with_caption(doc)

    backup = path.with_suffix(path.suffix + ".bak_docx")
    if not backup.exists():
        shutil.copy2(path, backup)
    doc.save(str(path))
    print("[ok] %s：%d 个表格防跨页%s，页脚%s，%d 张图绑定图题"
          % (path.name, ntbl, "并统一边框" if borders else "",
             "已补页码" if footer_added else "已有页码", nfig))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--check", action="store_true", help="只体检不改")
    ap.add_argument("--no-borders", action="store_true", help="不改表格边框")
    args = ap.parse_args()

    target = Path(args.target)
    files = sorted(target.glob("*.docx")) if target.is_dir() else [target]
    files = [f for f in files if not f.name.startswith("~$")]
    if not files:
        print("没有找到 .docx")
        return 1
    code = 0
    for f in files:
        code |= process(f, args.check, not args.no_borders)
    return code


if __name__ == "__main__":
    sys.exit(main())
