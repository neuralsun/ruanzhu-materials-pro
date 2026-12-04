<div align="center">

# 软著材料生产 Skill · Pro

**把已经写完的真实软件，整理成能过形式审查的软著三件套**

说明书 · 界面截图 · 源程序文档

[![License](https://img.shields.io/badge/license-MIT-2ea44f.svg)](LICENSE)
[![Skill](https://img.shields.io/badge/skill-Claude%20Code%20%7C%20Codex%20%7C%20DSH-6f42c1.svg)](#装载方式)
[![Python](https://img.shields.io/badge/python-3.9%2B-3776AB.svg?logo=python&logoColor=white)](#脚本)
[![Docs](https://img.shields.io/badge/说明书-8000--12000%20字%20%2F%2015%2B%20页-1a5276.svg)](#文档骨架)
[![Gates](https://img.shields.io/badge/门禁-14%20项自动校验-orange.svg)](#质量门禁)

</div>

---

## 这玩意儿解决什么问题

软著（软件著作权登记）的形式审查不看代码多优雅，只看材料**像不像一家正常公司认真准备的**。
而自己动手写，通常会死在三个地方：

| 痛点 | 典型表现 | 本 Skill 的解法 |
|---|---|---|
| **结构失控** | 目录写到小节级、封面和正文挤一页、16 张截图做成横跨四页的登记表 | 固定骨架 + 表格预算 + 层次信息一律树状图 |
| **图文对不上** | 正文写「点击导出」，截图上按钮叫「保存」；图号 1-5 之后直接跳到 7 | 源码 GUI 清单为唯一事实源 + 图号双向绑定门禁 |
| **机器味太重** | 满屏 `$...$` 乱码、`✓ ⚙ ⚠` 变方框、通篇「本系统功能强大、界面友好」 | 禁 LaTeX/装饰符号 + 强制写「输入/校验/输出/异常」 |

一句话：**它不是帮你"编"文档，而是把你已经做出来的东西，按审查员认的格式摆好。**

---

## 它是什么 / 不是什么

| 是 | 不是 |
|---|---|
| 面向**已开发完成**的软件（桌面 / Web / 移动 / 插件） | 从需求出发帮你造一个软件的项目 |
| 以**源代码为唯一事实来源**的文档生产流程 | 只改文字、不看代码的润色工具 |
| 一套可复跑的规范（`.md` 源头 + 脚本门禁） | 一次性交付、改版就重写的手工作坊 |
| 覆盖「说明书 + 截图 + 源程序」三件套 | 专利说明书 / 论文 / 标书 |

---

## 交付物

```
<交付目录>\
├── {软件名}_{版本}_用户使用说明书.md      ← 源头，可 diff、可复审
├── {软件名}_{版本}_用户使用说明书.docx    ← Word 成品，交版权中心
├── {软件名}_{版本}_源程序.docx            ← 前 30 页 + 后 30 页，每页 50 行
└── htmlfiles\
    ├── figure_1.png … figure_N.png        ← 界面截图（真实截图优先）
    └── figure_1.html … figure_N.html      ← 仅 HTML 兜底还原时存在
```

---

## 流水线

```mermaid
flowchart LR
    A[信息收集] --> B[源码 GUI 清单]
    B --> C[图文对应表<br/>树状图]
    C --> D[截图<br/>真实优先]
    D --> E[正文 7 章<br/>+ 附录清单]
    E --> F[源程序 docx<br/>50 行/页]
    F --> G{门禁校验}
    G -- FAIL --> E
    G -- PASS --> H[交付]
```

七步里只有第 3 步是不可省的顺序约束：**先定图号，再出图，最后写正文**。
反过来做（边写边编号）几乎必然出现「正文有图 5、文件是 figure_6」，而这一项是形式审查里
最容易被挑出来的硬伤。

---

## 十二条硬规则

| # | 规则 |
|---|---|
| R1 | 图号从 `图1` 起连续，不跳号、不重号、不补零 |
| R2 | 图 N ↔ `htmlfiles/figure_N.png`，正文引用与文件**双向**对应 |
| R3 | 正文前先出「图文对应表」，但它是**树状图页面**，不是表格 |
| R4 | 源代码是唯一事实来源：按钮/页签/列名/标题栏文字逐字一致 |
| R5 | 正文表格 **2-4 个**，只在正文，每表 ≤8 行、单元格 ≤30 字 |
| R6 | 表格**永不跨页**（`cantSplit` + `keep_with_next`） |
| R7 | 封面、目录各自独立成页；封面 22pt 标题 + 5 条属性 |
| R8 | 附录**零表格**：界面元素对照、一致性校验一律正文清单 |
| R9 | 禁 LaTeX/公式语法（`$`、`\frac`、`\sum`、`\begin{`） |
| R10 | 禁装饰符号（`✓ ✔ ✖ ⚙ ⚠ ★ ◔ ⇅ ▯ ▮`），清单写「符合」 |
| R11 | 软件名/版本在封面、页眉、正文、截图标题栏逐字一致 |
| R12 | 8000-12000 汉字（≥15 页），截图 ≥8 张，每模块 3-5 步配图 |

> R9/R10 不是洁癖。Markdown 直转 Word 时 `$...$` 会原样变成乱码源码，`✓`/`⚠` 在缺字体的机器上
> 渲染成方框——形式审查一眼就能看出这是机器批量产物。

---

## 排版铁律：表格是稀缺资源

**错的写法**（一张表横跨四页，审查员立刻知道这是批量生成）：

```markdown
## 图文对应表

| 图号 | 文件 | 章节 | 内容 | 操作 |
|---|---|---|---|---|
| 图1 | figure_1.html | 4.1 | 登录界面 | 步骤1 |
| …  ×16 行
```

**对的写法**（一张树状图 + 两张附录清单）：

```markdown
## 1.4 图文对应表

本节以树状图给出全文图文对应关系：根节点为软件名称与版本号，一级分支为各章，
叶子为各章引用的图号与内容简述。

![](htmlfiles/figure_1.png)
<!-- WordStyle:Caption -->
**图 1** 图文对应表总览
```

```markdown
# 附录 A 界面元素对照清单

- 图 2 主界面：导航栏、工具栏、状态栏（符合）
- 图 3 病例列表：状态筛选、导出按钮（符合）
```

树状图长这样（模板见 [`assets/tree-diagram-template.html`](assets/tree-diagram-template.html)）：

```
┌────────────────┐      ┌──────────────┐      ┌─────────────────────┐
│  软件名 V1.0   │─────▶│ 4 使用说明   │─────▶│ 图 5 登录与主界面   │
└────────────────┘      └──────────────┘      └─────────────────────┘
                        浅蓝一级节点            白底细边叶子
```

配色只有一套：根 `#1a5276`、一级 `#d6eaf8`、叶子白底 `#aed6f1` 边、连线 `#7fb3d5`。
一种强调色就够，因为审查场景是黑白打印——浅蓝在白纸上仍可辨，深色块保住层次。

模板实际渲染效果（`assets/tree-diagram-template.html` → headless 截图）：

![树状图模板效果](assets/tree-diagram-preview.png)

---

## 真实截图：脚本跑，不靠手按

软著要的是「软件就长这样、这些功能真的能用」的证据。所以这里不做 AI 画图——两个脚本直接驱动**你正在跑的程序**，
点按钮、填表单、逐屏截图，产出 `figure_N.png`。

### 桌面程序（tkinter / Qt / WPF / WinForms / Electron）

```bash
# 1. 先找窗口
python scripts/capture_gui.py --list --filter 库存

# 2. 统一窗口尺寸 + 按流程逐屏截图
python scripts/capture_gui.py --title "智能仓储管理系统" --resize 1360x820 \
       --out htmlfiles --steps steps.json
```

Win32 + Pillow，零框架依赖（不用 pywinauto，不受控件框架限制）。要点：

- 连标题栏一起截 —— 软著要能看到软件名与版本；
- 目标程序非 DPI 感知时会画出纯黑边，脚本自动裁掉；
- 点击坐标按「图片像素 → 屏幕像素」自动换算，你照着截图上的位置写坐标就行；
- 每张图打印 `figure_3.png  入库登记`，可直接拿去写图文对应表。

### Web 程序

```bash
python scripts/capture_web.py --url http://127.0.0.1:8000/login --out htmlfiles --steps steps.json
```

纯标准库实现的 CDP 客户端直接驱动无头 Edge / Chrome —— 真实渲染、真实 DOM、真实数据，**不用装 Playwright**。

![capture_web.py 实拍示例](assets/capture-web-demo.png)

### steps.json：动作词相同，定位方式不同

桌面脚本用**图片坐标**定位（照着截图上的像素写），Web 脚本用 **CSS 选择器**定位：

```json
// capture_gui.py —— xy 是 figure_N.png 上的像素位置
{"steps": [
  {"action": "focus"},
  {"action": "wait", "ms": 500},
  {"action": "shot", "name": "主界面"},
  {"action": "click", "xy": [186, 105]},
  {"action": "type", "text": "RK20261204001"},
  {"action": "wait", "ms": 600},
  {"action": "shot", "name": "出库登记"}
]}
```

```json
// capture_web.py —— selector 是页面元素的 CSS 选择器
{"steps": [
  {"action": "wait_for", "selector": "#list"},
  {"action": "fill", "selector": "#username", "value": "zhangsan"},
  {"action": "click", "selector": "button.login"},
  {"action": "shot", "name": "登录与主界面", "wait_ms": 600},
  {"action": "eval", "js": "document.querySelector('#tab-out').click()"},
  {"action": "shot", "name": "出库登记"}
]}
```

下面这张就是 `capture_gui.py` 在演示程序上**点完「出库登记」后截的真图**（真实窗口、真实控件、演示数据，
状态栏已变成「正在执行 出库登记」）：

![capture_gui.py 实拍示例](assets/capture-gui-demo.png)

拍不到的部分——需要硬件设备的、需要人工判断的专业影像界面、自绘画布里的具体内容——手工补拍，
并在附录 B 里标出哪几张是手工的。这条边界写死在 `references/capture-automation.md`。

---

## 质量门禁

两个脚本，一条命令，能自动判的全判掉，人只看文风和内容虚实。

```bash
python scripts/check_manual.py 说明书.md --htmlfiles htmlfiles
python scripts/polish_docx.py  说明书.docx --check
```

真实项目上的输出（该样本为已通过形式审查的 16 图说明书）：

```
==============================================
说明书门禁：XX系统_V1.0_用户使用说明书.md
==============================================
 [PASS] 字数 11528（8000-12000）
 [PASS] 图号连续 1..16
 [PASS] 正文图题数与引用数一致            图题 16 / 引用 16
 [PASS] 截图数量 ≥8                      实际 16 张
 [PASS] 引用集合 = 文件集合
 [PASS] 正文表格 1-4 个                  实际 3 个
 [PASS] 附录零表格                       附录内 0 个
 [PASS] 表格规格 ≤8 行/格 ≤30 字
 [PASS] Cover 标记 ≥2                    实际 2
 [PASS] TOC 标记 = 1                     实际 1
 [PASS] Caption 标记 = 图数              16 / 16
 [PASS] 无 LaTeX 语法
 [PASS] 无装饰符号
 [PASS] 图文对应表为图不是表              有图无表
----------------------------------------------
14 项，通过 14，失败 0
```

`polish_docx.py` 负责 docx 侧的体检与手术：表格每行 `cantSplit`、除末行外 `keep_with_next`、
表头跨页重复、六边 0.5pt 单线黑框、宽度 100%、页脚 PAGE 域、图片段落与图题同页。
手术前自动留 `.bak_docx` 备份。

---

## 仓库结构

```
ruanzhu-materials-pro/
├── SKILL.md                          ← 主文件：硬规则、流程、失败模式
├── references/
│   ├── manual-template.md            ← 7 章骨架、表格预算、字数扩充优先级
│   ├── real-screenshot.md            ← 真实截图工作流 + HTML 兜底 + GUI 清单
│   ├── capture-automation.md         ← 截图自动化：桌面/Web 脚本、steps.json、边界
│   ├── tree-diagram-spec.md          ← 树状图规范（四张必画、配色、连线）
│   ├── diagram-spec.md               ← 架构图/流程图（黑白灰、直角折线）
│   ├── docx-render.md                ← docx 排版：封面分页、防跨页、字体字号
│   ├── srcdoc-spec.md                ← 源程序文档规范（与脚本口径一致）
│   └── checklist.md                  ← A-F 六组交付校验
├── assets/
│   ├── tree-diagram-template.html    ← 树状图模板（改字即用）
│   ├── architecture-template.html    ← 黑白灰架构图模板
│   ├── tree-diagram-preview.png      ← 树状图渲染效果
│   └── capture-gui-demo.png          ← 桌面截图脚本实拍示例
├── scripts/
│   ├── check_manual.py               ← 说明书门禁（14 项）
│   ├── capture_gui.py                ← Windows 桌面真实截图（Win32 + Pillow）
│   ├── capture_web.py + _cdp.py      ← Web 真实截图（纯标准库 CDP）
│   ├── polish_docx.py                ← docx 排版手术 + 体检
│   └── gen_srcdoc.py                 ← 源程序 docx 生成（50 行/页）
├── LICENSE
└── README.md
```

---

## 装载方式

### 作为 Agent Skill

```bash
git clone https://github.com/neuralsun/ruanzhu-materials-pro.git

# Claude Code
cp -r ruanzhu-materials-pro ~/.claude/skills/

# Codex / 通用 agent：把 SKILL.md 拷进项目，并在指令里显式引用
cp ruanzhu-materials-pro/SKILL.md ./AGENTS.md
```

然后一句话触发：

> 用 ruanzhu-materials-pro 给 `src/` 里的软件写软著材料，软件名 XX 系统 V1.0，著作权人 XX 公司。

### 作为纯手工流程

不装 agent 也能用：照着 `references/manual-template.md` 写 `.md`，
用 `assets/*.html` 出图，最后跑三个脚本。

### 脚本依赖

```bash
pip install python-docx      # gen_srcdoc.py / polish_docx.py
# 出图需要 Chrome 或 Edge（headless 截图），不需要 Playwright
```

---

## 脚本

| 脚本 | 用法 | 说明 |
|---|---|---|
| `capture_gui.py` | `python capture_gui.py --title "窗口标题" --resize 1360x820 --steps steps.json` | 桌面程序真实截图；`--list` 先找窗口；自动裁黑边、坐标自动换算 |
| `capture_web.py` | `python capture_web.py --url <URL> --out htmlfiles --steps steps.json` | Web 真实截图；无头 Edge/Chrome + 纯标准库 CDP |
| `gen_srcdoc.py` | `python gen_srcdoc.py <任务目录> [--all]` | 每页 50 行硬分页、全局连续行号、tokenize 剥注释、>60 页截前 30+后 30 |
| `polish_docx.py` | `python polish_docx.py 说明书.docx [--check]` | 表格防跨页、边框统一、页码域、图片同页；`--check` 只体检 |
| `check_manual.py` | `python check_manual.py 说明书.md --htmlfiles htmlfiles` | 字数、图号、双向引用、表格预算、标记、LaTeX/符号扫描 |

出图：

```bash
# Windows（Edge 自带）
msedge --headless --screenshot=figure_1.png --window-size=1400,900 --hide-scrollbars figure_1.html
# macOS / Linux
chrome --headless --screenshot=figure_1.png --window-size=1400,900 --hide-scrollbars figure_1.html
```

---

## 文档骨架

```
封面（独立页，22pt 标题 + 5 条属性）
目录（独立页，只到章级）
1 引言              1.4 图文对应表 ← 树状图
2 软件概述          2.2 总体架构图 / 2.3 模块结构 ← 图
3 运行环境与安装    硬件表 / 软件表（表格预算内）
4 软件使用说明      每模块 3-5 步、每步配图
5 功能模块详解      输入→校验→处理→存储→反馈→异常，纯文字
6 常见问题与故障排除 表格（预算内）
7 技术支持
附录 A 界面元素对照清单（清单）
附录 B 一致性校验清单（清单）
```

---

## 和「让 AI 随便写一份手册」的差别

| 维度 | 随手生成 | 本 Skill |
|---|---|---|
| 事实来源 | 模型想象 | 源码 GUI 清单 + 真实截图 |
| 图与文 | 各写各的，事后对不上 | 先树状图定图号，双向门禁校验 |
| 表格 | 想到就插，一表四页 | 预算 2-4 个，防跨页，层次信息改图 |
| 公式 | `$...$` 直接进 Word 变乱码 | 全文扫描 0 处 |
| 篇幅 | 要么 3000 字水，要么 2 万字灌 | 8000-12000，够了就停 |
| 改版 | 全部重写 | `.md` 源头可 diff，只补变动的模块 |

---

## 真实踩过的坑

| 现象 | 根因 | 处理 |
|---|---|---|
| Word 里出现 `\frac{...}` 源码 | Markdown 直转未清理 | R9 扫描，改中文算式 |
| 表格被切两页、第二页只剩一行 | 缺 `cantSplit` | `polish_docx.py` |
| 目录占了两页 | 目录列到小节级 | 只留章级 |
| 正文有图 5，文件是 figure_6 | 边写边编号 | 先出对应表再出图 |
| 手册读完像模板 | 只堆形容词 | 每模块补「输入/校验/输出/异常」四问 |
| 截图带桌面和真名手机号 | 直接截全屏 | 只截窗口 + 演示数据去隐私 |
| 写了源码里没有的按钮 | 凭想象补界面 | 以 GUI 清单为准，删未实现功能 |
| 源程序每页不到 50 行被质疑注水 | 手拼空行多 | `gen_srcdoc.py` 硬分页 |

---

## FAQ

**Q：我的软件是 Web 端，没有"窗口标题栏"怎么办？**
A：把浏览器地址栏、页面 H1、面包屑当作界面事实来源，同样逐字对齐；截图用统一视口宽度（1440）。

**Q：功能模块少于 5 个，凑不够 8 张图？**
A：拆子功能（列表页 / 详情页 / 编辑弹窗各算一张），再加一张总体架构图和一张核心流程图。
不允许为凑图数硬画，`references/tree-diagram-spec.md` 末尾有判别标准。

**Q：能用 AI 生成界面截图吗？**
A：不建议。截图是"软件存在"的证据，生成图与源码必然有偏差，审查员核对时对不上更糟。
真的跑不起来，用 HTML 按 GUI 清单逐元素还原，色值字体都从源码取。

**Q：字数超了会怎样？**
A：形式审查不罚超字数，但超过 12000 字通常是灌水，反而拉低可信度。`check_manual.py` 会提示。

**Q：只提交 `.md` 行不行？**
A：不行。版权中心收 Word/PDF；`.md` 只是可维护的源头，`.docx` 才是交付物。

---

## Roadmap

- [ ] 多语言源程序文档（Java / C# / C++ / TS 的注释剥离与排序规则）
- [ ] 说明书 `.md` → `.docx` 的 reference.docx 模板（版式一次配好）
- [ ] 图表一致性的视觉校验（截图与 GUI 清单文字比对）
- [ ] 英文版 README / skill description

---

## License

[MIT](LICENSE) · 拿去用、拿去改，出材料顺利就好。

> 本项目只处理**你自己拥有著作权的软件**的材料整理。软件名称、公司名、演示数据请自行替换为真实信息。
