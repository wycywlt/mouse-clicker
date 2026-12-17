# -*- coding: utf-8 -*-
"""鼠标连点器

功能：
- 可选择模拟的鼠标按键：左键 / 右键 / 中键 / 滚轮上 / 滚轮下
- 可选择点击模式：单击 / 双击（滚轮操作不适用双击）
- 可自定义点击间隔（单位：毫秒 ms）
- 支持 F6 全局热键 开始 / 停止
"""

import ctypes
from ctypes import wintypes
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

# ---------------- Win32 API 准备 ----------------
user32 = ctypes.windll.user32
winmm = ctypes.windll.winmm

try:  # 高 DPI 下界面更清晰（失败可忽略）
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
WHEEL_DELTA = 120

# 按键定义
# click: (down, up, 显示名)
# wheel: (方向, 显示名)  方向 +1 上滚 / -1 下滚
BUTTONS = {
    "left": {"kind": "click", "down": MOUSEEVENTF_LEFTDOWN, "up": MOUSEEVENTF_LEFTUP, "label": "左键"},
    "right": {"kind": "click", "down": MOUSEEVENTF_RIGHTDOWN, "up": MOUSEEVENTF_RIGHTUP, "label": "右键"},
    "middle": {"kind": "click", "down": MOUSEEVENTF_MIDDLEDOWN, "up": MOUSEEVENTF_MIDDLEUP, "label": "中键"},
    "wheel_up": {"kind": "wheel", "delta": 1, "label": "滚轮上"},
    "wheel_down": {"kind": "wheel", "delta": -1, "label": "滚轮下"},
}

VK_F6 = 0x75
INPUT_MOUSE = 0


class MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),  # ULONG_PTR
    )


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = (("mi", MOUSEINPUT),)

    _anonymous_ = ("u",)
    _fields_ = (("type", wintypes.DWORD), ("u", _U))


def send_mouse(flags, mouse_data=0):
    """发送单个鼠标事件（按下、抬起或滚轮）。"""
    inp = INPUT(type=INPUT_MOUSE)
    inp.mi.dwFlags = flags
    # mouseData 对滚轮是有符号值，用 DWORD 位模式承载
    inp.mi.mouseData = mouse_data & 0xFFFFFFFF
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def click_once(button="left", double=False):
    """执行一次点击或滚轮滚动。"""
    conf = BUTTONS[button]
    if conf["kind"] == "wheel":
        send_mouse(MOUSEEVENTF_WHEEL, conf["delta"] * WHEEL_DELTA)
        return

    send_mouse(conf["down"])
    send_mouse(conf["up"])
    if double:
        time.sleep(0.01)  # 双击的两次间隔，保持在系统双击时间内
        send_mouse(conf["down"])
        send_mouse(conf["up"])


# ---------------- 连点逻辑 ----------------
class Clicker:
    def __init__(self):
        self._thread = None
        self._stop = threading.Event()

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, button, interval_ms, double):
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            args=(button, interval_ms / 1000.0, double),
            daemon=True,
        )
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self, button, interval_s, double):
        while not self._stop.is_set():
            click_once(button, double)
            if self._stop.wait(interval_s):  # 可被停止事件提前唤醒
                break


# ---------------- 界面 ----------------
class App:
    def __init__(self, root):
        self.root = root
        self.clicker = Clicker()
        self.last_hotkey_state = False

        root.title("鼠标连点器")
        root.resizable(False, False)
        root.attributes("-topmost", True)

        frm = ttk.Frame(root, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")

        # 按键选择
        box_btn = ttk.LabelFrame(frm, text="鼠标按键", padding=8)
        box_btn.grid(row=0, column=0, sticky="we", pady=(0, 8))
        self.button_var = tk.StringVar(value="left")
        keys = ("left", "right", "middle", "wheel_up", "wheel_down")
        for i, key in enumerate(keys):
            ttk.Radiobutton(
                box_btn,
                text=BUTTONS[key]["label"],
                value=key,
                variable=self.button_var,
                command=self._on_button_change,
            ).grid(row=0, column=i, padx=4)

        # 点击模式
        box_mode = ttk.LabelFrame(frm, text="点击模式", padding=8)
        box_mode.grid(row=1, column=0, sticky="we", pady=(0, 8))
        self.mode_var = tk.StringVar(value="single")
        self.rb_single = ttk.Radiobutton(
            box_mode, text="单击", value="single", variable=self.mode_var
        )
        self.rb_single.grid(row=0, column=0, padx=6)
        self.rb_double = ttk.Radiobutton(
            box_mode, text="双击", value="double", variable=self.mode_var
        )
        self.rb_double.grid(row=0, column=1, padx=6)
        self.mode_hint = ttk.Label(box_mode, text="", foreground="#888")
        self.mode_hint.grid(row=0, column=2, padx=6)

        # 点击间隔
        box_interval = ttk.LabelFrame(frm, text="点击间隔", padding=8)
        box_interval.grid(row=2, column=0, sticky="we", pady=(0, 8))
        ttk.Label(box_interval, text="间隔（ms）：").grid(row=0, column=0, sticky="w")
        self.interval_var = tk.StringVar(value="100")
        self.interval_entry = ttk.Entry(
            box_interval, textvariable=self.interval_var, width=10
        )
        self.interval_entry.grid(row=1, column=0, padx=(0, 8), pady=(4, 0))
        ttk.Label(box_interval, text="例如 100 表示每 100 毫秒操作一次").grid(
            row=1, column=1, pady=(4, 0), sticky="w"
        )

        # 快捷间隔
        box_quick = ttk.Frame(box_interval)
        box_quick.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(box_quick, text="快捷：").pack(side="left")
        for ms in (10, 50, 100, 200, 500, 1000):
            ttk.Button(
                box_quick,
                text=f"{ms}ms",
                width=6,
                command=lambda v=ms: self.interval_var.set(str(v)),
            ).pack(side="left", padx=2)

        # 开始/停止按钮
        self.toggle_btn = tk.Button(
            frm,
            text="开始 (F6)",
            font=("Microsoft YaHei UI", 12, "bold"),
            bg="#2d8cf0",
            fg="white",
            activebackground="#1a73e8",
            activeforeground="white",
            width=18,
            height=2,
            command=self.toggle,
        )
        self.toggle_btn.grid(row=3, column=0, pady=(4, 6))

        # 状态栏 / 提示
        self.status_var = tk.StringVar(value="已停止")
        ttk.Label(frm, textvariable=self.status_var, foreground="#888").grid(
            row=4, column=0
        )
        ttk.Label(
            frm, text="提示：F6 可全局开始/停止，Esc 退出", foreground="#aaa"
        ).grid(row=5, column=0, pady=(2, 0))

        # 逐帧轮询热键
        self.root.after(50, self._poll_hotkey)
        self.root.bind("<Escape>", lambda e: self.on_close())
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._on_button_change()

    def _is_wheel(self):
        return BUTTONS[self.button_var.get()]["kind"] == "wheel"

    def _on_button_change(self):
        if self._is_wheel():
            self.mode_var.set("single")
            self.rb_double.configure(state="disabled")
            self.mode_hint.configure(text="（滚轮仅支持滚动）")
        else:
            self.rb_double.configure(state="normal")
            self.mode_hint.configure(text="")

    # -------- 启动 / 停止 --------
    def _read_interval(self):
        text = self.interval_var.get().strip()
        try:
            value = float(text)
        except ValueError:
            raise ValueError("间隔必须是数字（单位：毫秒）")
        if value < 1:
            raise ValueError("间隔不能小于 1 毫秒")
        if value > 3_600_000:
            raise ValueError("间隔不能超过 3600000 毫秒（1 小时）")
        return value

    def toggle(self):
        if self.clicker.running:
            self.stop()
        else:
            self.start()

    def start(self):
        try:
            interval_ms = self._read_interval()
        except ValueError as e:
            messagebox.showerror("参数错误", str(e))
            return
        button = self.button_var.get()
        double = (not self._is_wheel()) and self.mode_var.get() == "double"
        self.clicker.start(button, interval_ms, double)
        self.toggle_btn.configure(text="停止 (F6)", bg="#e53935", activebackground="#c62828")
        label = BUTTONS[button]["label"]
        if BUTTONS[button]["kind"] == "click":
            label += "双击" if double else "单击"
        else:
            label += "滚动"
        self.status_var.set(f"运行中：{label}，间隔 {interval_ms:g} ms")
        self._set_inputs_enabled(False)

    def stop(self):
        if self.clicker.running:
            self.clicker.stop()
        self.toggle_btn.configure(text="开始 (F6)", bg="#2d8cf0", activebackground="#1a73e8")
        self.status_var.set("已停止")
        self._set_inputs_enabled(True)

    def _set_inputs_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        self.interval_entry.configure(state=state)

    # -------- 全局热键 F6（轮询方式，无需额外依赖）--------
    def _poll_hotkey(self):
        pressed = bool(user32.GetAsyncKeyState(VK_F6) & 0x8000)
        if pressed and not self.last_hotkey_state:
            self.toggle()
        self.last_hotkey_state = pressed
        self.root.after(50, self._poll_hotkey)

    def on_close(self):
        self.clicker.stop()
        self.root.destroy()


def main():
    # 提高系统计时器精度，让 1~15ms 的小间隔也尽量准确
    winmm.timeBeginPeriod(1)
    try:
        root = tk.Tk()
        App(root)
        root.mainloop()
    finally:
        winmm.timeEndPeriod(1)


if __name__ == "__main__":
    main()
