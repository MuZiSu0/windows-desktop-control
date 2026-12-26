#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
QQ 桌面自动化脚本 —— 直接操作当前 Windows 桌面（不是隔离桌面）。

Python 环境（需装齐 pywin32 / pillow / pyautogui）：
    py -3    # 或任意已装齐依赖的 Windows Python 解释器
    pip install pywin32 pillow pyautogui

用法（把「目标联系人」换成 QQ 窗口标题）：
    py -3 qq_desktop.py windows
    py -3 qq_desktop.py send-text "目标联系人" "你好，这是一条测试消息"
    py -3 qq_desktop.py send-file "目标联系人" "C:\\path\\to\\file.txt"
    py -3 qq_desktop.py screenshot [输出路径]
    py -3 qq_desktop.py focus "目标联系人"
    py -3 qq_desktop.py read "目标联系人" [输出路径]     # 裁剪聊天记录区

关键经验（血泪史，务必遵守）：
  1. 发消息/发文件的核心是“输入框点一下 + 剪贴板 Ctrl+V + Enter/点击”，
     不要用 keybd_event 逐个敲中文（输入法会乱）。
  2. 发文件走 CF_HDROP 剪贴板粘贴，会弹出“发送给 XXX”确认框。
     这个确认框对 win32api.mouse_event / SendInput / 键盘 Enter 全部无响应，
     只有 pyautogui.click 能点中它的“发送”按钮 —— 必须用 pyautogui。
  3. 蓝色“发送”按钮的屏幕坐标要按 1920x1080 原图算，不要按截图预览的
     1080x608 缩放图算（比例 1.778 倍）。本脚本用颜色检测自动定位，避免写死。
  4. 点击前要把目标窗口置前（SetForegroundWindow），否则点击落在别的窗口上。
  5. 自动化期间会占用鼠标键盘几秒，请让用户不要动鼠标。
"""

import sys
import os
import time
import struct
import ctypes

import win32gui
import win32api
import win32con
import win32clipboard
import win32process
import pyautogui
from PIL import ImageGrab

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.15


def find_window(title_contains):
    """按标题子串查找顶层可见窗口，返回 (hwnd, title, rect)。"""
    hits = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd)
            if title and title_contains in title:
                hits.append((hwnd, title, win32gui.GetWindowRect(hwnd)))

    win32gui.EnumWindows(cb, None)
    if not hits:
        raise RuntimeError("找不到窗口: %r" % title_contains)
    # 优先完全匹配，否则取第一个；并且必须是 QQ.exe 的窗口
    for hwnd, title, rect in hits:
        if title == title_contains:
            assert_qq_window(hwnd, title)
            return hwnd, title, rect
    hwnd, title, rect = hits[0]
    assert_qq_window(hwnd, title)
    return hwnd, title, rect


def process_name_of(hwnd):
    """返回窗口所属进程名（basename，小写）。"""
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    ph = win32api.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    try:
        return os.path.basename(win32process.GetModuleFileNameEx(ph, 0)).lower()
    finally:
        ph.Close()


def assert_qq_window(hwnd, title):
    """绝对约束：目标必须是 QQ.exe 的窗口，否则拒绝粘贴。

    ChatGPT / WorkBuddy / Codex 等应用的窗口标题可能也叫某个联系人名字或长得像聊天框，
    且窗口类名同为 Chrome_WidgetWin_1，只能靠进程名区分。
    """
    pname = process_name_of(hwnd)
    if pname != "qq.exe":
        raise RuntimeError(
            "拒绝发送：窗口 %r 属于 %s，不是 QQ.exe；"
            "绝不把消息粘到其他应用的聊天框" % (title, pname)
        )


def focus(hwnd):
    """强制把窗口置前，并确认它真的成为前台窗口（抢焦点时重试）。"""
    u = ctypes.windll.user32
    cur = ctypes.windll.kernel32.GetCurrentThreadId()
    for attempt in range(6):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.BringWindowToTop(hwnd)
        fg = u.GetForegroundWindow()
        tid_fg = u.GetWindowThreadProcessId(fg, None)
        tid_t = u.GetWindowThreadProcessId(hwnd, None)
        u.AttachThreadInput(cur, tid_fg, True)
        u.AttachThreadInput(cur, tid_t, True)
        try:
            u.SetForegroundWindow(hwnd)
            u.SetActiveWindow(hwnd)
        finally:
            u.AttachThreadInput(cur, tid_fg, False)
            u.AttachThreadInput(cur, tid_t, False)
        time.sleep(0.5)
        if u.GetForegroundWindow() == hwnd:
            return
    raise RuntimeError("拒绝发送：目标窗口未能成为前台窗口，避免误发到其他聊天框")


def assert_foreground(hwnd):
    """粘贴前的最后一道检查：前台窗口必须仍是目标 QQ 窗口；被抢焦点就抢回来。"""
    if ctypes.windll.user32.GetForegroundWindow() != hwnd:
        focus(hwnd)
    if ctypes.windll.user32.GetForegroundWindow() != hwnd:
        raise RuntimeError("拒绝粘贴：前台窗口已切换，避免误发到其他聊天框")


def click(x, y):
    """用 pyautogui 点击 —— 对 QQ 自绘确认框唯一有效的点击方式。"""
    pyautogui.moveTo(x, y, duration=0.25)
    time.sleep(0.2)
    pyautogui.click(x, y)


def set_clipboard_text(text):
    win32clipboard.OpenClipboard()
    win32clipboard.EmptyClipboard()
    win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    win32clipboard.CloseClipboard()


def set_clipboard_file(filepath):
    """把文件放入剪贴板（CF_HDROP），QQ 粘贴后弹出发送确认框。"""
    filepath = os.path.abspath(filepath)
    if not os.path.isfile(filepath):
        raise FileNotFoundError(filepath)
    wpath = (filepath + "\x00\x00").encode("utf-16le")
    dropfiles = struct.pack("<IiiII", 20, 0, 0, 0, 1) + wpath  # fWide=1
    win32clipboard.OpenClipboard()
    win32clipboard.EmptyClipboard()
    win32clipboard.SetClipboardData(win32con.CF_HDROP, dropfiles)
    win32clipboard.CloseClipboard()


def find_blue_send_button(rect):
    """
    在窗口范围内用颜色检测定位蓝色“发送”按钮，返回中心 (x, y)。
    避免写死坐标 —— 窗口位置/分辨率变了也能用。
    """
    L, T, R, B = rect
    img = ImageGrab.grab().convert("RGB")
    px = img.load()
    from collections import defaultdict

    rows = defaultdict(list)
    for y in range(max(0, T), min(img.height, B)):
        for x in range(max(0, L), min(img.width, R)):
            r, g, b = px[x, y]
            # QQ 蓝色按钮：b 明显大于 r，且不是纯黑/纯白
            if b > 150 and b - r > 60 and g > 60:
                rows[y].append(x)
    # 找“宽”的蓝色行（按钮比图标宽得多）
    wide = [(y, len(xs), min(xs), max(xs)) for y, xs in rows.items() if len(xs) > 120]
    if not wide:
        raise RuntimeError("没找到蓝色发送按钮，请确认确认框已弹出")
    wide.sort()
    y = wide[len(wide) // 2][0]
    xs = rows[y]
    return (min(xs) + max(xs)) // 2, y


def cmd_windows(args):
    wins = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            t = win32gui.GetWindowText(hwnd)
            if t.strip():
                wins.append((t, win32gui.GetWindowRect(hwnd)))

    win32gui.EnumWindows(cb, None)
    for t, r in wins:
        print("%-50s %s" % (t[:50], r))


def cmd_focus(args):
    hwnd, title, rect = find_window(args[0])
    focus(hwnd)
    print("已置前:", title, rect)


def cmd_send_text(args):
    target, text = args[0], args[1]
    hwnd, title, rect = find_window(target)
    focus(hwnd)
    L, T, R, B = rect
    # 点输入框（窗口底部往上一点）
    click((L + R) // 2, B - 45)
    assert_foreground(hwnd)
    time.sleep(0.3)
    set_clipboard_text(text)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.5)
    pyautogui.press("enter")
    time.sleep(1)
    print("已发送文字消息给 %s: %s" % (title, text))


def cmd_send_file(args):
    target, filepath = args[0], args[1]
    hwnd, title, rect = find_window(target)
    focus(hwnd)
    L, T, R, B = rect
    set_clipboard_file(filepath)
    # 点输入框 + Ctrl+V 弹出“发送给 XXX”确认框
    click((L + R) // 2, B - 45)
    assert_foreground(hwnd)
    time.sleep(0.3)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(1.2)
    # 用颜色检测找蓝色“发送”按钮并点击（只有 pyautogui 有效）
    try:
        bx, by = find_blue_send_button(rect)
        click(bx, by)
        time.sleep(2)
        print("已点击发送按钮 (%d, %d)" % (bx, by))
    except RuntimeError as e:
        print("警告:", e)
        print("确认框可能已存在或位置异常，请手动确认。")
    print("已发送文件给 %s: %s" % (title, filepath))


def cmd_screenshot(args):
    out = args[0] if args else os.path.join(os.getcwd(), "screen_now.png")
    ImageGrab.grab().save(out)
    print("截图已保存:", out)


def cmd_read(args):
    """裁剪聊天记录区，便于读取消息。"""
    target = args[0]
    hwnd, title, rect = find_window(target)
    focus(hwnd)
    L, T, R, B = rect
    out = args[1] if len(args) > 1 else os.path.join(os.getcwd(), "qq_history.png")
    ImageGrab.grab().crop((L + 90, T + 40, R - 20, B - 60)).save(out)
    print("聊天记录裁剪图已保存:", out)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    args = sys.argv[2:]
    handlers = {
        "windows": cmd_windows,
        "focus": cmd_focus,
        "send-text": cmd_send_text,
        "send-file": cmd_send_file,
        "screenshot": cmd_screenshot,
        "read": cmd_read,
    }
    if cmd not in handlers:
        print("未知命令:", cmd)
        print(__doc__)
        return
    handlers[cmd](args)


if __name__ == "__main__":
    main()
