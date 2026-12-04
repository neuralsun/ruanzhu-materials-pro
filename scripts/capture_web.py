#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把真实 Web 界面拍成软著说明书用的 figure_N.png。

驱动本机 Edge/Chrome（无头模式），打开 URL、按脚本点击/填表/等渲染，然后
用 CDP 的 Page.captureScreenshot 截当前视口。全程只用标准库，不需要
playwright / selenium（见同目录 _cdp.py 里手写的 WebSocket 客户端）。

--------------------------------------------------------------------------
命令行
--------------------------------------------------------------------------
只拍一张：

    python capture_web.py --url http://127.0.0.1:8000/ --out htmlfiles --shot 1

按脚本拍多张：

    python capture_web.py --url http://127.0.0.1:8000/login --out htmlfiles \\
        --size 1440x900 --steps steps.json

--------------------------------------------------------------------------
steps.json 结构
--------------------------------------------------------------------------
顶层是 {"steps": [ ... ]}（也接受裸数组）。按顺序执行，任何一步失败即整体
失败（非零退出，中文报错）。

每个动作是一个对象，必填 "action"，其余字段按动作取：

    {"steps": [
      {"action": "wait",     "ms": 800},
      {"action": "wait_for", "selector": "#list", "timeout_ms": 5000},
      {"action": "fill",     "selector": "#username", "value": "zhangsan"},
      {"action": "click",    "selector": "button.login"},
      {"action": "hover",    "selector": ".menu-item"},
      {"action": "scroll",   "selector": "#row-20"},
      {"action": "eval",     "js": "document.querySelector('#tab').click()"},
      {"action": "navigate", "url": "http://127.0.0.1:8000/list"},
      {"action": "shot",     "name": "登录与主界面", "wait_ms": 600}
    ]}

动作说明：
    wait      等固定毫秒。"ms" 必填。
    wait_for  等元素出现。"selector" 必填，"timeout_ms" 默认 10000。
    fill      给输入框/文本域/下拉框赋值。"selector"、"value" 必填。
              赋值走原生 value setter 并派发 input/change 事件，兼容 Vue/React 双向绑定。
    click     点击元素。"selector" 必填。用 JS 的 el.click()，会先 scrollIntoView。
    hover     派发 mouseover/mouseenter/mousemove。"selector" 必填。
    scroll    把元素滚到视口中间。"selector" 必填。
    eval      直接执行 JS。"js" 必填；有返回值时原样打印（调试用）。
    navigate  跳到新 URL，等 readyState 完成后再等 --settle 毫秒。"url" 必填。
    shot      截一张图，文件名 figure_<N>.png，N 从 1 自增、不跳号。
              "name" 必填（进图文对应表），"wait_ms" 可选（截图前再等一会儿）。

--------------------------------------------------------------------------
输出
--------------------------------------------------------------------------
每个 shot 打印一行（供后续生成 1.4 图文对应表）：

    figure_1.png  登录与主界面

最后打印一行汇总（文件名、像素尺寸、标题），失败时把中文原因写到 stderr，
退出码非 0。

--------------------------------------------------------------------------
参数
--------------------------------------------------------------------------
--url        起始 URL（必填）
--out        输出目录，默认 htmlfiles
--size       视口尺寸 WxH，默认 1440x900（deviceScaleFactor=1，保证 PNG 就是 WxH）
--steps      动作脚本 JSON 路径
--shot N     只拍一张，编号 N（忽略 --steps）
--name       配合 --shot / 单张模式使用的图名，默认「首页」
--start-index  图号起点，默认 1（追加到已有图集时用，例如 --start-index 9）
--settle     页面加载完成后再等多少毫秒，默认 800
--timeout    单次 CDP 调用超时秒数，默认 30
--browser    浏览器可执行文件路径，默认自动找 Edge/Chrome
--show       开可见窗口（排查登录、验证码、需要人工介入时用）
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _cdp import Browser, CDPError, setup_stdio  # noqa: E402

FIGURE_NAME = "figure_%d.png"
SIZE_RE = re.compile(r"^\s*(\d{2,5})\s*[xX×*]\s*(\d{2,5})\s*$")


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
def parse_size(text: str) -> Tuple[int, int]:
    """解析 '1440x900' → (1440, 900)。"""
    m = SIZE_RE.match(text or "")
    if not m:
        raise CDPError("--size 格式不对，要写成 1440x900 这种（收到：%r）" % text)
    w, h = int(m.group(1)), int(m.group(2))
    if w < 200 or h < 200:
        raise CDPError("--size 太小（%dx%d），至少 200x200" % (w, h))
    return w, h


def png_size(data: bytes) -> Tuple[int, int]:
    """从 PNG 字节里读宽高（IHDR），不依赖 Pillow。"""
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise CDPError("截图数据不是合法 PNG")
    w, h = struct.unpack(">II", data[16:24])
    return int(w), int(h)


def load_steps(path: Path) -> List[Dict[str, Any]]:
    """读 steps.json，返回动作列表；结构不对时给中文说明。"""
    if not path.is_file():
        raise CDPError("脚本文件不存在：%s" % path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise CDPError("脚本 JSON 解析失败（%s）：%s" % (path, exc)) from exc
    if isinstance(raw, dict):
        raw = raw.get("steps")
    if not isinstance(raw, list):
        raise CDPError('脚本格式不对：顶层应是 {"steps": [...]} 或数组')
    steps: List[Dict[str, Any]] = []
    for i, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise CDPError("脚本第 %d 个元素不是对象" % i)
        if not item.get("action"):
            raise CDPError('脚本第 %d 个元素缺少 "action" 字段' % i)
        steps.append(item)
    if not steps:
        raise CDPError("脚本里没有任何动作")
    return steps


def _js_with_element(selector: str, body_lines: Sequence[str]) -> str:
    """生成「找元素 → 找不到就抛 ELEMENT_NOT_FOUND → 找到执行 body」的 JS。"""
    body = "\n".join("  " + ln for ln in body_lines)
    return (
        "(function(){\n"
        "  var sel = " + json.dumps(selector, ensure_ascii=False) + ";\n"
        "  var el = document.querySelector(sel);\n"
        "  if (!el) { throw new Error('ELEMENT_NOT_FOUND: ' + sel); }\n"
        "  try { el.scrollIntoView({block:'center', inline:'nearest'}); } catch (e) {}\n"
        + body + "\n"
        "  return 'ok';\n"
        "})()"
    )


# 填值：走原生 value setter + 派发 input/change，Vue/React 的 v-model 才能感知
FILL_BODY = (
    "if (el.focus) { el.focus(); }",
    "var v = %s;",
    "var tag = el.tagName;",
    "if (tag === 'INPUT' || tag === 'TEXTAREA') {",
    "  var proto = (tag === 'TEXTAREA') ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;",
    "  var desc = Object.getOwnPropertyDescriptor(proto, 'value');",
    "  if (desc && desc.set) { desc.set.call(el, v); } else { el.value = v; }",
    "} else if (tag === 'SELECT') {",
    "  el.value = v;",
    "} else if (el.isContentEditable) {",
    "  el.textContent = v;",
    "} else if ('value' in el) {",
    "  el.value = v;",
    "} else {",
    "  throw new Error('该元素不支持填值: ' + tag);",
    "}",
    "el.dispatchEvent(new Event('input', {bubbles:true}));",
    "el.dispatchEvent(new Event('change', {bubbles:true}));",
)

CLICK_BODY = (
    "if (el.focus) { el.focus(); }",
    "el.click();",
)

HOVER_BODY = (
    "['mouseover','mouseenter','mousemove'].forEach(function(t){",
    "  el.dispatchEvent(new MouseEvent(t, {bubbles:true, view:window}));",
    "});",
)

SCROLL_BODY = (
    "var r = el.getBoundingClientRect();",
    "window.scrollTo(0, Math.max(0, window.scrollY + r.top - (window.innerHeight - r.height) / 2));",
)


# --------------------------------------------------------------------------- #
# 执行器
# --------------------------------------------------------------------------- #
class Runner:
    """按 steps 驱动浏览器，并把 shot 落到 figure_N.png。"""

    def __init__(self, browser: Browser, out_dir: Path, start_index: int = 1) -> None:
        self.br = browser
        self.out_dir = out_dir
        self.next_index = max(1, int(start_index))
        self.records: List[Tuple[str, str, int, int]] = []  # (文件名, 图名, 宽, 高)

    # ---------- 元素操作 ----------
    def fill(self, selector: str, value: Any) -> None:
        body = list(FILL_BODY)
        body[1] = "var v = " + json.dumps("" if value is None else str(value), ensure_ascii=False) + ";"
        js = _js_with_element(selector, body)
        self._eval_js(js, selector)

    def click(self, selector: str) -> None:
        self._eval_js(_js_with_element(selector, CLICK_BODY), selector)

    def hover(self, selector: str) -> None:
        self._eval_js(_js_with_element(selector, HOVER_BODY), selector)

    def scroll(self, selector: str) -> None:
        self._eval_js(_js_with_element(selector, SCROLL_BODY), selector)

    def _eval_js(self, js: str, selector: str) -> None:
        try:
            self.br.evaluate(js)
        except CDPError as exc:
            msg = str(exc)
            if "ELEMENT_NOT_FOUND" in msg:
                raise CDPError(
                    "选择器找不到元素：%s（当前 URL：%s）" % (selector, self.br.url() or "未知")
                ) from exc
            raise CDPError(
                "操作元素失败：%s（当前 URL：%s）；原因：%s"
                % (selector, self.br.url() or "未知", msg)
            ) from exc

    # ---------- 截图 ----------
    def shot(self, name: str, wait_ms: int = 0) -> Path:
        if wait_ms > 0:
            time.sleep(wait_ms / 1000.0)
        png = self.br.screenshot()
        w, h = png_size(png)
        idx = self.next_index
        path = self.out_dir / (FIGURE_NAME % idx)
        if path.exists():
            path.unlink()  # 同号旧图先删，避免新旧混用
        path.write_bytes(png)
        self.next_index = idx + 1
        self.records.append((path.name, name, w, h))
        print("%s  %s" % (path.name, name))
        return path

    # ---------- 动作分发 ----------
    def run_steps(self, steps: Sequence[Dict[str, Any]], settle_ms: int) -> None:
        total = len(steps)
        for i, step in enumerate(steps, 1):
            action = str(step.get("action") or "").strip().lower()
            try:
                self._run_one(step, action, settle_ms)
            except CDPError as exc:
                raise CDPError("第 %d/%d 步（%s）失败：%s" % (i, total, action, exc)) from exc

    def _run_one(self, step: Dict[str, Any], action: str, settle_ms: int) -> None:
        if action == "wait":
            ms = int(step.get("ms", 0) or 0)
            if ms < 0:
                raise CDPError("wait 的 ms 不能是负数")
            time.sleep(ms / 1000.0)
        elif action == "wait_for":
            selector = self._need(step, "selector")
            timeout = float(step.get("timeout_ms", 10000) or 10000) / 1000.0
            self.br.wait_for_selector(selector, timeout=timeout)
        elif action == "fill":
            self.fill(self._need(step, "selector"), step.get("value", ""))
        elif action == "click":
            self.click(self._need(step, "selector"))
        elif action == "hover":
            self.hover(self._need(step, "selector"))
        elif action == "scroll":
            self.scroll(self._need(step, "selector"))
        elif action == "eval":
            js = self._need(step, "js")
            value = self.br.evaluate(js)
            if value is not None:
                print("eval → %s" % json.dumps(value, ensure_ascii=False))
        elif action == "navigate":
            url = self._need(step, "url")
            self.br.navigate(url)
            if settle_ms > 0:
                time.sleep(settle_ms / 1000.0)
        elif action == "shot":
            name = str(step.get("name") or "").strip()
            if not name:
                name = "图 %d" % self.next_index
            self.shot(name, int(step.get("wait_ms", 0) or 0))
        else:
            raise CDPError(
                "未知动作 %r；可用：wait / wait_for / fill / click / hover / scroll / "
                "eval / navigate / shot" % action
            )

    @staticmethod
    def _need(step: Dict[str, Any], key: str) -> str:
        value = step.get(key)
        if value is None or str(value) == "":
            raise CDPError("动作 %s 缺少 %r 字段" % (step.get("action"), key))
        return str(value)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="capture_web.py",
        description="用真实浏览器截 Web 界面图（只依赖标准库）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python capture_web.py --url http://127.0.0.1:8000/ --shot 1\n"
            "  python capture_web.py --url http://127.0.0.1:8000/login --steps steps.json\n"
            "  python capture_web.py --url http://127.0.0.1:8000/ --steps s.json --start-index 9\n"
        ),
    )
    ap.add_argument("--url", required=True, help="起始 URL")
    ap.add_argument("--out", default="htmlfiles", help="输出目录，默认 htmlfiles")
    ap.add_argument("--size", default="1440x900", help="视口尺寸 WxH，默认 1440x900")
    ap.add_argument("--steps", default=None, help="动作脚本 JSON 路径")
    ap.add_argument("--shot", type=int, default=None, metavar="N", help="只拍一张，编号 N")
    ap.add_argument("--name", default="首页", help="单张模式下的图名，默认「首页」")
    ap.add_argument("--start-index", type=int, default=1, help="图号起点，默认 1")
    ap.add_argument("--settle", type=int, default=800, help="加载完再等多少毫秒，默认 800")
    ap.add_argument("--timeout", type=float, default=30.0, help="单次 CDP 调用超时秒数，默认 30")
    ap.add_argument("--browser", default=None, help="浏览器可执行文件路径，默认自动查找")
    ap.add_argument("--show", action="store_true", help="开可见窗口（调试用）")
    ap.add_argument("--keep-profile", action="store_true", help="保留临时浏览器 profile（排错用）")
    return ap


def run(args: argparse.Namespace) -> int:
    width, height = parse_size(args.size)
    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    steps: Optional[List[Dict[str, Any]]] = None
    if args.shot is None and args.steps:
        steps = load_steps(Path(args.steps).expanduser())

    if args.shot is not None and args.shot < 1:
        raise CDPError("--shot 必须是 ≥1 的整数")
    start_index = args.shot if args.shot is not None else max(1, args.start_index)

    browser = Browser(
        exe=args.browser,
        size=(width, height),
        timeout=args.timeout,
        headless=not args.show,
    )
    try:
        browser.start()
        runner = Runner(browser, out_dir, start_index=start_index)
        browser.navigate(args.url)
        if args.settle > 0:
            time.sleep(args.settle / 1000.0)

        if steps is None:
            # 单张模式：--shot N 或什么都不给（用 --name）
            runner.shot(args.name, wait_ms=0)
        else:
            runner.run_steps(steps, settle_ms=max(0, args.settle))
    finally:
        if args.keep_profile and browser.profile_dir is not None:
            print("临时 profile 保留在：%s" % browser.profile_dir)
            keep = browser.profile_dir
            browser.profile_dir = None  # 阻止 close() 删掉
            browser.close()
            print("（调试完请手动删除上面这个目录）")
        else:
            browser.close()

    if not runner.records:
        print("没有生成任何截图（脚本里没有 shot 动作）", file=sys.stderr)
        return 1

    verify = [p for p in out_dir.glob("figure_*.png")]
    print("-" * 46)
    print(
        "完成：%d 张 → %s"
        % (len(runner.records), out_dir.resolve())
    )
    for fname, name, w, h in runner.records:
        print("  %s  %dx%d  %s" % (fname, w, h, name))
    print("目录内 figure_*.png 共 %d 个" % len(verify))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    setup_stdio()
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except KeyboardInterrupt:
        print("已中断（Ctrl+C）", file=sys.stderr)
        return 130
    except CDPError as exc:
        print("错误：%s" % exc, file=sys.stderr)
        return 1
    except OSError as exc:
        print("错误：文件或进程操作失败：%s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
