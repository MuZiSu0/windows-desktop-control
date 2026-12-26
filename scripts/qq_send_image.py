#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""可靠的 QQ 图片发送：逐张粘贴 + 等待发送按钮启用 + pyautogui 点击。
用法: py -3 qq_send_image.py "目标联系人" "C:\\a.png" ["C:\\b.png" ...]
关键经验：多图一次性 CF_HDROP 粘贴会卡在'发送'禁用态；逐张发并等待按钮变亮才点。
"""
import sys, os, time, struct, ctypes
import win32gui, win32con, win32clipboard, win32api, win32process, pyautogui
from PIL import ImageGrab
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.12

def process_name_of(h):
    pid = win32process.GetWindowThreadProcessId(h)[1]
    ph = win32api.OpenProcess(0x1000, False, pid)
    try:
        return os.path.basename(win32process.GetModuleFileNameEx(ph, 0)).lower()
    finally:
        ph.Close()

def assert_qq_window(h, title):
    """绝对约束：只接受 QQ.exe 的窗口，绝不把图片粘到其他应用的聊天框。"""
    pname = process_name_of(h)
    if pname != 'qq.exe':
        raise RuntimeError('拒绝发送: 窗口 %r 属于 %s，不是 QQ.exe' % (title, pname))

def find_window(title):
    hits=[]
    def cb(h,_):
        if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h)==title:
            hits.append((h,win32gui.GetWindowRect(h)))
    win32gui.EnumWindows(cb,None)
    if not hits: raise RuntimeError('no window '+title)
    assert_qq_window(hits[0][0], title)
    return hits[0][0], hits[0][1]

def focus(h):
    """强制置前 + 验证前台窗口，防止焦点被其他应用抢走后误发。"""
    win32gui.ShowWindow(h,win32con.SW_RESTORE)
    u=ctypes.windll.user32
    cur=ctypes.windll.kernel32.GetCurrentThreadId()
    fg=u.GetForegroundWindow()
    tid_fg=u.GetWindowThreadProcessId(fg,None)
    tid_t=u.GetWindowThreadProcessId(h,None)
    u.AttachThreadInput(cur,tid_fg,True)
    u.AttachThreadInput(cur,tid_t,True)
    try:
        u.SetForegroundWindow(h)
        u.SetActiveWindow(h)
    finally:
        u.AttachThreadInput(cur,tid_fg,False)
        u.AttachThreadInput(cur,tid_t,False)
    time.sleep(0.6)
    if u.GetForegroundWindow()!=h:
        raise RuntimeError('拒绝发送: 目标窗口未能成为前台窗口')

def assert_foreground(h):
    if ctypes.windll.user32.GetForegroundWindow()!=h:
        raise RuntimeError('拒绝粘贴: 前台窗口已切换')

def set_clipboard_file(fp):
    fp=os.path.abspath(fp)
    w=(fp+'\0\0').encode('utf-16le')
    df=struct.pack('<IiiII',20,0,0,0,1)+w
    win32clipboard.OpenClipboard(); win32clipboard.EmptyClipboard()
    win32clipboard.SetClipboardData(win32con.CF_HDROP,df)
    win32clipboard.CloseClipboard()

def find_send_button(rect, enabled_only=True):
    """在窗口底部区域找蓝色'发送'按钮。返回中心坐标或 None。
    启用态：蓝色背景(72,118,240左右) 且文字白色；禁用态：文字灰蓝。"""
    L,T,R,B=rect
    img=ImageGrab.grab().convert('RGB'); px=img.load()
    # 发送按钮在窗口底部往上 ~30-70px，右侧
    best=None
    from collections import defaultdict
    rows=defaultdict(list)
    for y in range(max(0,B-90), min(img.height,B)):
        for x in range(max(0,R-260), min(img.width,R)):
            r,g,b=px[x,y]
            # QQ 启用态蓝色按钮
            if b>170 and b-r>60 and 80<g<170:
                rows[y].append(x)
    wide=[(y,len(xs),min(xs),max(xs)) for y,xs in rows.items() if len(xs)>50]
    if not wide: return None
    wide.sort()
    y=wide[len(wide)//2][0]; xs=rows[y]
    return (min(xs)+max(xs))//2, y

target=sys.argv[1]; files=sys.argv[2:]
h,rect=find_window(target)
for fp in files:
    print('SEND',os.path.basename(fp),flush=True)
    focus(h)
    set_clipboard_file(fp)
    pyautogui.click((rect[0]+rect[2])//2, rect[3]-45)
    assert_foreground(h)
    time.sleep(0.4)
    pyautogui.hotkey('ctrl','v')
    # 等预览框加载 + 发送按钮变亮（最多等 8 秒）
    btn=None
    for i in range(16):
        time.sleep(0.5)
        btn=find_send_button(rect)
        if btn:
            # 再确认一次（稳定）
            time.sleep(0.4)
            btn2=find_send_button(rect)
            if btn2: btn=btn2; break
    if not btn:
        print('  WARN: 发送按钮未检测到启用，跳过',flush=True)
        continue
    bx,by=btn
    # 用 pyautogui 点（对 QQ 自绘框唯一有效）
    pyautogui.moveTo(bx,by,duration=0.3); time.sleep(0.2); pyautogui.click(bx,by)
    time.sleep(2.5)
    print('  clicked send at',btn,flush=True)
print('DONE',flush=True)
