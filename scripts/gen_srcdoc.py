# -*- coding: utf-8 -*-
"""软著源代码 Word 文档生成器 v3.

规范(版权中心惯例 + 用户定制):
- 每页 50 行硬分页, 行距固定 12.3pt, 窄页边距, 精确 60 页(超 60 截前 30+后 30)
- 西文 Times New Roman 9pt + 中文宋体
- 全局连续行号前缀("%5d  ")
- 剥离全部 # 注释(tokenize 精确识别, 字符串内 # 不受影响); docstring 保留
- 不写文件分隔注释; 只收 .py; 排除 __init__/__main__/样板文件; 连续空行压缩

用法:
  python gen_srcdoc.py <任务目录>
  python gen_srcdoc.py <output根目录> --all
"""
import io
import json
import re
import sys
import tokenize
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

LINES_PER_PAGE = 50
KEEP_PAGES = 30
MAX_PAGE = 60
CODE_WIDTH = 73          # 行号前缀占 7 字符, 合计 80 防折行
LINE_NO_FMT = "{:5d}  "
EXCLUDE_NAMES = {"__init__.py", "__main__.py", "setup.py", "conftest.py"}


def strip_comments(source: str) -> str:
    """tokenize 精确剥离 # 注释(整行与行尾), 字符串内的 # 不动; 失败回退正则."""
    try:
        out_lines = []
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
        comments = {s for (ttype, _, s, (erow, ecol), _) in tokens if ttype == tokenize.COMMENT}
        # 按行重写: 删除注释 span
        lines = source.splitlines()
        starts = {}
        for (ttype, sstr, (srow, scol), (erow, ecol), _) in tokens:
            if ttype == tokenize.COMMENT:
                starts.setdefault(srow, []).append((scol, ecol))
        for idx, ln in enumerate(lines, 1):
            spans = starts.get(idx)
            if not spans:
                out_lines.append(ln)
                continue
            for scol, ecol in sorted(spans, reverse=True):
                ln = ln[:scol] + ln[ecol:]
            out_lines.append(ln.rstrip())
        return "\n".join(out_lines)
    except Exception:
        fallback = []
        for ln in source.splitlines():
            if ln.strip().startswith("#"):
                continue
            fallback.append(ln)
        return "\n".join(fallback)


def _clean_line(ln: str) -> str:
    ln = ln.expandtabs(4).rstrip()
    ln = "".join(ch if (ch.isprintable() or ch == " ") else "" for ch in ln)
    return ln[:CODE_WIDTH]


def _is_boilerplate(text: str) -> bool:
    code = re.sub(r'"""[\s\S]*?"""', "", text)
    code = re.sub(r"'''[\s\S]*?'''", "", code)
    lines = [l for l in code.splitlines() if l.strip()]
    return len(lines) < 8


def collect_source(src_dir: Path):
    files = [p for p in src_dir.rglob("*.py") if p.is_file() and p.name not in EXCLUDE_NAMES]
    files = [p for p in files if not _is_boilerplate(p.read_text(encoding="utf-8", errors="replace"))]

    def sort_key(p: Path):
        rel = p.relative_to(src_dir).as_posix().lower()
        tier = 0 if "/core/" in rel or rel.startswith("core/") else \
               1 if ("/gui/" in rel or "/ui/" in rel or "/views/" in rel) else \
               2 if "test" not in rel else 3
        return (tier, rel)

    lines = []
    for f in sorted(files, key=sort_key):
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        text = strip_comments(text)
        prev_blank = True   # 文件开头不留空行
        for ln in text.splitlines():
            ln = _clean_line(ln)
            if not ln.strip():
                if prev_blank:
                    continue
                prev_blank = True
            else:
                prev_blank = False
            lines.append(ln)
    return lines, len(files)


def add_page_field(par):
    r = par.add_run()._r
    b = OxmlElement("w:fldChar")
    b.set(qn("w:fldCharType"), "begin")
    r.append(b)
    i = OxmlElement("w:instrText")
    i.set(qn("xml:space"), "preserve")
    i.text = " PAGE "
    r.append(i)
    e = OxmlElement("w:fldChar")
    e.set(qn("w:fldCharType"), "end")
    r.append(e)


def _cjk_run(par, text, size=9, bold=False):
    r = par.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(size)
    r.font.bold = bold
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    return r


def build_docx(out_path: Path, title: str, lines):
    numbered = [LINE_NO_FMT.format(n) + ln for n, ln in enumerate(lines, 1)]
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(9)
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    pf = style.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = Pt(12.3)

    sec = doc.sections[0]
    sec.top_margin = Cm(1.8)
    sec.bottom_margin = Cm(1.8)
    sec.left_margin = Cm(2.0)
    sec.right_margin = Cm(2.0)
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for piece, fld in ((f"{title}  源程序    第 ", False), (None, True), (" 页", False)):
        if fld:
            add_page_field(hp)
            continue
        r = hp.add_run(piece)
        r.font.size = Pt(9)
        r.font.name = "Times New Roman"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    total_pages = (len(numbered) + LINES_PER_PAGE - 1) // LINES_PER_PAGE
    keep = total_pages <= MAX_PAGE
    page_no = 0
    for start in range(0, len(numbered), LINES_PER_PAGE):
        page_no += 1
        if not keep and KEEP_PAGES < page_no <= total_pages - KEEP_PAGES:
            continue
        chunk = numbered[start:start + LINES_PER_PAGE]
        for ln in chunk:
            _cjk_run(doc.add_paragraph(), ln if ln.strip() else "")
        if start + LINES_PER_PAGE < len(numbered):
            doc.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)

    doc.save(str(out_path))
    return page_no, total_pages, keep


def process(task_dir: Path):
    src = task_dir / "软件源代码"
    if not src.is_dir():
        print(f"[skip] {task_dir.name}: 无 软件源代码/")
        return
    name, ver = task_dir.name, "V1.0"
    mf = task_dir / "manifest.json"
    if mf.is_file():
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
            meta = data.get("meta") if isinstance(data.get("meta"), dict) else data
            name = meta.get("software_name") or name
            ver = meta.get("version") or "V1.0"
        except Exception:
            pass
    lines, nfiles = collect_source(src)
    if not lines:
        print(f"[skip] {task_dir.name}: 无有效源码")
        return
    out = task_dir / f"{name}_{ver}_源程序.docx"
    tmp = task_dir / f"{name}_{ver}_源程序_new.docx"
    pages, total, keep = build_docx(tmp, f"{name} {ver}", lines)
    try:
        tmp.replace(out)
    except PermissionError:
        print(f"[warn] {out.name} 被占用(Word 打开中), 新版保存为 {tmp.name}, 请关闭后手动替换")
        out = tmp
    note = "" if keep else f"(总 {total} 页, 截取前 {KEEP_PAGES}+后 {KEEP_PAGES} = 60 页)"
    print(f"[ok] {out.name}: {nfiles} 文件 {len(lines)} 行 -> {pages} 页 {note}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    root = Path(sys.argv[1])
    if "--all" in sys.argv:
        for d in sorted(p for p in root.iterdir() if p.is_dir()):
            process(d)
    else:
        process(root)


if __name__ == "__main__":
    main()
