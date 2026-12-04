#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""说明书门禁校验 —— 机器能判的项全判掉，人工只看文风与内容虚实。

用法：
    python check_manual.py 说明书.md
    python check_manual.py 说明书.md --htmlfiles htmlfiles
    python check_manual.py 说明书.md --min-chars 8000 --max-chars 12000 --min-figures 8 --max-tables 4

退出码：0 全通过；1 有 FAIL。
"""
import argparse
import re
import sys
from pathlib import Path

CJK = re.compile(r"[\u4e00-\u9fff]")
FIG_REF = re.compile(r"!\[[^\]]*\]\(htmlfiles/figure_(\d+)\.png\)")
CAPTION = re.compile(r"\*\*图\s*(\d+)\*\*")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
DECOR = "✓✔✖✗⚙⚠★◔⇅▯▮"
LATEX_PATTERNS = [r"\$", r"\\frac", r"\\sum", r"\\begin\{"]


def read(md_path):
    text = Path(md_path).read_text(encoding="utf-8", errors="replace")
    return text.replace("\r\n", "\n")


def split_sections(lines):
    """按标题切段：返回 [(level, title, [lines])]"""
    sections, cur = [], (0, "", [])
    for ln in lines:
        m = HEADING.match(ln)
        if m:
            sections.append(cur)
            cur = (len(m.group(1)), m.group(2).strip(), [])
        else:
            cur[2].append(ln)
    sections.append(cur)
    return sections


def table_blocks(lines):
    """相邻的 '|' 行构成一个表；返回 [(起始行号, 块行列表)]"""
    blocks, buf, start = [], [], None
    for i, ln in enumerate(lines, 1):
        if ln.strip().startswith("|"):
            if not buf:
                start = i
            buf.append(ln)
        else:
            if buf:
                blocks.append((start, buf))
                buf = []
    if buf:
        blocks.append((start, buf))
    return blocks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("md")
    ap.add_argument("--htmlfiles", default=None, help="截图目录，默认取 md 同级 htmlfiles")
    ap.add_argument("--min-chars", type=int, default=8000)
    ap.add_argument("--max-chars", type=int, default=12000)
    ap.add_argument("--min-figures", type=int, default=8)
    ap.add_argument("--max-tables", type=int, default=4)
    ap.add_argument("--max-table-rows", type=int, default=8)
    ap.add_argument("--max-cell-chars", type=int, default=30)
    args = ap.parse_args()

    md = Path(args.md)
    text = read(md)
    lines = text.split("\n")
    results = []

    def check(name, ok, detail=""):
        results.append((name, ok, detail))

    # 1 字数
    chars = len(CJK.findall(text))
    check("字数 %d（%d-%d）" % (chars, args.min_chars, args.max_chars),
          args.min_chars <= chars <= args.max_chars)

    # 2 图号 / 双向引用
    refs = [int(n) for n in FIG_REF.findall(text)]
    caps = [int(n) for n in CAPTION.findall(text)]
    uniq = sorted(set(refs + caps))
    continuous = uniq == list(range(1, len(uniq) + 1)) and uniq != []
    check("图号连续 1..%d" % (uniq[-1] if uniq else 0), continuous,
          "" if continuous else "实际：%s" % uniq)
    check("正文图题数与引用数一致", len(caps) == len(refs),
          "图题 %d / 引用 %d" % (len(caps), len(refs)))

    # 3 文件集合
    figdir = Path(args.htmlfiles) if args.htmlfiles else md.parent / "htmlfiles"
    files = sorted(int(p.stem.split("_")[1]) for p in figdir.glob("figure_*.png")) if figdir.is_dir() else []
    check("截图数量 ≥%d" % args.min_figures, len(files) >= args.min_figures, "实际 %d 张" % len(files))
    check("引用集合 = 文件集合", sorted(set(refs)) == sorted(set(files)),
          "引用 %s / 文件 %s" % (sorted(set(refs))[:3] + ["…"], sorted(set(files))[:3] + ["…"])
          if sorted(set(refs)) != sorted(set(files)) else "")

    # 4 表格总量与规格
    blocks = table_blocks(lines)
    sections = split_sections(lines)
    appendix_spans = []
    for idx, (lvl, title, body) in enumerate(sections):
        if title.startswith("附录") or title.startswith("Appendix"):
            appendix_spans.append(body)
    appendix_table_count = sum(len(table_blocks(body)) for body in appendix_spans)
    check("正文表格 1-%d 个" % args.max_tables,
          1 <= len(blocks) <= args.max_tables, "实际 %d 个" % len(blocks))
    check("附录零表格", appendix_table_count == 0, "附录内 %d 个" % appendix_table_count)
    oversized = []
    for start, blk in blocks:
        data_rows = max(len(blk) - 2, 0)
        cells = [c.strip() for ln in blk for c in ln.strip().strip("|").split("|")]
        if data_rows > args.max_table_rows or any(len(c) > args.max_cell_chars for c in cells):
            oversized.append("第 %d 行起的表（%d 行数据）" % (start, data_rows))
    check("表格规格 ≤%d 行/格 ≤%d 字" % (args.max_table_rows, args.max_cell_chars),
          not oversized, "；".join(oversized))

    # 5 WordStyle 标记
    cover = text.count("<!-- WordStyle:Cover -->")
    toc = text.count("<!-- WordStyle:TOC -->")
    caption_mark = text.count("<!-- WordStyle:Caption -->")
    check("Cover 标记 ≥2", cover >= 2, "实际 %d" % cover)
    check("TOC 标记 = 1", toc == 1, "实际 %d" % toc)
    check("Caption 标记 = 图数", caption_mark == len(caps), "%d / %d" % (caption_mark, len(caps)))

    # 6 LaTeX 与装饰符号
    latex_hits = {p: len(re.findall(p, text)) for p in LATEX_PATTERNS}
    latex_total = sum(latex_hits.values())
    check("无 LaTeX 语法", latex_total == 0, str({k: v for k, v in latex_hits.items() if v}))
    decor_hits = {ch: text.count(ch) for ch in DECOR if text.count(ch)}
    check("无装饰符号", not decor_hits, str(decor_hits))

    # 7 树状图替代表格
    tree_ok, tree_detail = False, "未找到 1.4 图文对应表小节"
    for lvl, title, body in sections:
        if "图文对应表" in title:
            has_img = bool(FIG_REF.search("\n".join(body)))
            has_table = bool(table_blocks(body))
            tree_ok = has_img and not has_table
            tree_detail = "有图无表" if tree_ok else (
                "用了表格" if has_table else "没有引用图片")
            break
    check("图文对应表为图不是表", tree_ok, tree_detail)

    width = max(len(n) for n, _, _ in results)
    fails = 0
    print("=" * (width + 26))
    print("说明书门禁：%s" % md.name)
    print("=" * (width + 26))
    for name, ok, detail in results:
        tag = "PASS" if ok else "FAIL"
        fails += 0 if ok else 1
        print(" [%s] %-*s  %s" % (tag, width, name, detail))
    print("-" * (width + 26))
    print("%d 项，通过 %d，失败 %d" % (len(results), len(results) - fails, fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
