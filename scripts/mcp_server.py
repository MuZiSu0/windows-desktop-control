#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""可选 MCP (stdio) 封装：把 QQ 桌面自动化能力暴露给支持 MCP 的客户端。

零额外 MCP SDK 依赖，仅使用 Python 标准库 + 本技能的 win32/pyautogui 依赖。
协议：MCP 2024-11-05（JSON-RPC 2.0 over stdio，逐行 JSON）。

在 WorkBuddy / Claude Desktop 等客户端的 mcp.json 中配置：
{
  "mcpServers": {
    "qq-desktop": {
      "command": "py",
      "args": ["-3", "C:\\path\\to\\windows-desktop-control\\scripts\\mcp_server.py"]
    }
  }
}
配置后需在连接器界面点「信任」并重启会话。调试时可直接跑本脚本并输入：
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}
{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}
"""

import json
import os
import sys
import time
from collections import defaultdict

import pyautogui
from PIL import ImageGrab

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qq_desktop as qd  # noqa: E402  复用进程名校验 / 置前 / 剪贴板 / 按钮检测

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.12

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "qq-desktop", "version": "1.0.0"}

TOOLS = [
    {
        "name": "qq_windows",
        "description": "列出当前 Windows 桌面上所有可见窗口标题与矩形坐标",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "qq_focus",
        "description": "强制把指定标题的 QQ 窗口置前，并校验前台窗口（仅接受 QQ.exe）",
        "inputSchema": {
            "type": "object",
            "properties": {"target": {"type": "string", "description": "QQ 聊天窗口标题"}},
            "required": ["target"],
        },
    },
    {
        "name": "qq_read",
        "description": "裁剪 QQ 聊天记录区并保存为图片，返回图片路径供视觉读取",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "QQ 聊天窗口标题"},
                "output_path": {"type": "string", "description": "可选，输出 png 路径"},
            },
            "required": ["target"],
        },
    },
    {
        "name": "qq_screenshot",
        "description": "截取当前全屏并保存为图片",
        "inputSchema": {
            "type": "object",
            "properties": {"output_path": {"type": "string", "description": "可选，输出 png 路径"}},
        },
    },
    {
        "name": "qq_send_text",
        "description": "向指定 QQ 会话发送文字（剪贴板粘贴，仅接受 QQ.exe 窗口）",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "QQ 聊天窗口标题"},
                "text": {"type": "string", "description": "要发送的文字"},
            },
            "required": ["target", "text"],
        },
    },
    {
        "name": "qq_send_file",
        "description": "向指定 QQ 会话发送非图片文件（仅接受 QQ.exe 窗口）",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "QQ 聊天窗口标题"},
                "path": {"type": "string", "description": "本地文件绝对路径"},
            },
            "required": ["target", "path"],
        },
    },
    {
        "name": "qq_send_image",
        "description": "逐张发送图片到指定 QQ 会话，等待发送按钮启用后再点击",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "QQ 聊天窗口标题"},
                "paths": {"type": "array", "items": {"type": "string"}, "description": "图片绝对路径列表"},
            },
            "required": ["target", "paths"],
        },
    },
]


def _text_result(text, is_error=False):
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _image_send_button(rect):
    """在窗口底部右侧找出已启用的蓝色发送按钮；未启用返回 None。"""
    L, T, R, B = rect
    img = ImageGrab.grab().convert("RGB")
    px = img.load()
    rows = defaultdict(list)
    for y in range(max(0, B - 90), min(img.height, B)):
        for x in range(max(0, R - 260), min(img.width, R)):
            r, g, b = px[x, y]
            if b > 170 and b - r > 60 and 80 < g < 170:
                rows[y].append(x)
    wide = [(y, len(xs), min(xs), max(xs)) for y, xs in rows.items() if len(xs) > 50]
    if not wide:
        return None
    wide.sort()
    y = wide[len(wide) // 2][0]
    xs = rows[y]
    return (min(xs) + max(xs)) // 2, y


def _send_images(target, paths):
    h, rect = qd.find_window(target)
    sent, skipped = [], []
    for fp in paths:
        qd.focus(h)
        qd.set_clipboard_file(fp)
        pyautogui.click((rect[0] + rect[2]) // 2, rect[3] - 45)
        qd.assert_foreground(h)
        time.sleep(0.4)
        pyautogui.hotkey("ctrl", "v")
        btn = None
        for _ in range(16):
            time.sleep(0.5)
            btn = _image_send_button(rect)
            if btn:
                time.sleep(0.4)
                btn2 = _image_send_button(rect)
                if btn2:
                    btn = btn2
                    break
        if not btn:
            skipped.append(fp)
            continue
        qd.click(*btn)
        time.sleep(2.5)
        sent.append(fp)
    return sent, skipped


def dispatch(name, args):
    if name == "qq_windows":
        lines = []
        qd.win32gui.EnumWindows(
            lambda h, _: lines.append("%s %s" % (qd.win32gui.GetWindowText(h), qd.win32gui.GetWindowRect(h)))
            if qd.win32gui.IsWindowVisible(h) and qd.win32gui.GetWindowText(h).strip()
            else None,
            None,
        )
        return _text_result("\n".join(lines))

    if name == "qq_focus":
        h, title, rect = qd.find_window(args["target"])
        qd.focus(h)
        return _text_result("已置前: %s %s" % (title, rect))

    if name == "qq_read":
        h, title, rect = qd.find_window(args["target"])
        qd.focus(h)
        out = args.get("output_path") or os.path.join(os.getcwd(), "qq_history.png")
        L, T, R, B = rect
        ImageGrab.grab().crop((L + 90, T + 40, R - 20, B - 60)).save(out)
        return _text_result("聊天记录裁剪图已保存: %s（请用视觉工具读取该图片）" % out)

    if name == "qq_screenshot":
        out = args.get("output_path") or os.path.join(os.getcwd(), "screen_now.png")
        ImageGrab.grab().save(out)
        return _text_result("截图已保存: %s" % out)

    if name == "qq_send_text":
        qd.cmd_send_text([args["target"], args["text"]])
        return _text_result("已发送文字消息给 %s: %s" % (args["target"], args["text"]))

    if name == "qq_send_file":
        qd.cmd_send_file([args["target"], args["path"]])
        return _text_result("已发送文件给 %s: %s（请随后调用 qq_read 回读确认）" % (args["target"], args["path"]))

    if name == "qq_send_image":
        sent, skipped = _send_images(args["target"], args["paths"])
        msg = "已发送图片: %s" % sent
        if skipped:
            msg += "；发送按钮未启用、已跳过: %s" % skipped
        return _text_result(msg + "（请随后调用 qq_read 回读确认）", bool(skipped))

    return _text_result("未知工具: %s" % name, True)


def handle(req):
    method = req.get("method")
    rid = req.get("id")
    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        result = dispatch(req.get("params", {}).get("name"), req.get("params", {}).get("arguments", {}))
    elif method and method.startswith("notifications/"):
        return None
    else:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found: %s" % method}}
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            print(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}), flush=True)
            continue
        try:
            resp = handle(req)
        except Exception as exc:
            resp = {
                "jsonrpc": "2.0",
                "id": req.get("id"),
                "result": _text_result("执行失败: %s: %s" % (type(exc).__name__, exc), True),
            }
        if resp is not None:
            print(json.dumps(resp, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
