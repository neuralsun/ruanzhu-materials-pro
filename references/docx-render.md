# docx 排版细则

`.md` 是源头，`.docx` 是交出去的那一份。Markdown 直转 Word 只会得到"能看"的文档，
下面这些细节才决定它能不能过形式审查。

## 一、页面与正文

| 项目 | 值 |
|---|---|
| 纸张 | A4 纵向，页边距上下 2.54cm / 左右 3.17cm |
| 正文 | 宋体小四（12pt），西文 Times New Roman，行距 1.5 倍，段后 0 |
| 一级标题 | 黑体三号（16pt）加粗，段前 12pt 段后 6pt |
| 二级标题 | 黑体四号（14pt）加粗，段前 6pt 段后 3pt |
| 图题 | 宋体五号（10.5pt），居中，黑色，紧贴图片下一行 |
| 页脚 | 页码域（`PAGE`），居中；页眉可选，写「软件名 版本 用户使用说明书」 |
| 颜色 | 正文纯黑 `#000000`，表格无底纹，图题表题同黑 |

## 二、封面（独立成页）

```
第一页：
  {软件全称}            ← 二号（22pt）加粗，居中
  {版本号}              ← 二号，居中
  用户使用说明书         ← 二号，居中
  （空 1-2 行）
  软件名称：{软件全称}
  版本号：{版本号}
  著作权人：{单位或个人}
  文档类型：用户使用说明书
  编制日期：{YYYY 年 M 月}
  ← 分页符
第二页：目录（独立成页）
```

三个要点：标题必须真的用「标题 1」样式或 22pt 手工字号（不是加粗正文）；
属性五行缩进对齐；封面之后**必须**有分页符，否则目录会顶在封面下半页。

## 三、目录

- 标题写「目　录」（"目"与"录"之间是全角空格），居中。
- 只列到章级 + 附录，2-3 行内排完；可以用「1 引言　2 软件概述　…」横排。
- 需要页码就插 Word 域目录（引用 → 目录），生成后按 F9 更新；不要手打页码。

## 四、表格永不跨页（核心）

python-docx 里给每个表补两件事：

```python
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

def unsplit_tables(doc):
    for tbl in doc.tables:
        rows = tbl.rows
        for i, row in enumerate(rows):
            trPr = row._tr.get_or_add_trPr()
            if trPr.find(qn('w:cantSplit')) is None:
                trPr.append(OxmlElement('w:cantSplit'))      # 单行不许跨页断开
            if i < len(rows) - 1:
                for cell in row.cells:                        # 除末行外与下一行同页
                    for p in cell.paragraphs:
                        p.paragraph_format.keep_with_next = True
```

再统一外观：

```python
def unify_table_style(tbl):
    tblPr = tbl._tbl.tblPr
    # 宽度 100%
    tblW = OxmlElement('w:tblW'); tblW.set(qn('w:w'), '5000'); tblW.set(qn('w:type'), 'pct')
    tblPr.append(tblW)
    # 单线 0.5pt 黑色边框（六边）
    borders = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        el = OxmlElement(f'w:{edge}')
        el.set(qn('w:val'), 'single'); el.set(qn('w:sz'), '4')
        el.set(qn('w:space'), '0');    el.set(qn('w:color'), '000000')
        borders.append(el)
    tblPr.append(borders)
```

表头行加粗、居中、`w:tblHeader`（跨页重复表头）。这些都在 `scripts/polish_docx.py` 里实现好了：

```bash
python scripts/polish_docx.py 说明书.docx          # 就地修，自动 .bak_docx 备份
python scripts/polish_docx.py 说明书.docx --check  # 只体检不改
```

## 五、图片与图题

- 图片宽度统一（正文宽度 15.6cm 的 90%-100%），不加边框、不加阴影。
- 图题固定 `**图 N** 描述`，渲染后为五号居中黑字；图与图题之间不留空段。
- 图题紧跟图片下一行，正文引用句「如 **图 3** 所示」在图片之前或之后一段内。

## 六、转换路径

推荐：`Markdown → pandoc → docx → polish_docx.py`。

```bash
pandoc 说明书.md -o 说明书.docx --reference-doc=assets/reference.docx
python scripts/polish_docx.py 说明书.docx
```

没有 reference.docx 也能跑，只是字体字号要手工在 Word 里调；调完存成 `assets/reference.docx`
复用，后续所有项目都能对齐版式。

## 七、交付前肉眼看四件事

1. 封面是不是单独一页、目录是不是单独一页；
2. 每个表格有没有被切到第二页；
3. 页码从正文第一页开始有没有断；
4. 图题和图片有没有被拆到两页（图题单独留在页底 = 不合格，把图片段落设 `keep_with_next`）。

`polish_docx.py --check` 会把表格跨页、缺页码域、图片与图题分离这几项打出来。
