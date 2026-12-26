---
name: windows-desktop-control
description: 直接操作当前 Windows 桌面上的 GUI 应用，特别是 QQ：查看消息、发送文字、发送文件、发送图片。当用户要求"操作当前桌面""在 QQ 里发消息/发文件给某人""看看 QQ 消息""收一下文件"，或提到桌面自动化、windows-mcp 时使用。内置进程名校验与前台验证，防止误发到非 QQ 窗口。
---

# Windows 桌面控制（当前桌面 · QQ 场景）

## 核心原则

操作的是**用户当前正在使用的桌面**，不是隔离/独立桌面。

- 官方 computer-use 类插件在 Windows 上通常只能开隔离桌面（child_session），碰不到用户主桌面，**不要走那条路**。
- 本技能走「直接脚本控制当前桌面」：win32gui / win32clipboard / pyautogui。
- 不依赖任何 MCP 服务或第三方账号，下载脚本即可用。

## 🚫 绝对约束：消息只能发给 QQ，绝不能粘进别的聊天框

**最高优先级安全规则**（脚本已强制实现，人工操作时也必须遵守）：

1. **按进程名识别 QQ，不按标题或类名**。桌面上 ChatGPT / WorkBuddy / Codex 等应用的窗口标题可能也叫某个联系人名字，窗口类名同为 `Chrome_WidgetWin_1`，只有进程名不同：
   - QQ 聊天窗口：进程 `QQ.exe`
   - 其他聊天框：`ChatGPT.exe` / `WorkBuddy-app.exe` / Codex 等
2. 发送前必须校验 `win32process.GetModuleFileNameEx()` 取到的进程名是 `qq.exe`；不是就**直接报错退出**，不粘贴、不点击、不重试到其他窗口。
3. 只是「窗口存在」或「标题匹配」**不够**；必须用 `AttachThreadInput` + `SetForegroundWindow` 强制置前，并二次确认 `GetForegroundWindow() == 目标 hwnd`，否则拒绝粘贴。
4. 粘贴前再检查一次前台窗口；期间焦点被抢走就中止，不能盲发。
5. 发送后必须 `read` 回读聊天记录确认消息真的出现在目标会话里；脚本打印"已发送"但回读看不到，就是没发出去，必须重发。
6. 发图片只能用 `scripts/qq_send_image.py`；发文件/文字用 `scripts/qq_desktop.py`。两个脚本都已内置进程名校验 + 强制聚焦 + 前台验证，不要用其他脚本或手工模拟粘贴。

## 环境准备

### Python 与依赖

需要 Windows 上任意已装齐依赖的 Python 3（推荐系统 Python）：

```bash
py -3 -m pip install pywin32 pillow pyautogui
py -3 -c "import pyautogui, win32gui, win32clipboard; from PIL import ImageGrab; print(pyautogui.size())"
```

输出屏幕尺寸（如 `Size(width=1920, height=1080)`）即就绪。

**常见坑**：某些 AI 客户端自带的嵌入式 Python 环境可能缺少 `win32gui`，运行会报 `ModuleNotFoundError: No module named 'win32gui'`。遇到就直接换系统 `py -3`，不要在该环境里瞎折腾。

### 关于 windows-mcp 启动崩溃（可选参考）

若机器上装有 windows-mcp 且一启动就报 `tempfile` / `PermissionError`：常见根因是它自带的 Python 装在 **OneDrive 同步目录**里，被占位文件机制破坏，连 `os.open` 写临时文件都失败。

通用修复思路：
1. 把该 Python 目录复制到本地普通目录（非 OneDrive / 非同步盘）；
2. 编辑对应 venv 的 `pyvenv.cfg`，把 `home = ...` 指向这个本地目录；
3. 验证 `windows-mcp.exe --help` 能正常输出。

另外，MCP 工具可能不会在会话重启后自动加载进上下文。**本技能不依赖 MCP 通道**，直接用脚本控制，更稳定；若需要以 MCP 方式接入，可使用本仓库附带的 `scripts/mcp_server.py`（可选，见 README）。

## 标准操作流程

以下命令均在技能根目录执行，`<PY>` 用 `py -3` 即可，目标联系人换成 QQ 聊天窗口的标题。

### 0. 先看桌面状态

```bash
<PY> scripts/qq_desktop.py windows          # 列出所有可见窗口
<PY> scripts/qq_desktop.py screenshot       # 截全屏
```

用截图确认目标 QQ 窗口是否存在、是否在前台。自动化期间会占用鼠标键盘几秒，提前提醒用户别动鼠标。

### 1. 查看 QQ 消息 / 收文件

```bash
<PY> scripts/qq_desktop.py focus "目标联系人"
<PY> scripts/qq_desktop.py read "目标联系人"      # 裁剪聊天记录区，保存为 qq_history.png
```

然后用视觉能力读取裁剪图，得到消息和文件记录。
**收文件**：对方发来的文件，在聊天窗口里点击文件卡片即可下载到 QQ 默认接收目录。

### 2. 发文字消息

```bash
<PY> scripts/qq_desktop.py send-text "目标联系人" "你好，这是测试消息"
```

内部流程：找到窗口 → 置前 → 点输入框 → `CF_UNICODETEXT` 剪贴板 → Ctrl+V → Enter。
**不要逐字敲中文**（输入法会乱），一定用剪贴板。

### 3. 发文件（非图片）

```bash
<PY> scripts/qq_desktop.py send-file "目标联系人" "C:\path\to\file.txt"
```

内部流程：置前 → `CF_HDROP` 剪贴板放文件 → 点输入框 → Ctrl+V → 弹出"发送给 XXX"确认框 → **用 `pyautogui.click` 点蓝色"发送"按钮**（坐标由颜色检测自动定位）。

### 4. 发图片（png/jpg）

```bash
<PY> scripts/qq_send_image.py "目标联系人" "C:\a.png" "C:\b.png"
```

- **必须改用这个脚本**（历史踩坑）：QQ 对图片走 `CF_HDROP` 粘贴后弹的是**图片预览框**，不是普通文件确认框；一次性粘贴多张会让"发送"按钮卡在**禁用态**（文字灰蓝），`send-file` 的颜色检测找不到启用按钮却仍打印"已发送"——**图片其实没发出去**。
- 正确做法：逐张发；粘贴后轮询等待发送按钮从灰变蓝（最多 8 秒），再 `pyautogui.click`。脚本已实现。
- 验证：发完 `read` 看聊天记录里是否出现图片卡片。

### 5. 推荐交付流程（按需启用）

用于 AI 助手交付成果时，避免漏发：

1. 先发一条 `send-text` 说明；
2. 图片用 `qq_send_image.py` 逐张发；文件/报告用 `qq_desktop.py send-file` 发；
3. 报告/文档类建议**再单独 `send-text` 发一次完整文件路径**，方便对方直接复制；
4. 最后 `read` 回读确认送达、无失败标记。

## 关键坑（务必记住）

| 坑 | 说明 |
|---|---|
| 隔离桌面 | 官方 computer-use 碰不到用户当前桌面，别用 |
| 确认框点击 | QQ 自绘"发送"确认框对 `mouse_event` / `SendInput` / 键盘 Enter **全部无响应**，只有 `pyautogui.click` 有效 |
| 坐标体系 | 截图预览可能是缩放图，实际屏幕按原始分辨率算；不要按预览图估算坐标。脚本用颜色检测自动定位蓝色按钮，避免写死坐标 |
| 中文输入 | 必须用剪贴板 `CF_UNICODETEXT` + Ctrl+V，不要 `keybd_event` 逐字敲 |
| 焦点 | 点击前必须把目标窗口置前，否则点空；其他应用经常抢焦点，普通 `SetForegroundWindow` 会假成功，必须 `AttachThreadInput` + 前台校验 |
| 误发到别的聊天框 | **最高优先级**：窗口进程必须是 `QQ.exe`；校验失败直接退出，绝不换窗口重试 |
| 假"已发送" | 脚本输出"已发送"不算数；发完必须 `read` 回读到目标会话里的消息/文件气泡才算送达 |
| 嵌入式 Python 缺依赖 | 报 `ModuleNotFoundError: No module named 'win32gui'` 时换系统 `py -3` |
| 自动化占用输入 | 操作期间会占用鼠标键盘几秒，提醒用户别动鼠标 |

## 验收清单（部署后自测）

按顺序在目标机器验证，全部通过才算可用：

- [ ] `py -3 -c "import pyautogui, win32gui, win32clipboard; ..."` 输出屏幕尺寸
- [ ] `qq_desktop.py windows` 能看到 QQ 聊天窗口
- [ ] `qq_desktop.py read "目标联系人"` 能裁剪出聊天记录图
- [ ] `qq_desktop.py send-text` 发出文字，`read` 能看到气泡
- [ ] `qq_desktop.py send-file` 发出非图片文件，`read` 能看到文件卡片
- [ ] `qq_send_image.py` 发 1~2 张图片，`read` 能看到图片卡片
- [ ] 故意用不存在/非 QQ 的窗口标题调用，应报错退出而不是粘贴

## 许可

MIT License，详见 `LICENSE`。
