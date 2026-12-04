#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Windows 桌面软件真实界面截图 —— 只要 Pillow，其余全靠 ctypes 调 Win32。

为什么不用 pywinauto：软著材料场景只需要「切窗口 → 点按钮 → 截图」三件事，
用 Win32 API 直连反而零依赖，不受控件框架（tkinter / Qt / WPF / Electron / WinForms）影响。

用法
----
1) 先看有哪些窗口（挑目标）：
    python capture_gui.py --list
    python capture_gui.py --list --filter 库存

2) 只拍当前主窗口一张：
    python capture_gui.py --title "智能仓储管理系统" --out htmlfiles --name 主界面

3) 按步骤跑一遍业务流程并逐屏截图：
    python capture_gui.py --title "智能仓储管理系统" --out htmlfiles --steps steps.json

4) 统一窗口尺寸（多张截图尺寸一致，软著观感整齐）：
    python capture_gui.py --title "智能仓储管理系统" --resize 1360x820 --steps steps.json

steps.json 结构（xy 以**截图图片的像素**为准，脚本自动换算到屏幕物理坐标）：
{
  "steps": [
    {"action": "focus"},
    {"action": "wait", "ms": 500},
    {"action": "shot", "name": "登录与主界面"},
    {"action": "click", "xy": [96, 42]},
    {"action": "wait", "ms": 300},
    {"action": "type", "text": "RK20261204001"},
    {"action": "key", "combo": "enter"},
    {"action": "wait", "ms": 600},
    {"action": "shot", "name": "入库登记"}
  ]
}

动作：focus / wait / shot / click / doubleclick / type / key / move
- shot  输出 <out>/figure_<N>.png，N 自动续号（从已有最大值 +1 起），并打印
        "figure_N.png  <name>"，可直接拿去写图文对应表
- key   combo 支持 enter / tab / esc / space / backspace / delete / 方向键 / ctrl+a / ctrl+v

截图默认含窗口标题栏与边框（软著要求能看到软件名与版本），--cropped 才裁掉。

DPI 说明：脚本自己置为 per-monitor DPI aware，所以 GetWindowRect 拿到的是物理像素；
若目标程序是非 DPI 感知的（渲染尺寸与物理尺寸不一致），PrintWindow 会在右侧/下方留纯黑边，
脚本会自动裁掉，并把 click 坐标按「图片像素 → 屏幕像素」自动换算。

依赖：Pillow（`pip install pillow`）；Windows 7+。
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import re
import sys
import time
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    sys.exit("缺少 Pillow：pip install pillow")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

PW_RENDERFULLCONTENT = 0x00000002
SRCCOPY = 0x00CC0020
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD = 1


# --------------------------------------------------------------------------- DPI
def set_dpi_aware():
    """必须置高 DPI 感知，否则 125%/150% 缩放下截出来的图会被裁掉一块。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # PER_MONITOR_AWARE_V2
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


# ------------------------------------------------------------------ 窗口枚举
class WindowInfo:
    def __init__(self, hwnd, title, cls, pid, rect):
        self.hwnd, self.title, self.cls, self.pid, self.rect = hwnd, title, cls, pid, rect
        self.scale = (1.0, 1.0)      # 图片像素 → 屏幕像素

    @property
    def size(self):
        return self.rect[2] - self.rect[0], self.rect[3] - self.rect[1]

    def __str__(self):
        w, h = self.size
        return "0x%08X  %6dx%-5d  %-22s  %-8d  %s" % (
            self.hwnd, w, h, self.cls[:22], self.pid, self.title)

    def to_screen(self, xy):
        """图片像素 → 屏幕物理像素。"""
        return (self.rect[0] + int(round(xy[0] * self.scale[0])),
                self.rect[1] + int(round(xy[1] * self.scale[1])))


def list_windows(title_filter=None, visible_only=True):
    found = []
    proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def cb(hwnd, _):
        if visible_only and not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value
        if title_filter and title_filter.lower() not in title.lower():
            return True
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        if r.right - r.left < 80 or r.bottom - r.top < 60:
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        found.append(WindowInfo(hwnd, title, cls.value, pid.value,
                                (r.left, r.top, r.right, r.bottom)))
        return True

    user32.EnumWindows(proto(cb), 0)
    return found


def pick_window(title_sub=None, pid=None):
    wins = list_windows(title_filter=title_sub)
    if pid:
        wins = [w for w in wins if w.pid == pid]
    if not wins:
        raise SystemExit("没有匹配的窗口（--title %r --pid %r），先跑 --list 看看" % (title_sub, pid))
    wins.sort(key=lambda w: w.size[0] * w.size[1], reverse=True)
    return wins[0]


def focus_window(win):
    user32.ShowWindow(win.hwnd, 9)          # SW_RESTORE
    user32.SetForegroundWindow(win.hwnd)
    time.sleep(0.35)


def resize_window(win, size_text):
    """把窗口拉到指定物理尺寸；顺手把窗口挪到 (0,0) 便于重复截图。"""
    m = re.match(r"^(\d+)x(\d+)$", size_text.strip().lower())
    if not m:
        raise SystemExit("--resize 格式应为 1360x820，收到 %r" % size_text)
    w, h = int(m.group(1)), int(m.group(2))
    user32.MoveWindow(win.hwnd, win.rect[0], win.rect[1], w, h, True)
    time.sleep(0.5)
    r = wt.RECT()
    user32.GetWindowRect(win.hwnd, ctypes.byref(r))
    win.rect = (r.left, r.top, r.right, r.bottom)


# --------------------------------------------------------------------- 抓图
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


def _blit(win, use_print):
    """把窗口画进 DIB。use_print=True 走 PrintWindow（后台窗口也能截）。"""
    width, height = win.size
    if width <= 0 or height <= 0:
        raise SystemExit("窗口尺寸异常：%sx%s" % (width, height))
    hdc_screen = user32.GetWindowDC(win.hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, width, height)
    gdi32.SelectObject(hdc_mem, hbmp)
    if use_print:
        if not user32.PrintWindow(win.hwnd, hdc_mem, PW_RENDERFULLCONTENT):
            gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_screen, 0, 0, SRCCOPY)
    else:
        gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_screen, 0, 0, SRCCOPY)

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height           # 负值 = 自上而下
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0
    buf = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(hdc_mem, hbmp, 0, height, buf, ctypes.byref(bmi), 0)

    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(win.hwnd, hdc_screen)
    return Image.frombuffer("RGB", (width, height), buf, "raw", "BGRX", 0, 1)


def _trim_dark_border(img, threshold=10):
    """裁掉右侧/下方因 DPI 不一致产生的纯黑边（只动右、下两边）。"""
    w, h = img.size
    px = img.load()
    step = max(1, h // 96)
    right, bottom = w, h
    for x in range(w - 1, -1, -1):
        if any(sum(px[x, y]) > threshold * 3 for y in range(0, h, step)):
            right = x + 1
            break
    step = max(1, w // 96)
    for y in range(h - 1, -1, -1):
        if any(sum(px[x, y]) > threshold * 3 for x in range(0, w, step)):
            bottom = y + 1
            break
    if right >= w and bottom >= h:
        return img
    if right < 200 or bottom < 120:      # 裁太狠说明不是黑边问题
        return img
    return img.crop((0, 0, right, bottom))


def _mean_luma(img):
    small = img.convert("L").resize((32, 32))
    data = small.tobytes()               # Pillow 12+ 兼容：不用已弃用的 getdata()
    return sum(data) / len(data)


def grab(win, cropped=False, trim=True):
    """截窗口。cropped=True 去掉标题栏与边框（软著一般不要这样截）。"""
    img = _blit(win, use_print=True)
    if trim:
        img = _trim_dark_border(img)
    if _mean_luma(img) < 8:              # PrintWindow 失败（全黑）→ 退回屏拷贝
        img = _blit(win, use_print=False)
        if trim:
            img = _trim_dark_border(img)
    # 记录缩放比：图片像素 → 屏幕物理像素
    if img.size[0] and img.size[1]:
        win.scale = (win.size[0] / img.width, win.size[1] / img.height)
    if cropped:
        img = img.crop((8, 31, max(9, img.width - 8), max(32, img.height - 8)))
    return img


# ------------------------------------------------------------------- 输入模拟
class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", wt.ULONG)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", wt.ULONG)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


def _send(inp):
    if user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) != 1:
        raise SystemExit("SendInput 失败：%s" % ctypes.get_last_error())


def type_text(text):
    """逐字符 Unicode 输入，中文/符号都能进。"""
    for ch in text:
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            inp = INPUT(type=INPUT_KEYBOARD)
            inp.ki = KEYBDINPUT(wVk=0, wScan=ord(ch), dwFlags=flags, time=0, dwExtraInfo=0)
            _send(inp)
        time.sleep(0.01)


VK = {"enter": 0x0D, "tab": 0x09, "esc": 0x1B, "space": 0x20, "backspace": 0x08,
      "delete": 0x2E, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
      "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22}


def press(combo):
    """支持 enter / ctrl+a / ctrl+shift+s 这类组合。"""
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    mods = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12}
    held = [mods[p] for p in parts[:-1] if p in mods]
    key = parts[-1]
    vk = VK.get(key)
    if vk is None:
        if len(key) == 1:
            vk = ord(key.upper())
        else:
            raise SystemExit("不认识按键：%s" % combo)
    for m in held:
        user32.keybd_event(m, 0, 0, 0)
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
    for m in reversed(held):
        user32.keybd_event(m, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.05)


def click(win, xy, double=False):
    x, y = win.to_screen(xy)
    user32.SetCursorPos(x, y)
    time.sleep(0.12)
    for _ in range(2 if double else 1):
        user32.mouse_event(0x0002, 0, 0, 0, 0)   # LEFTDOWN
        time.sleep(0.04)
        user32.mouse_event(0x0004, 0, 0, 0, 0)   # LEFTUP
        time.sleep(0.08)


# ------------------------------------------------------------------- 截图编号
def next_index(out_dir: Path):
    nums = [int(m.group(1)) for p in out_dir.glob("figure_*.png")
            if (m := re.match(r"figure_(\d+)\.png$", p.name))]
    return (max(nums) + 1) if nums else 1


def shot(out_dir: Path, win, name=None, cropped=False):
    out_dir.mkdir(parents=True, exist_ok=True)
    idx = next_index(out_dir)
    img = grab(win, cropped)
    path = out_dir / ("figure_%d.png" % idx)
    img.save(path)
    print("figure_%d.png  %s  (%dx%d)" % (idx, name or "界面", img.width, img.height))
    return path


# ---------------------------------------------------------------------- main
def run_steps(win, steps_path: Path, out_dir: Path, cropped: bool, delay: float):
    plan = json.loads(steps_path.read_text(encoding="utf-8-sig"))  # 容忍记事本写的 BOM
    steps = plan["steps"] if isinstance(plan, dict) else plan
    for i, st in enumerate(steps, 1):
        act = st.get("action", "")
        if act == "focus":
            focus_window(win)
        elif act == "wait":
            time.sleep(st.get("ms", 500) / 1000.0)
        elif act == "shot":
            time.sleep(delay)
            shot(out_dir, win, st.get("name"), cropped)
        elif act in ("click", "doubleclick"):
            click(win, st["xy"], double=(act == "doubleclick"))
        elif act == "move":
            user32.SetCursorPos(*win.to_screen(st["xy"]))
        elif act == "type":
            type_text(st["text"])
        elif act == "key":
            press(st["combo"])
        else:
            raise SystemExit("第 %d 步不认识的动作：%r" % (i, act))
        time.sleep(st.get("after_ms", 120) / 1000.0)


def main():
    ap = argparse.ArgumentParser(description="Windows 桌面软件真实界面截图")
    ap.add_argument("--list", action="store_true", help="列出可见窗口后退出")
    ap.add_argument("--filter", default=None, help="与 --list 连用，按标题子串过滤")
    ap.add_argument("--title", default=None, help="目标窗口标题子串（不区分大小写）")
    ap.add_argument("--pid", type=int, default=None, help="按进程号选窗口")
    ap.add_argument("--out", default="htmlfiles", help="输出目录，默认 htmlfiles")
    ap.add_argument("--name", default=None, help="单张截图的名字")
    ap.add_argument("--steps", default=None, help="步骤 JSON 路径")
    ap.add_argument("--resize", default=None, help="统一窗口尺寸，如 1360x820")
    ap.add_argument("--cropped", action="store_true", help="裁掉标题栏（默认不裁）")
    ap.add_argument("--delay", type=float, default=0.35, help="每张截图前的等待秒数")
    args = ap.parse_args()

    set_dpi_aware()

    if args.list:
        wins = list_windows(title_filter=args.filter)
        wins.sort(key=lambda w: w.title)
        print("%-10s  %-12s  %-22s  %-8s  %s" % ("HWND", "SIZE", "CLASS", "PID", "TITLE"))
        for w in wins:
            print(w)
        print("\n共 %d 个窗口" % len(wins))
        return 0

    if not args.title and not args.pid:
        raise SystemExit("请给 --title 或 --pid（先 --list 看窗口）")

    win = pick_window(args.title, args.pid)
    print("目标窗口：%s" % win)
    focus_window(win)
    time.sleep(0.4)
    if args.resize:
        resize_window(win, args.resize)
        print("窗口已调整：%dx%d" % win.size)

    grab(win)                     # 先空拍一张，校准图片→屏幕缩放比
    out_dir = Path(args.out)
    if args.steps:
        run_steps(win, Path(args.steps), out_dir, args.cropped, args.delay)
    else:
        shot(out_dir, win, args.name, args.cropped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
