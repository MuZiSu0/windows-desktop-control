# windows-desktop-control

一个通用的 **Windows 当前桌面 QQ 自动化技能**：让 AI 助手能查看 QQ 消息、发送文字、发送文件和图片，并内置多重防误发保护。

> 这不是逆向工具，也不涉及任何账号凭据；只通过 Windows 桌面 API 操作已登录的 QQ 客户端窗口。

## 能做什么

| 能力 | 命令 |
|---|---|
| 列出可见窗口 | `qq_desktop.py windows` |
| 全屏截图 | `qq_desktop.py screenshot` |
| 聚焦 QQ 窗口 | `qq_desktop.py focus "目标联系人"` |
| 读取聊天记录（裁剪图） | `qq_desktop.py read "目标联系人"` |
| 发送文字 | `qq_desktop.py send-text "目标联系人" "内容"` |
| 发送文件（非图片） | `qq_desktop.py send-file "目标联系人" "C:\path\file"` |
| 发送图片（逐张） | `qq_send_image.py "目标联系人" "C:\a.png"` |

## 安装（其他设备通用）

### 方式 A：作为 WorkBuddy Skill 安装（推荐）

1. 克隆或下载本仓库：
   ```bash
   git clone https://github.com/MuZiSu0/windows-desktop-control.git
   ```
2. 把 `windows-desktop-control` 整个目录复制到用户级技能目录：
   - Windows：`%USERPROFILE%\.workbuddy\skills\windows-desktop-control\`
   - macOS / Linux：`~/.workbuddy/skills/windows-desktop-control/`
3. 在 Windows 机器上装齐 Python 依赖：
   ```bash
   py -3 -m pip install pywin32 pillow pyautogui
   ```
4. 验证：
   ```bash
   py -3 -c "import pyautogui, win32gui, win32clipboard; from PIL import ImageGrab; print(pyautogui.size())"
   ```
   输出屏幕尺寸即就绪。重启 AI 会话后，技能即会被自动识别。

### 方式 B：作为 MCP Server 接入（可选）

仓库附带零 MCP SDK 依赖的 `scripts/mcp_server.py`（MCP 2024-11-05 / stdio JSON-RPC），暴露 `qq_windows`、`qq_focus`、`qq_read`、`qq_screenshot`、`qq_send_text`、`qq_send_file`、`qq_send_image` 七个工具。

在客户端 `mcp.json` 中加入：

```json
{
  "mcpServers": {
    "qq-desktop": {
      "command": "py",
      "args": ["-3", "C:\\path\\to\\windows-desktop-control\\scripts\\mcp_server.py"]
    }
  }
}
```

配置后在连接器界面点「信任」并重启会话。注意：MCP 通道是否可用取决于客户端是否加载自定义 stdio server；若未加载，直接用方式 A 的 Skill 命令更稳。

## 安全设计（防误发）

- **按进程名校验**：只接受进程名为 `qq.exe` 的窗口；`ChatGPT.exe` / `WorkBuddy-app.exe` / Codex 等即使标题一样也会直接拒绝。
- **强制置前 + 前台二次确认**：`AttachThreadInput` + `SetForegroundWindow`，粘贴前再次确认前台窗口，焦点被抢就中止。
- **禁止盲发**：脚本输出"已发送"不算送达，必须调用 `read` 回读聊天记录看到气泡/卡片。
- **图片单独通道**：QQ 图片预览框与文件确认框行为不同，多图一次粘贴会卡在禁用态产生假"已发送"，因此图片必须走 `qq_send_image.py` 逐张发送。

## 主要踩坑记录

| 坑 | 解法 |
|---|---|
| 隔离桌面碰不到用户主桌面 | 直接脚本控制当前桌面，不用隔离桌面方案 |
| QQ 自绘"发送"框对 `mouse_event` / `SendInput` / Enter 无响应 | 只有 `pyautogui.click` 有效；脚本用颜色检测自动定位蓝色按钮 |
| 中文逐字输入乱码 | 用剪贴板 `CF_UNICODETEXT` + Ctrl+V |
| 截图预览缩放导致坐标算错 | 按原始屏幕分辨率计算，优先颜色检测而非写死坐标 |
| 嵌入式 Python 缺 `win32gui` | 换系统 `py -3` 并 `pip install pywin32 pillow pyautogui` |
| windows-mcp 在 OneDrive 同步目录启动崩溃 | 把自带 Python 复制到本地普通目录，并修改 `pyvenv.cfg` 的 `home` |

完整说明与验收清单见 [SKILL.md](SKILL.md)。

## 许可

MIT
