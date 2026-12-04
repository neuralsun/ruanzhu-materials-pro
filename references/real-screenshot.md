# 界面截图：真实截图优先，HTML 还原兜底

软著要的是「软件长什么样」的证据，不是设计稿。所以顺序永远是：能截真的就截真的。

## 优先级

| 优先级 | 来源 | 适用 |
|---|---|---|
| 最高 | 真实运行截图 | 一切能跑起来的界面（默认全部走这条） |
| 兜底 | HTML 高保真还原 → 转 PNG | 无法运行的界面：未实现模块、历史版本、一闪而过的对话框 |
| 禁止 | 凭空构想 | —— |

同一图号只能有一个来源。真实截图的窗口标题栏文字必须与源码一致。

## 零、先自动化，再手工

人肉点一遍、按一次截图键，16 张图要重复 16 次，还会漏拍、尺寸不齐。**默认走脚本**：

| 目标 | 命令 |
|---|---|
| 桌面程序 | `python scripts/capture_gui.py --title "<窗口标题>" --resize 1360x820 --steps steps.json` |
| Web 程序 | `python scripts/capture_web.py --url <URL> --out htmlfiles --steps steps.json` |

脚本按 `steps.json` 的点击/输入/等待/截图序列跑完整条业务流，输出 `figure_N.png` 并打印
`figure_N.png  <界面名>`，直接拿去写图文对应表。细节与限制见 `references/capture-automation.md`。

只有脚本够不到的场景才手工补：需要硬件设备的界面、需要人工判断的专业影像、自绘画布里的内容、
一闪而过且无法用脚本稳定复现的提示框。手工补的图要在附录 B 里标出来。

## 一、真实截图工作流

### 1. 统一环境
- 同一台机器、同一次会话拍完全部截图，避免主题/缩放跳变。
- 窗口统一尺寸（1360×820 或软件默认主窗口尺寸），关闭其他窗口。
- Windows 缩放 100%，避免发虚；PNG 无损，不用 JPG。
- 只截软件窗口（Alt+PrintScreen 或截图工具选窗口），不要桌面、任务栏、其他应用。

### 2. 演示数据（最容易被忽视的一环）
- 提前造一套**逼真**数据：真实业务名词（商品名、客户名、单号）、合理数量金额、
  覆盖多种状态（正常 / 预警 / 空列表 / 异常提示）。
- 避免：`test`、`123`、`aaa`、全空表格、一眼假的占位符。
- 每张截图承载一个明确的业务时刻：填写完成态、处理成功态、列表有数据态。

### 3. 命名与元数据
- 按第 4 章模块顺序编号，`figure_1.png … figure_N.png`，从 1 连续。
- 存入交付目录 `htmlfiles\`。
- 每张记一行元数据：`图号 | 界面 | 触发操作 | 数据状态`，写正文时直接用。

### 4. 逐张自查
- [ ] 标题栏文字与源码 `title(...)` / 窗口定义逐字一致
- [ ] 按钮、菜单、列头与源码一致
- [ ] 数据清晰可读，无遮挡、无过度缩放
- [ ] 无真实姓名、手机号、身份证、内网 IP
- [ ] 无桌面背景 / 任务栏 / 通知弹窗

## 二、HTML 高保真还原（兜底）

仅当界面确实跑不起来时用。**源代码是唯一事实来源**：标题栏、按钮文字、颜色、布局、
字体全部逐元素还原，模板默认值只在源码没定义时使用。

### 1. 先做 GUI 元素提取表

| 元素类型 | 源代码定义 | 位置(文件:行) | 提取属性 |
|---|---|---|---|
| 窗口标题 | `root.title("XX系统 V2.0")` | main.py:15 | 标题文字 |
| 窗口尺寸 | `root.geometry("1360x820")` | main.py:16 | 宽 1360 高 820 |
| 按钮 | `Button(text="导出", bg="#1a5276")` | toolbar.py:42 | 文字 / 底色 |
| 表格列 | `columns=("单号","客户","金额")` | list_frame.py:88 | 列头文字与顺序 |
| 状态栏 | `Label(text="就绪", relief=SUNKEN)` | main.py:80 | 状态文字 |

支撑框架速查：tkinter / PyQt / PySide / wx / customtkinter / Kivy / DearPyGui、
Swing / JavaFX、Qt / MFC / Win32、WPF / WinForms、Vue / React / 原生 HTML。

### 2. 页面模板

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{界面名} - {软件名} V{版本}</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; }
  body { font-family:"Microsoft YaHei","SimHei",sans-serif; background:#e8e8e8;
         display:flex; justify-content:center; padding:20px; }
  .app-window { width:1360px; background:#fff; border-radius:6px;
                box-shadow:0 4px 20px rgba(0,0,0,.25); overflow:hidden; }
  .title-bar   { background:{源码标题栏色}; color:#fff; padding:10px 16px;
                 font-size:14px; font-weight:bold; }
  .toolbar     { display:flex; gap:8px; padding:8px 12px; background:{源码工具栏色}; }
  .btn         { padding:6px 14px; background:{源码按钮色}; color:#fff;
                 border-radius:4px; font-size:13px; }
  .main        { padding:16px; min-height:560px; }
  .statusbar   { padding:6px 12px; font-size:12px; color:#666; border-top:1px solid #ddd; }
</style>
</head>
<body>
<div class="app-window">
  <div class="title-bar">{软件名} V{版本} — {界面名}</div>
  <div class="toolbar"><!-- 与源码一致的按钮 --></div>
  <div class="main"><!-- 与源码一致的表单/表格，填演示数据 --></div>
  <div class="statusbar">就绪</div>
</div>
</body>
</html>
```

要点：颜色、尺寸、布局取源码值；填入与正文一致的演示数据；文件名 `figure_N.html`。

### 3. HTML → PNG

```bash
chrome --headless --screenshot=figure_N.png --window-size=1400,900 --hide-scrollbars figure_N.html
# 或 Edge
msedge --headless --screenshot=figure_N.png --window-size=1400,900 figure_N.html
```

截图后目测一次：文字有没有被裁、滚动条有没有进画面。

### 4. 元素一致性校验表（内部核对，不进文档）

| 源代码行 | 源代码内容 | HTML 实现 | 一致 |
|---|---|---|---|
| main.py:15 | `title("XX系统 V2.0")` | `<title>` 与标题栏 | 是 |
| toolbar.py:42 | `Button(text="导出")` | `.btn` 文字「导出」 | 是 |

> 这张表只用于自检。写进交付文档会变成「附录表格」，违反 R8；要留痕就在附录写成清单：
> `- 图 3 病例列表：状态筛选、导出按钮（与源码一致）`。

## 三、源码与正文冲突时

优先级：**源码 GUI 定义 > 正文描述 > 模板默认值**。冲突时改正文与截图，不改源码描述，
并在附录清单里留一行说明改了哪处。
