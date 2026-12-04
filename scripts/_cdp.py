#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""极简 CDP（Chrome DevTools Protocol）客户端 —— 只用 Python 标准库。

为什么手写：软著材料要拍真实界面，需要驱动真实浏览器，但目标机器往往
装不了 pip 包（playwright / selenium / websocket-client 全都没有）。
这里从零实现三件事，加起来够用：

1. 用 subprocess 拉起 Edge/Chrome 无头模式，读 `DevToolsActivePort` 拿调试端口；
2. 用 urllib 请求 `/json/list`，拿 page target 的 webSocketDebuggerUrl；
3. 自己实现 RFC6455 WebSocket 客户端（握手 + 帧编解码），在上面跑 CDP 的
   JSON-RPC：`send(method, params)` 返回 `result`，id 严格匹配，超时抛错，
   服务端返回 error 时抛 CDPError。

作为库用：
    from _cdp import Browser
    with Browser(size=(1440, 900)) as br:
        br.navigate("http://127.0.0.1:8000/")
        print(br.evaluate("document.title"))
        open("shot.png", "wb").write(br.screenshot())

自检（不需要网络、不需要任何第三方包）：
    python _cdp.py

依赖：无（不 import Pillow，也不 import requests）。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

__all__ = ["CDPError", "WebSocket", "Browser", "find_browser"]

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"  # RFC6455 固定常量

# 候选浏览器路径：先 Edge（Windows 自带），再 Chrome，最后 PATH 查找
BROWSER_CANDIDATES: Tuple[str, ...] = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)


class CDPError(RuntimeError):
    """CDP 连接、协议或调用层面的错误（消息一律中文）。"""


def setup_stdio() -> None:
    """输出编码兜底。

    真实控制台（tty）保持系统编码（中文 Windows 是 GBK，显示正常）；
    输出被重定向/管道时切成 UTF-8，这样日志、CI、agent 抓取都不会乱码。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            if not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def _out(line: str) -> None:
    """打印一行，控制台编码不支持时降级为 utf-8 字节写出，避免中文报错崩掉。"""
    try:
        print(line)
    except UnicodeEncodeError:
        try:
            sys.stdout.buffer.write((line + "\n").encode("utf-8", "replace"))
            sys.stdout.flush()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# WebSocket（RFC6455 客户端，够用版）
# --------------------------------------------------------------------------- #
class WebSocket:
    """最小 WebSocket 客户端：文本帧、掩码、126/127 长度、ping/pong、分片、close。

    只支持 ws://（本机 DevTools 永远是 ws，不用 wss）。
    """

    def __init__(self, ws_url: str, timeout: float = 30.0) -> None:
        u = urlparse(ws_url)
        if u.scheme != "ws":
            raise CDPError("只支持 ws:// 地址，收到：%s" % ws_url)
        host = u.hostname or "127.0.0.1"
        port = u.port or 80
        path = u.path or "/"
        if u.query:
            path += "?" + u.query

        try:
            self._sock = socket.create_connection((host, port), timeout=timeout)
        except OSError as exc:
            raise CDPError("连接 DevTools 端口失败（%s:%s）：%s" % (host, port, exc)) from exc
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._sock.settimeout(timeout)
        self._buf = bytearray()
        self._frag = bytearray()
        self._frag_active = False
        self._closed = False
        self._handshake(host, port, path)

    # ---------------- 握手 ----------------
    def _handshake(self, host: str, port: int, path: str) -> None:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        # 故意不发 Origin 头：带了 Origin 时新版 Chromium 会校验
        # --remote-allow-origins，不发则直接放行，兼容性最好。
        req = (
            "GET " + path + " HTTP/1.1\r\n"
            "Host: " + host + ":" + str(port) + "\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            "Sec-WebSocket-Key: " + key + "\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        self._sock.sendall(req.encode("ascii"))

        deadline = time.monotonic() + 15.0
        while b"\r\n\r\n" not in self._buf:
            if time.monotonic() > deadline:
                raise CDPError("WebSocket 握手超时：没等到 HTTP 响应头")
            self._sock.settimeout(max(0.2, deadline - time.monotonic()))
            try:
                chunk = self._sock.recv(4096)
            except OSError as exc:
                raise CDPError("WebSocket 握手读取失败：%s" % exc) from exc
            if not chunk:
                raise CDPError("WebSocket 握手失败：连接被对端关闭")
            self._buf += chunk

        head, _, rest = bytes(self._buf).partition(b"\r\n\r\n")
        self._buf = bytearray(rest)
        lines = head.decode("latin-1").split("\r\n")
        status = lines[0] if lines else ""
        if " 101" not in status:
            raise CDPError("WebSocket 握手被拒绝：%s" % status)

        headers: Dict[str, str] = {}
        for ln in lines[1:]:
            if ":" in ln:
                k, v = ln.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        expect = base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii")).digest()).decode("ascii")
        got = headers.get("sec-websocket-accept", "")
        if got != expect:
            raise CDPError("WebSocket 握手校验失败：Sec-WebSocket-Accept 不匹配（%r）" % got)

    # ---------------- 帧编解码 ----------------
    def _send_frame(self, opcode: int, payload: bytes) -> None:
        """发送一帧。客户端帧必须掩码，长度按 7/16/64 位三档编码。"""
        if self._closed:
            raise CDPError("WebSocket 已关闭，无法发送")
        n = len(payload)
        header = bytearray()
        header.append(0x80 | (opcode & 0x0F))  # FIN=1
        mask = os.urandom(4)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack("!H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack("!Q", n)
        header += mask
        # 掩码：把 4 字节掩码铺到 payload 等长，整数异或一次搞定（比逐字节循环快）
        if n:
            key = (mask * ((n + 3) // 4))[:n]
            body = (int.from_bytes(payload, "big") ^ int.from_bytes(key, "big")).to_bytes(n, "big")
        else:
            body = b""
        try:
            self._sock.sendall(bytes(header) + body)
        except OSError as exc:
            raise CDPError("WebSocket 发送失败：%s" % exc) from exc

    def _read_n(self, n: int, deadline: float) -> bytes:
        while len(self._buf) < n:
            remain = deadline - time.monotonic()
            if remain <= 0:
                raise CDPError("WebSocket 读取超时（期望 %d 字节，已收 %d）" % (n, len(self._buf)))
            self._sock.settimeout(max(0.05, remain))
            try:
                chunk = self._sock.recv(262144)
            except socket.timeout as exc:
                raise CDPError("WebSocket 读取超时（socket timeout）") from exc
            except OSError as exc:
                raise CDPError("WebSocket 读取失败：%s" % exc) from exc
            if not chunk:
                raise CDPError("DevTools 连接已断开（websocket EOF）")
            self._buf += chunk
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _read_frame(self, deadline: float) -> Tuple[bool, int, bytes]:
        b1, b2 = self._read_n(2, deadline)
        fin = bool(b1 & 0x80)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", self._read_n(2, deadline))[0]
        elif n == 127:
            n = struct.unpack("!Q", self._read_n(8, deadline))[0]
        mask = self._read_n(4, deadline) if masked else b""
        data = self._read_n(n, deadline) if n else b""
        if mask and data:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        return fin, opcode, data

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def recv_text(self, deadline: float) -> str:
        """收一条完整文本消息；沿途自动回 pong、处理分片、close 抛错。"""
        while True:
            fin, opcode, data = self._read_frame(deadline)
            if opcode == 0x8:  # close
                self._closed = True
                try:
                    self._send_frame(0x8, b"")
                except CDPError:
                    pass
                raise CDPError("DevTools 主动关闭了 WebSocket 连接")
            if opcode == 0x9:  # ping -> pong
                self._send_frame(0xA, data)
                continue
            if opcode == 0xA:  # pong，忽略
                continue
            if opcode == 0x1 and fin:
                if not self._frag_active:
                    return data.decode("utf-8", "replace")
                self._frag += data
                self._frag_active = False
                msg = bytes(self._frag)
                self._frag = bytearray()
                return msg.decode("utf-8", "replace")
            if opcode == 0x1 and not fin:
                self._frag_active = True
                self._frag = bytearray(data)
                continue
            if opcode == 0x0:
                self._frag += data
                if fin:
                    self._frag_active = False
                    msg = bytes(self._frag)
                    self._frag = bytearray()
                    return msg.decode("utf-8", "replace")
                continue
            if opcode == 0x2:  # 二进制帧，CDP 不用，丢弃
                continue
            raise CDPError("WebSocket 收到未知 opcode：0x%X" % opcode)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._send_frame(0x8, b"\x03\xe8")
        except Exception:
            pass
        try:
            self._sock.close()
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# 工具函数
# --------------------------------------------------------------------------- #
def find_browser(explicit: Optional[str] = None) -> Path:
    """定位浏览器可执行文件：显式参数 > 环境变量 > 常见安装路径 > PATH。"""
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p
        raise CDPError("指定的浏览器不存在：%s" % p)
    env = os.environ.get("CAPTURE_WEB_BROWSER") or os.environ.get("CAPTURE_BROWSER")
    if env and Path(env).is_file():
        return Path(env)
    for cand in BROWSER_CANDIDATES:
        if Path(cand).is_file():
            return Path(cand)
    for name in ("msedge.exe", "chrome.exe", "chromium.exe"):
        found = shutil.which(name)
        if found:
            return Path(found)
    raise CDPError(
        "找不到 Edge/Chrome。请用 --browser 指定路径，或设置环境变量 CAPTURE_WEB_BROWSER。"
    )


def _http_json(port: int, path: str, timeout: float = 5.0, method: str = "GET") -> Any:
    """请求 DevTools 的 http 端点（/json/list、/json/new）。显式绕过系统代理。"""
    url = "http://127.0.0.1:%d%s" % (port, path)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, method=method)
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read()
    if not raw:
        return None
    return json.loads(raw.decode("utf-8", "replace"))


def _force_rmtree(path: Path, attempts: int = 10) -> bool:
    """Windows 上浏览器退出后文件可能短暂被占用，删不掉就重试 + 去掉只读位。"""
    for _ in range(attempts):
        if not path.exists():
            return True
        for root, dirs, files in os.walk(path):
            for name in list(files) + list(dirs):
                try:
                    os.chmod(os.path.join(root, name), 0o700)
                except OSError:
                    pass
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return True
        time.sleep(0.2)
    return not path.exists()


# --------------------------------------------------------------------------- #
# Browser：拉起浏览器 + CDP 会话
# --------------------------------------------------------------------------- #
class Browser:
    """一个无头（或可见）浏览器会话，暴露 send / evaluate / navigate / screenshot。

    参数：
        exe      : 浏览器可执行文件路径，None 则自动找
        size     : (宽, 高)，同时用于 --window-size 与 deviceMetricsOverride
        timeout  : 单次 CDP 调用默认超时（秒）
        headless : True 走 --headless=new；False 开可见窗口（调试登录用）
        extra_args: 追加给浏览器的命令行参数
    """

    def __init__(
        self,
        exe: Optional[str] = None,
        size: Tuple[int, int] = (1440, 900),
        timeout: float = 30.0,
        headless: bool = True,
        extra_args: Sequence[str] = (),
    ) -> None:
        self.exe = find_browser(exe)
        self.size = (int(size[0]), int(size[1]))
        self.timeout = float(timeout)
        self.headless = headless
        self.extra_args = list(extra_args)
        self.profile_dir: Optional[Path] = None
        self._proc: Optional[subprocess.Popen] = None
        self._log_path: Optional[Path] = None
        self.ws: Optional[WebSocket] = None
        self._next_id = 0
        self._ignored: set = set()
        self._events: Dict[str, List[Dict[str, Any]]] = {}
        self.port: Optional[int] = None
        self.target_id: Optional[str] = None

    # ---------------- 生命周期 ----------------
    def __enter__(self) -> "Browser":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def start(self) -> "Browser":
        self._launch()
        assert self.port is not None
        ws_url = self._pick_page_target(self.port)
        self.ws = WebSocket(ws_url, timeout=self.timeout)
        # 开 Page 域：既为截图，也为接收 javascriptDialogOpening 事件（模态框会自动吞掉）
        self.send("Page.enable")
        self.set_viewport(*self.size)
        return self

    def _launch(self) -> None:
        self.profile_dir = Path(tempfile.mkdtemp(prefix="capture_web_profile_"))
        self._log_path = self.profile_dir / "_launcher.log"
        w, h = self.size
        args: List[str] = [
            str(self.exe),
            "--remote-debugging-port=0",
            "--user-data-dir=%s" % self.profile_dir,
            "--window-size=%d,%d" % (w, h),
            "--force-device-scale-factor=1",  # 避免 Windows 125% 缩放下截图发虚/尺寸漂移
            "--hide-scrollbars",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-sync",
            "--disable-notifications",
            "--mute-audio",
            "--lang=zh-CN",
            "--remote-allow-origins=*",
            "about:blank",
        ]
        if self.headless:
            args.insert(1, "--headless=new")
            args.insert(2, "--disable-gpu")
        args.extend(self.extra_args)

        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            log_fh = open(self._log_path, "w", encoding="utf-8", errors="replace")
            self._proc = subprocess.Popen(
                args,
                stdout=log_fh,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise CDPError("启动浏览器失败：%s（%s）" % (self.exe, exc)) from exc

        port = self._wait_devtools_port()
        self.port = port

    def _wait_devtools_port(self, timeout: float = 30.0) -> int:
        assert self.profile_dir is not None
        port_file = self.profile_dir / "DevToolsActivePort"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._proc is not None and self._proc.poll() is not None:
                log = ""
                if self._log_path and self._log_path.is_file():
                    log = self._log_path.read_text(encoding="utf-8", errors="replace")[-800:]
                raise CDPError(
                    "浏览器进程异常退出（退出码 %s）。日志尾部：\n%s"
                    % (self._proc.returncode, log.strip())
                )
            if port_file.is_file():
                try:
                    text = port_file.read_text(encoding="utf-8", errors="replace").strip()
                except OSError:
                    text = ""
                first = text.splitlines()[0].strip() if text else ""
                if first.isdigit():
                    return int(first)
            time.sleep(0.05)
        raise CDPError(
            "等待 DevToolsActivePort 超时（%.0f 秒）。浏览器可能没有以无头模式启动。" % timeout
        )

    def _pick_page_target(self, port: int) -> str:
        """从 /json/list 里挑一个 page target，返回它的 webSocketDebuggerUrl。"""
        deadline = time.monotonic() + 20.0
        last_err = ""
        while time.monotonic() < deadline:
            try:
                targets = _http_json(port, "/json/list") or []
            except Exception as exc:  # 端口刚开，HTTP 可能还没起来
                last_err = str(exc)
                targets = []
                time.sleep(0.1)
                continue
            pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
            if pages:
                tgt = pages[0]
                self.target_id = tgt.get("id")
                return str(tgt["webSocketDebuggerUrl"])
            # 没有 page target：主动新建一个（新版 Chromium 要求 PUT）
            try:
                _http_json(port, "/json/new?about:blank", method="PUT")
            except Exception as exc:
                last_err = str(exc)
            time.sleep(0.15)
        raise CDPError("找不到可用的页面 target（/json/list 为空）。%s" % last_err)

    def close(self) -> None:
        """关 WebSocket、终止浏览器进程、删临时 profile（尽力而为，不抛错）。"""
        try:
            if self.ws is not None:
                self.ws.close()
        except Exception:
            pass
        self.ws = None
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                try:
                    self._proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        self._proc = None
        if self.profile_dir is not None:
            _force_rmtree(self.profile_dir)
            self.profile_dir = None

    # ---------------- CDP 调用 ----------------
    def send(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """发一条 CDP 命令并等它的 result。id 严格匹配；服务端 error 抛 CDPError。"""
        if self.ws is None:
            raise CDPError("浏览器会话未启动，请先调用 start() 或用 with 语句")
        budget = float(timeout if timeout is not None else self.timeout)
        deadline = time.monotonic() + budget
        self._next_id += 1
        mid = self._next_id
        payload = json.dumps(
            {"id": mid, "method": method, "params": params or {}},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        self.ws.send_text(payload)

        while True:
            remain = deadline - time.monotonic()
            if remain <= 0:
                raise CDPError("CDP 调用超时（%s，%.0f 秒）" % (method, budget))
            text = self.ws.recv_text(deadline)
            try:
                msg = json.loads(text)
            except ValueError:
                continue
            if "id" not in msg:  # 事件
                self._on_event(msg)
                continue
            if msg["id"] in self._ignored:  # 我们自己发的、不等结果的命令
                self._ignored.discard(msg["id"])
                continue
            if msg["id"] != mid:  # 不该出现；丢弃继续等
                continue
            if "error" in msg:
                err = msg["error"] or {}
                raise CDPError(
                    "CDP 调用 %s 失败：%s（code=%s）"
                    % (method, err.get("message", "未知错误"), err.get("code"))
                )
            result = msg.get("result")
            return result if isinstance(result, dict) else {}

    # 语义化别名：send 就是 call
    call = send

    def _fire_and_forget(self, method: str, params: Optional[Dict[str, Any]] = None) -> None:
        """发一条不等结果的命令（用于自动处理模态框，避免死等）。"""
        if self.ws is None:
            return
        self._next_id += 1
        mid = self._next_id
        self._ignored.add(mid)
        try:
            self.ws.send_text(
                json.dumps(
                    {"id": mid, "method": method, "params": params or {}},
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            )
        except CDPError:
            pass

    def _on_event(self, msg: Dict[str, Any]) -> None:
        method = msg.get("method") or ""
        params = msg.get("params") or {}
        bucket = self._events.setdefault(method, [])
        bucket.append(params)
        if len(bucket) > 40:
            del bucket[:-40]
        # JS 模态框（alert/confirm/prompt）会阻塞页面渲染与求值，遇见就自动确认掉
        if method == "Page.javascriptDialogOpening":
            self._fire_and_forget("Page.handleJavaScriptDialog", {"accept": True})

    def events(self, method: str) -> List[Dict[str, Any]]:
        """取某类已收到的事件参数列表（调试用）。"""
        return list(self._events.get(method, []))

    # ---------------- 常用封装 ----------------
    def set_viewport(self, width: int, height: int, scale: float = 1.0) -> None:
        """固定视口尺寸。截图能不能稳定出 1440x900 全靠这个 override。"""
        self.size = (int(width), int(height))
        self.send(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": int(width),
                "height": int(height),
                "deviceScaleFactor": float(scale),
                "mobile": False,
                "screenWidth": int(width),
                "screenHeight": int(height),
            },
        )

    def evaluate(self, expression: str, await_promise: bool = True) -> Any:
        """在页面里跑 JS，返回值按值取回；页面抛异常时转成 CDPError。"""
        res = self.send(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": bool(await_promise),
                "userGesture": True,
                "includeCommandLineAPI": False,
            },
        )
        if res.get("exceptionDetails"):
            raise CDPError(_format_exception(res["exceptionDetails"]))
        return (res.get("result") or {}).get("value")

    def url(self) -> str:
        """当前页面 URL（求值失败时返回空串，不抛错）。"""
        try:
            return str(self.evaluate("location.href") or "")
        except CDPError:
            return ""

    def title(self) -> str:
        try:
            return str(self.evaluate("document.title") or "")
        except CDPError:
            return ""

    def navigate(
        self,
        url: str,
        wait_ready: bool = True,
        timeout: Optional[float] = None,
        check_loaded: bool = True,
    ) -> None:
        """导航到 URL。加载失败（连接被拒/DNS 错/浏览器错误页）时抛中文错误。

        这一点很重要：不检查的话，URL 打不开会截到一张「无法访问此网站」，
        混进说明书里就是假图。
        """
        res = self.send("Page.navigate", {"url": url}, timeout=timeout)
        err_text = res.get("errorText")
        if err_text:
            raise CDPError(
                "打开页面失败：%s（%s）。请检查服务是否已启动、端口是否正确。" % (err_text, url)
            )
        if wait_ready:
            self.wait_for_ready(timeout=timeout)
        if check_loaded:
            proto = ""
            try:
                proto = str(self.evaluate("location.protocol") or "")
            except CDPError:
                proto = ""
            if proto == "chrome-error:":
                raise CDPError(
                    "页面加载失败：浏览器停在了错误页（%s）。"
                    "请确认服务在跑、端口没被占用、URL 路径没写错。" % url
                )

    def wait_for_ready(self, timeout: Optional[float] = None) -> None:
        """轮询 readyState，等页面加载完（导航中求值会失败，这里吞掉重试）。"""
        budget = float(timeout if timeout is not None else self.timeout)
        deadline = time.monotonic() + budget
        while time.monotonic() < deadline:
            try:
                if self.evaluate("document.readyState") == "complete":
                    return
            except CDPError:
                pass  # 执行上下文正在重建
            time.sleep(0.05)
        raise CDPError("等待页面加载完成超时（%.0f 秒）" % budget)

    def wait_for_selector(self, selector: str, timeout: float = 10.0) -> None:
        """等元素出现（懒加载、异步渲染用）。"""
        js = (
            "(function(){return !!document.querySelector(%s);})()"
            % json.dumps(selector, ensure_ascii=False)
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if self.evaluate(js):
                    return
            except CDPError:
                pass
            time.sleep(0.05)
        raise CDPError("等待元素出现超时：%s（当前 URL：%s）" % (selector, self.url()))

    def set_html(self, html: str) -> None:
        """直接把 HTML 塞进当前文档（不需要起本地服务器，适合纯静态 fixture）。"""
        tree = self.send("Page.getFrameTree")
        frame = (tree.get("frameTree") or {}).get("frame") or {}
        frame_id = frame.get("id")
        if not frame_id:
            raise CDPError("拿不到主 frame id，无法写入 HTML")
        self.send("Page.setDocumentContent", {"frameId": frame_id, "html": html})

    def screenshot(self, fmt: str = "png", timeout: Optional[float] = None) -> bytes:
        """截当前视口。captureBeyondViewport=False：只拍看得见的部分，尺寸=视口。"""
        budget = timeout if timeout is not None else max(self.timeout, 60.0)
        res = self.send(
            "Page.captureScreenshot",
            {"format": fmt, "fromSurface": True, "captureBeyondViewport": False},
            timeout=budget,
        )
        data = res.get("data") or ""
        if not data:
            raise CDPError("截图返回空数据（页面可能还没渲染）")
        try:
            return base64.b64decode(data)
        except Exception as exc:
            raise CDPError("截图数据解码失败：%s" % exc) from exc

    def layout_metrics(self) -> Dict[str, Any]:
        return self.send("Page.getLayoutMetrics")


def _format_exception(details: Dict[str, Any]) -> str:
    """把 Runtime.evaluate 的 exceptionDetails 压成一句人话。"""
    exc = details.get("exception") or {}
    desc = exc.get("description")
    text = details.get("text") or ""
    line = details.get("lineNumber")
    if desc:
        msg = str(desc).strip().splitlines()[0]
    else:
        msg = str(exc.get("value") if "value" in exc else text)
    if line is not None and text and text not in msg:
        msg = "%s（%s 行 %s）" % (msg, text, line)
    return "页面 JS 抛异常：%s" % msg


# --------------------------------------------------------------------------- #
# 自检：不需要网络，起一个内联页面量一下视口 + 截一张图
# --------------------------------------------------------------------------- #
def _selftest() -> int:
    setup_stdio()
    html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><title>CDP 自检</title></head>"
        "<body style='margin:0;background:#123456;color:#fff;font:24px/1.4 sans-serif'>"
        "<div id='m' style='padding:24px'>hello cdp</div></body></html>"
    )
    br = Browser(size=(800, 600), timeout=20.0)
    try:
        br.start()
        _out("浏览器：%s" % br.exe)
        _out("调试端口：%s" % br.port)
        br.set_html(html)
        _out("标题：%s" % br.title())
        metrics = br.layout_metrics()
        css = metrics.get("cssLayoutViewport") or {}
        _out("视口：%sx%s" % (css.get("clientWidth"), css.get("clientHeight")))
        png = br.screenshot()
        out = Path(tempfile.gettempdir()) / "cdp_selftest.png"
        out.write_bytes(png)
        _out("截图：%s（%d 字节）" % (out, len(png)))
        _out("自检通过")
        return 0
    except CDPError as exc:
        _out("自检失败：%s" % exc)
        return 1
    finally:
        br.close()


if __name__ == "__main__":
    sys.exit(_selftest())
