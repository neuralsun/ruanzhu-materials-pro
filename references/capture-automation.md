# 界面自动截图：桌面与 Web 都抓真图

[`real-screenshot.md`](real-screenshot.md) 讲的是「真实截图优先、HTML 还原兜底」。这份文件只管一件事：
**怎么让脚本把真实界面自动拍成 `figure_N.png`，而不是人肉一张张按。**

| 软件形态 | 用什么 | 依赖 |
|---|---|---|
| 桌面程序（tkinter / PyQt / PySide / WinForms / WPF / Electron 桌面壳） | `scripts/capture_gui.py` | Pillow |
| Web 系统（浏览器里跑，有 URL） | `scripts/capture_web.py` + `scripts/_cdp.py` | 只用标准库 |
| 界面跑不起来（历史版本、未实现模块） | `real-screenshot.md` 的 HTML 高保真还原兜底 | — |
| 需要真机验证码、短信、扫码、U 盾、指纹 | 脚本到这一步就停，人工补拍 | — |

两套脚本的动作词一样（`wait` / `click` / `shot` / `wait_for` …），定位方式不同：

- **桌面**：`click` 用 `xy`，坐标是**截图图片上的像素**，脚本自动换算成屏幕物理坐标。
- **Web**：`click` 用 `selector`，CSS 选择器；`fill` 会走原生 value setter 并派发 `input/change`，Vue/React 双向绑定也能填进去。

三条硬规矩（与 `real-screenshot.md` 一致，不能松）：

1. 截出来的必须是**真实运行**的界面，不注入假数据、不改页面内容骗镜头（填演示数据是填真实表单，不算作弊）。
2. 同一批图**同一次会话**拍完，避免主题、字体、缩放跳变（桌面用 `--resize` 固定窗口尺寸）。
3. 一张图只讲一个业务时刻：登录态、列表有数据态、操作成功态。

---

## 零、桌面程序：capture_gui.py

Win32 `PrintWindow` + Pillow，**不依赖 pywinauto / uiautomation**，因此不受控件框架限制：
tkinter、PyQt、PySide、WinForms、WPF、Electron 桌面壳都走同一条路。

```bash
# 1. 找窗口（按标题子串过滤）
python scripts/capture_gui.py --list --filter 库存

# 2. 只拍一张
python scripts/capture_gui.py --title "智能仓储管理系统" --out htmlfiles --name 主界面

# 3. 统一尺寸 + 按流程逐屏截图（最常用）
python scripts/capture_gui.py --title "智能仓储管理系统" --resize 1360x820 \
       --out htmlfiles --steps gui_steps.json
```

### steps.json（桌面版）

```json
{"steps": [
  {"action": "focus"},
  {"action": "wait", "ms": 500},
  {"action": "shot", "name": "登录与主界面"},
  {"action": "click", "xy": [186, 105]},
  {"action": "type", "text": "RK20261204001"},
  {"action": "key", "combo": "enter"},
  {"action": "wait", "ms": 600},
  {"action": "shot", "name": "出库登记"}
]}
```

| 动作 | 字段 | 说明 |
|---|---|---|
| `focus` | — | 把目标窗口提到前台（`ShowWindow(SW_RESTORE)` + `SetForegroundWindow`） |
| `wait` | `ms` | 固定等待 |
| `shot` | `name`、可选 `after_ms` | 截一张，落 `figure_<N>.png`，N 自动续号，打印图名 |
| `click` / `doubleclick` | `xy` | 图片像素坐标；`xy` 写截图上的位置即可 |
| `move` | `xy` | 只移动鼠标（触发 hover/悬浮提示） |
| `type` | `text` | 逐字符 Unicode 输入，中文可直接打 |
| `key` | `combo` | `enter` / `tab` / `esc` / `space` / `backspace` / `delete` / 方向键 / `ctrl+a` / `ctrl+v` |

### 坐标怎么定

先跑一次单张截图，打开 `figure_1.png` 用画图/截图工具读出按钮中心的像素坐标，直接写进 `xy`。
不需要换算，脚本内部按 `win.scale`（图片像素 → 屏幕物理像素）自动乘回去。

### 三个必须知道的细节

1. **DPI**：脚本自己置为 per-monitor DPI aware。若目标程序是非 DPI 感知的，`PrintWindow` 会在右侧/下方留纯黑边，
   脚本自动裁掉（`_trim_dark_border`，只动右、下两边，绝不裁标题栏）。
2. **黑屏兜底**：`PrintWindow` 返回全黑时自动退回屏幕拷贝（`BitBlt`），所以后台窗口、最小化还原后都能截。
3. **标题栏必须留着**：软著要看到软件名与版本。除非有特别要求，不要加 `--cropped`。

### 桌面侧常见坑

| 现象 | 原因 | 处理 |
|---|---|---|
| 截图右侧/下方一片纯黑 | 目标程序非 DPI 感知，渲染尺寸 < 物理尺寸 | 已自动裁黑边；仍异常则 `--resize 1360x820` 固定窗口 |
| 点击点不中 | 手写坐标是按屏幕算的 | 一律用 `figure_N.png` 上的像素坐标 |
| 多张图尺寸不一致 | 中途换了窗口大小 | 全程 `--resize` 同一尺寸，一次跑完 |
| 全黑/全白 | 窗口被遮挡且程序不支持 `PrintWindow` | 先 `focus`，再 `shot`；必要时把窗口移到主屏 |
| 中文打不进输入框 | 输入法拦截 | `type` 走 `KEYEVENTF_UNICODE` 直接送字符，一般可用；被拦截时改用 `key` 粘贴 |
| 弹窗没被拍到 | 弹窗是新窗口 | 用 `--list` 找到弹窗标题，单独 `--title` 拍一张再命名 |

---

## 一、Web：什么时候用这套

| 软件形态 | 用什么 |
|---|---|
| Web 系统（浏览器里跑，有 URL） | **本文一~九节**，自动驱动 Edge 截图 |
| 界面跑不起来（历史版本、未实现模块） | `real-screenshot.md` 的 HTML 高保真还原兜底 |
| 需要真机验证码、短信、扫码、U 盾、指纹 | 人工截图，自动截图到这一步就停 |

判断标准很简单：**`http://` 或 `https://` 打不开就不用这套。** 本工具只认 URL，不认窗口标题栏，也不碰桌面。

三条硬规矩（与 `real-screenshot.md` 一致，不能松）：

1. 截出来的必须是**真实运行**的界面，不注入假数据、不改页面内容骗镜头（填演示数据是填真实表单，不算作弊）。
2. 同一批图**同一次会话**拍完，避免主题、字体、缩放跳变。
3. 一张图只讲一个业务时刻：登录态、列表有数据态、操作成功态。

---

## 二、前置条件

- Python 3.9+（实测 3.12），**不需要 pip 装任何东西**：WebSocket 客户端是手写的（`_cdp.py`），Pillow 也不用。
- 本机有 Edge（Windows 自带）或 Chrome。默认路径：
  `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`，
  找不到时用 `--browser` 指定，或设环境变量 `CAPTURE_WEB_BROWSER`。
- 被测系统能被这台机器访问（本地 `127.0.0.1:8000`、内网、公网都行）。
- 建议先让系统带着**已造好的演示数据**跑起来，再开始拍。

工具做的事：拉起 `--headless=new` 的 Edge → 读 `DevToolsActivePort` 拿调试端口 →
`/json/list` 找 page target → 手写 RFC6455 WebSocket 跑 CDP → `Page.captureScreenshot` 存 PNG →
结束 terminate 浏览器并删临时 profile。

---

## 三、完整命令

在 `scripts/` 目录下执行（用系统 Python 也行，零依赖所以无所谓）。

### 1. 只拍一张

```bash
python capture_web.py --url http://127.0.0.1:8000/ --out htmlfiles --shot 1
```

产出 `htmlfiles/figure_1.png`，尺寸 = `--size`（默认 1440x900），并打印：

```
figure_1.png  首页
```

### 2. 按脚本拍多张（最常用）

```bash
python capture_web.py \
  --url http://127.0.0.1:8000/login \
  --out htmlfiles \
  --size 1440x900 \
  --steps steps.json
```

输出（每行进 1.4 图文对应表）：

```
figure_1.png  登录与主界面
figure_2.png  库存列表
----------------------------------------------
完成：2 张 → D:\项目\htmlfiles
  figure_1.png  1440x900  登录与主界面
  figure_2.png  1440x900  库存列表
目录内 figure_*.png 共 2 个
```

### 3. 追加到已有图集（图号往后接）

```bash
python capture_web.py --url http://127.0.0.1:8000/report --steps reg.json \
  --out htmlfiles --start-index 9     # 生成 figure_9.png 起
```

### 4. 调试：开可见窗口，人工登录后继续

```bash
python capture_web.py --url http://127.0.0.1:8000/login --steps s.json --show --keep-profile
```

`--show` 去掉无头模式，能看见浏览器、能手动过验证码；`--keep-profile` 保留临时 profile 目录便于排错
（用完自己删，路径会打印出来）。

### 全部参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--url` | 必填 | 起始 URL |
| `--out` | `htmlfiles` | 输出目录，不存在自动创建 |
| `--size` | `1440x900` | 视口尺寸 `WxH`，截图 PNG 就是这么大（deviceScaleFactor=1） |
| `--steps` | 无 | 动作脚本 JSON；给了就按脚本跑 |
| `--shot N` | 无 | 只拍一张，编号 N（忽略 `--steps`） |
| `--name` | `首页` | 单张模式的图名 |
| `--start-index` | `1` | 图号起点 |
| `--settle` | `800` | 页面加载完成后再等毫秒数 |
| `--timeout` | `30` | 单次 CDP 调用超时秒数 |
| `--browser` | 自动 | 浏览器可执行文件 |
| `--show` | 关 | 开可见窗口（调试） |
| `--keep-profile` | 关 | 保留临时 profile |

退出码：`0` 成功；`1` 失败（中文原因写 stderr）；`130` Ctrl+C。

---

## 四、steps.json 怎么写

顶层是 `{"steps": [ ... ]}`（裸数组也认），按顺序执行，**任何一步失败整体失败**，不会偷偷跳过。

```json
{"steps": [
  {"action": "wait", "ms": 800},
  {"action": "fill", "selector": "#username", "value": "zhangsan"},
  {"action": "click", "selector": "button.login"},
  {"action": "shot", "name": "登录与主界面", "wait_ms": 600},
  {"action": "eval", "js": "document.querySelector('#tab').click()"},
  {"action": "shot", "name": "库存列表"}
]}
```

### 动作表

| action | 必填字段 | 可选 | 说明 |
|---|---|---|---|
| `wait` | `ms` | — | 死等毫秒，等动画/接口 |
| `wait_for` | `selector` | `timeout_ms`(10000) | 等元素出现，懒加载必备 |
| `fill` | `selector`、`value` | — | 写值并派发 `input`/`change`，Vue/React 双向绑定能感知 |
| `click` | `selector` | — | 先 `scrollIntoView` 再 `el.click()` |
| `hover` | `selector` | — | 派发 mouseover/mouseenter/mousemove，展开悬浮菜单 |
| `scroll` | `selector` | — | 把元素滚到视口中间 |
| `eval` | `js` | — | 执行任意 JS；有返回值会打印（`eval → ...`） |
| `navigate` | `url` | — | 跳新 URL，等加载完成 + `--settle` |
| `shot` | `name` | `wait_ms` | 截图，写 `figure_N.png`，N 从 1 递增不跳号 |

### 写脚本的几条经验

1. **`selector` 是 CSS 选择器**，不是 XPath。`#id` > `[data-testid]` > `.class` > 长路径；
   优先用稳定的语义选择器，别用 `div:nth-child(3)`（改一次布局就废）。
2. **每个 `shot` 前留 `wait_ms`**（300–800ms），否则容易拍到骨架屏或过渡动画的中间帧。
3. **别拍重复画面**：软著是「功能证据」，同一屏拍两次没意义；一个功能时刻一张。
4. `name` 写**界面名 + 状态**，例如「库存列表（含预警行）」「新增物料-填写完成」，
   后面写正文和图文对应表直接用这一串，不用再回头猜。
5. 能用 `click` 就别用 `eval`。`eval` 是逃生门，不是常规武器——但复杂交互（拖拽后重排、
   富文本输入、坐标点击）只能靠它。

---

## 五、演示数据怎么造

数据假不假，一眼就看出来。软著审查和用户看说明书时，「test / 123 / aaa」是最刺眼的东西。

### 1. 走真实入口，别改数据库

优先用系统自己的注册/新增功能造数：点「新增」→ 填表 → 保存。这样造出来的数据**业务上自洽**
（编号规则、状态流转、时间戳都对），也顺便验证了界面。

否则直接 CAMEL 改库，容易造出「已出库但库存没扣」这种一眼假的记录。

### 2. 数据要覆盖状态，不要全是绿色

一套能用的演示数据至少包含：**正常态 / 预警态 / 空列表 / 异常提示**。
参考口径（和 `real-screenshot.md` 一致）：

- 真实业务名词：物料名、客户名、单号、科室名；不要 `测试商品1`。
- 合理数量金额：`8,420 件` 比 `1 件` 可信；金额带小数位和币种。
- 至少一行非正常状态：`低于安全库存`、`待审核`、`已作废`。
- 空列表状态单独留一张图（表头 + 「暂无数据」），这是很常见的功能证据。

### 3. 隐私脱敏（必须做）

- 姓名用常见假名（张三/李四），不用真实员工姓名。
- 手机号用 `138****0000` 段；身份证、银行卡一律不留真值。
- 内网 IP、域名、Token、密钥不要进画面（地址栏也裁掉，见下）。
- 客户名用「华东仓储中心」这类行业通用名，不用真实企业全称。

### 4. 一次拍完

同一批图连着拍完：主题、字体渲染、缩放不会跳。中途改窗口大小会前后不一致。

---

## 六、常见坑（按踩坑频率排序）

### 1. 登录态

- **症状**：`--url` 直接打内页，被踢回登录页，截到的是登录页。
- **对策 A（推荐）**：`--url` 就从登录页开始，steps 里 fill + click 登进去，图 1 就是登录界面，图 2 起是内页。
- **对策 B**：先 `--show` 手动登录再跑命令——**这个做法无效**。本工具每次运行都用全新的临时
  profile（退出即删），没有跨次登录态。要手动登录只能同一趟里拍完，或者干脆人工截图。
- **对策 C**：让后端开一个演示用的免登录入口 / 预置 token，URL 里带 `?token=...`（仅限本地演示环境）。
- **对策 D**：`eval` 里直接写 `localStorage.setItem('token','...')` 再 `navigate`，
  适合前后端分离、token 存 localStorage 的系统。

**注意**：本工具的 profile 是临时目录，关闭即删；不要指望它记住 cookie 跨次运行。

### 2. 懒加载 / 异步渲染

- `--settle 800` 只管页面加载完之后的固定等待，管不住「滚到底才开始请求」的列表。
- 用 `{"action":"wait_for","selector":"#row-20","timeout_ms":8000}` 等具体元素，
  再 `{"action":"scroll","selector":"#row-20"}` 让它进视口，最后 `shot`。
- 表格滚到底才渲染的：先 `eval` 里连续 `window.scrollTo` 几轮，或直接 `wait_for` 目标行。
- 接口慢的：把 `--timeout` 提到 60，并在 shot 前加 `wait_ms: 1500`。

### 3. iframe

- **本工具的 `selector` 只在主文档里找**，找不进 iframe。iframe 里的元素用 `eval` 穿透：
  ```json
  {"action": "eval", "js": "document.querySelector('#mainFrame').contentWindow.document.querySelector('#ok').click()"}
  ```
  同源 iframe 可以这样直达；跨域 iframe 浏览器会拦，只能人工截图。
- 整页都在 iframe 里的老系统：确认主文档有没有加载遮罩，`shot` 前多等一会儿。

### 4. 弹窗 / 遮罩

- `alert` / `confirm` / `prompt`：工具**自动点确定**（监听 `Page.javascriptDialogOpening` 并 accept），
  所以不会卡死。要拍「确认框」本身：浏览器原生对话框**截不到**（它不在页面渲染层），这类图必须人工拍。
- 页面内的自定义弹层（`div.modal`）：正常渲染，`shot` 能拍到；只要 `wait_ms` 等它动画结束。
- 操作引导层、Cookie 同意条、更新提示：`shot` 前用 `click` 关掉，否则遮挡内容还显得不专业。
- toast 提示只显示 2 秒：趁它在，`{"action":"shot","wait_ms":200}`，或者加长前端 toast 时长再拍。

### 5. 字体缺字（豆腐块）

- 症状：中文变方框，或数字变斜体怪字。多出现在容器/精简版 Windows 镜像。
- 对策：机器上装好中文字体（微软雅黑、宋体）；`--lang=zh-CN` 已默认带上；
  字体加载慢的加 `wait_ms` 或 `wait_for` 一个文字节点。
- 图标字体（iconfont / FontAwesome）在国内 CDN 挂了会显示空白方块：先确认图标能正常显示再拍。

### 6. 尺寸、缩放、滚动条

- `--force-device-scale-factor=1` + `Emulation.setDeviceMetricsOverride` 双保险，
  PNG 一定等于 `--size`（默认 1440x900）。系统缩放 125% 也不会让图变模糊或被裁。
- `--hide-scrollbars` 默认开启：滚动条不进画面，看起来像软件窗口而不是网页。
- 内容比视口高的页面：`captureBeyondViewport=false`，**只拍视口内**。
  需要长图请分屏拍多张，别拼一张巨图（软著图要能看清字）。

### 7. 抓不到真实 URL / 页面空白

- 页面正常但图是白屏：多半是 `--settle` 太短或首屏要登录；先加 `--show` 亲眼看一下。
- `错误：打开页面失败：net::ERR_CONNECTION_REFUSED`：服务没起 / 端口写错——工具会明确失败，
  不会给你一张「无法访问此网站」的假图（这一点是故意做的）。

### 8. 拍到的内容「一半英文一半中文」

无头浏览器默认 UA 和真实浏览器略有差异，个别系统按 UA 或 `Accept-Language` 切语言。
`--lang=zh-CN` 已经设了；还是串语言就让前端按显式参数出中文（`?lang=zh-CN`）。

---

## 七、和人工截图的分工边界

自动截图省掉的是「点、填、等、拍」的重复劳动，**不是判断力**。下面这些必须人工：

| 场景 | 为什么自动不行 |
|---|---|
| 原生对话框（打印框、文件选择、系统授权） | 不在页面渲染树里，`Page.captureScreenshot` 拍不到 |
| 真机验证码 / 短信 / 扫码 / U 盾 / 指纹 | 需要人或硬件介入 |
| 桌面客户端、多窗口、任务栏联动 | 本工具只驱动浏览器页面 |
| 桌面分屏对比、拖拽到外部程序 | 涉及操作系统层交互 |
| **最终选图与构图审查** | 自动图可能拍到过渡动画、偶发空白、错位；必须逐张过目 |
| 敏感信息遮挡 | 审查是判断，不是规则，必须人看 |
| 与正文的图文对应 | 「这张图证明了哪个功能」只有写材料的人知道 |

还有两条容易被忽略的：

1. **一张图一个时刻**。自动脚本很容易连拍出一堆近似的图（同一屏不同滚动位置），
   这类图进说明书等于凑数，要人工删。
2. **自动不等于可以不复核**。`check_manual.py` 只校验图号连续、引用与文件一致；
   「这张图是不是真的对应这一节」机器判不了。

---

## 八、和现有脚本的对接

1. 图统一落 `htmlfiles\figure_N.png`，N 从 1 连续——`capture_web.py` 默认就这样，
   多个 steps 文件续拍用 `--start-index`。
2. 每张图记一行元数据（`图号 | 界面 | 触发操作 | 数据状态`），
   直接从 stdout 的 `figure_N.png  图名` 抄，别手打。
3. 拍完跑一遍门禁：

   ```bash
   python check_manual.py 说明书.md --htmlfiles htmlfiles --min-figures 8
   ```

4. 1.4 图文对应表用图不用表（`references/manual-template.md` 的口径），
   图名与正文小节标题对齐，别一张图配三行说明。

---

## 九、排错速查

| 现象 | 先看这里 |
|---|---|
| `找不到 Edge/Chrome` | `--browser "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"` |
| `等待 DevToolsActivePort 超时` | 浏览器版本太老不支持 `--headless=new`；换 Chrome，或加 `--show` 试 |
| `CDP 调用超时` | 页面有死循环/阻塞请求；`--timeout` 调大，或 `--show` 观察 |
| `选择器找不到元素` | 报错里带 selector 和当前 URL；多半是没登录、选择器写错、iframes |
| `页面加载失败：浏览器停在了错误页` | 服务没起 / 端口占用 / 路径 404 |
| 图很糊 | 检查 Windows 缩放；工具已强制 dsf=1，仍糊就是页面用了位图 |
| 中文变方框 | 装中文字体；确认 `--lang=zh-CN` 生效 |
| 拍了但目录里没有图 | 看退出码；`shot` 动作是不是漏了，`--out` 是不是写到了别处 |
