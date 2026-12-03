#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SmartDefogGlasses —— MAX6675 + SHT40 双传感器上位机

Arduino Uno 通过 USB 串口发送两类行（默认 115200 8N1）：

    DATA,<板载毫秒>,<镜片温度℃>,<故障位>              MAX6675，250 ms 一行
    ENV,<板载毫秒>,<环境温度℃>,<相对湿度%>,<故障位>    SHT40，1 s 一行

推荐烧录 SmartDefogGlasses_Combined 固件（一块 Uno 同时接两个传感器，
同一串口输出两路数据）。只烧单传感器固件也能用，界面会自动只显示收到的那一路。

本程序把两路数据合并显示在同一个窗口里：
镜片温度（大字号）、环境温湿度、露点与防雾余量、最近 2 分钟实时曲线
（左轴 ℃：镜片/环境两路温度；右轴 %RH：湿度）。

运行：
    python monitor.py                # 打开窗口，自动找串口
    python monitor.py --demo         # 没有硬件时看演示效果
    python monitor.py --port COM3    # 指定串口
    python monitor.py --cli          # 不开窗口，只在终端里打印
    python monitor.py --selftest     # 只跑解析逻辑自检

依赖：pyserial（`pip install pyserial`）。tkinter 是 Python 自带的。
"""

from __future__ import annotations

import argparse
import collections
import math
import queue
import random
import sys
import threading
import time
from dataclasses import dataclass

try:
    import serial
    from serial.tools import list_ports

    HAVE_PYSERIAL = True
except ImportError:  # 允许在没装 pyserial 时用 --demo / --selftest
    serial = None
    list_ports = None
    HAVE_PYSERIAL = False

# ---------------------------------------------------------------- 常量与配色

BAUD_DEFAULT = 115200
WINDOW_SECONDS = 120.0  # 曲线窗口长度
TICK_MS = 100  # 界面刷新间隔
LIMIT_C = 45.0  # 防雾项目的镜片温度上限（仅画参考线）
MARGIN_SAFE_C = 2.0  # 镜片温度 - 露点 的安全余量（防雾判据）

BG = "#0E1420"
PANEL = "#161E2E"
BORDER = "#243049"
TEXT = "#E9F0FA"
MUTED = "#8A9AB4"
ACCENT = "#4C9AFF"  # 镜片温度：大字号 / 曲线
ENV_COLOR = "#FFB020"  # 环境温度曲线（琥珀）
RH_COLOR = "#3DDC97"  # 湿度曲线（绿，右轴）
OK = "#3DDC97"
WARN = "#FFB020"
ERR = "#FF5C5C"

CN_FONT = "Microsoft YaHei UI"

# MAX6675 故障位（DATA 行）
FAULT_LENS = {
    1 << 0: "热电偶开路 / 没接好",
    1 << 1: "读不到芯片（检查 SPI 接线与供电）",
    1 << 2: "数据帧错位（检查接线，或模块不是 MAX6675）",
}
# SHT40 故障位（ENV 行）
FAULT_ENV = {
    1 << 0: "温度字 CRC 错",
    1 << 1: "湿度字 CRC 错",
    1 << 2: "I2C 无应答（查接线 / 供电 / 地址）",
}


def fault_text(faults: int, table: dict[int, str]) -> str:
    """把故障位翻译成人话。"""
    if faults == 0:
        return "正常"
    reasons = [text for bit, text in table.items() if faults & bit]
    return " + ".join(reasons) if reasons else f"未知故障 (0x{faults:X})"


@dataclass
class Sample:
    """一帧来自 Arduino 的读数。"""

    host_time: float  # 电脑端收到的时间（time.monotonic），用来画曲线
    device_ms: int  # Arduino 的 millis()
    kind: str  # "lens"（MAX6675 镜片温度）或 "env"（SHT40 环境温湿度）
    temp_c: float  # 镜片温度或环境温度
    humidity: float | None  # 相对湿度 %；仅 kind == "env" 时有值
    faults: int  # 0 表示正常


def dew_point_c(temp_c: float, rh_pct: float) -> float:
    """Magnus 近似公式：由环境温度/相对湿度算露点（℃）。"""
    a, b = 17.27, 237.7
    gamma = a * temp_c / (b + temp_c) + math.log(max(rh_pct, 0.5) / 100.0)
    return b * gamma / (a - gamma)


def parse_line(line: str) -> Sample | None:
    """
    解析一行串口输出。
    只认 DATA（MAX6675）与 ENV（SHT40）开头的行；
    '#' 开头是说明、其他是噪声（例如 Uno 复位时的乱码）。
    DATA 兼容 v2（4 列）与 v1（5 列，带冷端温度，冷端列被忽略）。
    """
    line = line.strip()

    if line.startswith("DATA,"):
        parts = line.split(",")
        if len(parts) == 4:
            try:
                device_ms = int(float(parts[1]))
                temp_c = float(parts[2])
                faults = int(float(parts[3]))
            except ValueError:
                return None
        elif len(parts) == 5:  # v1 兼容：多一列冷端温度，忽略
            try:
                device_ms = int(float(parts[1]))
                temp_c = float(parts[2])
                faults = int(float(parts[4]))
            except ValueError:
                return None
        else:
            return None
        if not (-270.0 <= temp_c <= 1400.0):  # K 型热电偶量程外 → 不可信
            return None
        return Sample(time.monotonic(), device_ms, "lens", temp_c, None, faults)

    if line.startswith("ENV,"):
        parts = line.split(",")
        if len(parts) != 5:
            return None
        try:
            device_ms = int(float(parts[1]))
            temp_c = float(parts[2])
            rh = float(parts[3])
            faults = int(float(parts[4]))
        except ValueError:
            return None
        if not (-40.0 <= temp_c <= 125.0):  # SHT40 量程
            return None
        if not (0.0 <= rh <= 100.0):
            return None
        return Sample(time.monotonic(), device_ms, "env", temp_c, rh, faults)

    return None


# ---------------------------------------------------------------- 数据源线程


class _ReaderBase(threading.Thread):
    """后台读取线程，把 ('sample', Sample) / ('error', str) / ('closed', None) 丢进队列。"""

    def __init__(self, out_queue: queue.Queue):
        super().__init__(daemon=True)
        self.q = out_queue
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=1.5)

    @property
    def stopping(self) -> bool:
        return self._stop_event.is_set()


class SerialReader(_ReaderBase):
    def __init__(self, port: str, baud: int, out_queue: queue.Queue):
        super().__init__(out_queue)
        self.port = port
        self.baud = baud

    def run(self) -> None:
        try:
            ser = serial.Serial(self.port, self.baud, timeout=0.2)
        except Exception as exc:  # noqa: BLE001 —— 串口错误类型很杂，统一报给界面
            self.q.put(("error", f"打开 {self.port} 失败：{exc}"))
            return

        try:
            while not self._stop_event.is_set():
                raw = ser.readline()
                if not raw:
                    continue
                sample = parse_line(raw.decode("ascii", "ignore"))
                if sample is not None:
                    self.q.put(("sample", sample))
        except Exception as exc:  # noqa: BLE001 —— 拔掉 USB 时这里会抛异常
            if not self._stop_event.is_set():
                self.q.put(("error", f"串口读取中断：{exc}"))
        finally:
            try:
                ser.close()
            except Exception:  # noqa: BLE001
                pass
            self.q.put(("closed", None))


class DemoReader(_ReaderBase):
    """没有硬件时模拟两路数据（镜片 4 Hz + 环境 1 Hz，带周期性故障），方便先看界面效果。"""

    def __init__(self, out_queue: queue.Queue):
        super().__init__(out_queue)
        self._t0 = time.monotonic()

    def run(self) -> None:
        next_lens = time.monotonic()
        next_env = time.monotonic()

        while not self._stop_event.is_set():
            now = time.monotonic()
            elapsed = now - self._t0

            if now >= next_lens:
                next_lens += 0.25
                temp = 28.0 + 4.5 * math.sin(elapsed / 12.0) + random.uniform(-0.12, 0.12)

                # 每 60 秒里有 3 秒“断开热电偶”，用来演示故障提示
                cycle = elapsed % 60.0
                faults = 1 << 0 if 48.0 <= cycle < 51.0 else 0

                self.q.put(
                    ("sample", Sample(now, int(elapsed * 1000), "lens", round(temp, 2), None, faults))
                )

            if now >= next_env:
                next_env += 1.0
                temp = 26.5 + 1.2 * math.sin(elapsed / 45.0)
                rh = max(5.0, min(97.0, 58.0 + 12.0 * math.sin(elapsed / 37.0 + 1.3)))

                # 每 90 秒里有 3 秒“I2C 无应答”，用来演示环境故障提示
                cycle = elapsed % 90.0
                faults = 1 << 2 if 80.0 <= cycle < 83.0 else 0

                self.q.put(
                    (
                        "sample",
                        Sample(now, int(elapsed * 1000), "env", round(temp, 2), round(rh, 2), faults),
                    )
                )

            delay = min(next_lens, next_env) - time.monotonic()
            if delay > 0:
                self._stop_event.wait(delay)

        self.q.put(("closed", None))


# ---------------------------------------------------------------- 图形界面


def _avg(values: collections.deque) -> float:
    return sum(values) / len(values) if values else 0.0


class MonitorApp:
    """tkinter 界面。"""

    def __init__(self, port: str | None, demo: bool, exit_after: float | None):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.ttk = ttk

        self.root = tk.Tk()
        self.root.title("SmartDefogGlasses · 双传感器监测")
        self.root.configure(bg=BG)

        # 自适应窗口大小：按屏幕 DPI 等比放大，再按任务栏以外的可用区域收一收
        self.scale = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        work_w, work_h = self._work_area()
        if work_w <= 0 or work_h <= 0:
            work_w, work_h = screen_w, screen_h

        margin = int(24 * self.scale)
        win_w = max(860, min(int(1160 * self.scale), work_w - 2 * margin))
        win_h = max(560, min(int(700 * self.scale), work_h - 2 * margin))
        self.root.geometry(f"{win_w}x{win_h}+{margin}+{margin}")
        self.root.minsize(int(win_w * 0.7), int(win_h * 0.7))

        self.q: queue.Queue = queue.Queue()
        self.reader: _ReaderBase | None = None
        self._user_disconnect = False

        # 曲线数据：值为 None 表示该点故障，画图时断开
        self.lens_series: collections.deque[tuple[float, float | None]] = collections.deque()
        self.env_series: collections.deque[tuple[float, float | None]] = collections.deque()
        self.rh_series: collections.deque[tuple[float, float | None]] = collections.deque()
        self.lens_values: collections.deque[float] = collections.deque(maxlen=20000)
        self.lens_times: collections.deque[float] = collections.deque(maxlen=40)
        self.env_times: collections.deque[float] = collections.deque(maxlen=20)

        self.sample_count = 0
        self.lens_count = 0
        self.env_count = 0
        self.last_lens: float | None = None
        self.last_lens_faults = 0
        self.last_env_t: float | None = None  # 最近一次健康的环境温度（露点用它）
        self.last_env_rh: float | None = None
        self.last_env_faults = 0
        self.last_sample_wall = 0.0
        self.y_lo, self.y_hi = 20.0, 40.0

        self.port_var = tk.StringVar()
        self.status_var = tk.StringVar(value="未连接")
        self.value_var = tk.StringVar(value="--.--")
        self.lens_status_var = tk.StringVar(value="等待 MAX6675 数据…")
        self.env_t_var = tk.StringVar(value="--.--")
        self.env_rh_var = tk.StringVar(value="--.--")
        self.env_status_var = tk.StringVar(value="等待 SHT40 数据…")
        self.dew_var = tk.StringVar(value="露点 -- ℃   防雾余量 -- ℃")
        self.stat_var = tk.StringVar(value="镜片最低 --.-- ℃   最高 --.-- ℃   平均 --.-- ℃")
        self.rate_var = tk.StringVar(value="采样 -- Hz   共 0 点")

        self._ports: list[tuple[str, str]] = []
        self._build_ui()
        self.refresh_ports()

        if port:
            self._select_port(port)
        elif demo:
            self._select_port("演示", force_demo=True)

        self.root.after(TICK_MS, self._tick)
        if demo:
            self.root.after(300, self._toggle_connect)
        if exit_after:
            self.root.after(int(exit_after * 1000), self.root.destroy)

    # ---------- 界面搭建 ----------

    @staticmethod
    def _work_area() -> tuple[int, int]:
        """Windows 任务栏以外的可用区域；取不到时返回 (0, 0) 由调用方兜底。"""
        try:
            import ctypes
            from ctypes import wintypes

            rect = wintypes.RECT()
            # SPI_GETWORKAREA = 0x0030
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                return rect.right - rect.left, rect.bottom - rect.top
        except Exception:  # noqa: BLE001 —— 非 Windows 或受限环境
            pass
        return 0, 0

    def _px(self, value: float) -> int:
        """把 96 dpi 下的像素换算成当前屏幕的物理像素，保证高 DPI 下比例一致。"""
        return max(1, int(round(value * self.scale)))

    def _build_ui(self) -> None:
        tk, ttk = self.tk, self.ttk

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=TEXT)
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", PANEL), ("disabled", PANEL)],
            foreground=[("readonly", TEXT), ("disabled", MUTED)],
            selectbackground=[("readonly", PANEL)],
            selectforeground=[("readonly", TEXT)],
            background=[("readonly", PANEL), ("active", BORDER)],
            arrowcolor=[("readonly", TEXT)],
        )
        style.configure("TButton", background=PANEL, foreground=TEXT, borderwidth=0, focuscolor=BG)
        style.map("TButton", background=[("active", BORDER)])

        px = self._px

        # ---- 顶栏：右侧控件先放，标题最后占用剩余空间，避免被挤掉 ----
        header = tk.Frame(self.root, bg=BG, padx=px(20), pady=px(12))
        header.pack(side="top", fill="x")

        controls = tk.Frame(header, bg=BG)
        controls.pack(side="right")

        self.connect_btn = ttk.Button(controls, text="连接", width=8, command=self._toggle_connect)
        self.connect_btn.pack(side="right", padx=(px(8), 0))

        ttk.Button(controls, text="刷新", width=6, command=self.refresh_ports).pack(
            side="right", padx=(px(8), 0)
        )

        self.port_combo = ttk.Combobox(
            controls, textvariable=self.port_var, width=26, state="readonly"
        )
        self.port_combo.pack(side="right")

        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_box, text="SmartDefogGlasses", bg=BG, fg=TEXT, font=(CN_FONT, 15, "bold")
        ).pack(side="left")
        tk.Label(
            title_box, text="  MAX6675 镜片温度 + SHT40 环境温湿度 · 电脑端",
            bg=BG,
            fg=MUTED,
            font=(CN_FONT, 10),
        ).pack(side="left")

        # ---- 底栏（先 pack，保证不会被主体挤掉）----
        footer = tk.Frame(self.root, bg=BG, padx=px(20), pady=px(8))
        footer.pack(side="bottom", fill="x")
        tk.Label(
            footer,
            text="提示：曲线为最近 2 分钟；45 ℃ 虚线是镜片限温参考；湿度看右轴（%）。",
            bg=BG,
            fg=MUTED,
            font=(CN_FONT, 9),
        ).pack(side="left")

        self.status_label = tk.Label(
            footer, textvariable=self.status_var, bg=BG, fg=MUTED, font=(CN_FONT, 9)
        )
        self.status_label.pack(side="right")

        # ---- 主体：左数字面板，右曲线 ----
        body = tk.Frame(self.root, bg=BG, padx=px(20), pady=0)
        body.pack(side="top", fill="both", expand=True)

        left = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="y", padx=(0, px(14)))

        # 镜片温度（MAX6675）
        tk.Label(left, text="镜片温度", bg=PANEL, fg=MUTED, font=(CN_FONT, 11)).pack(
            anchor="w", padx=px(22), pady=(px(18), 0)
        )

        value_row = tk.Frame(left, bg=PANEL)
        value_row.pack(anchor="w", padx=px(22), pady=(0, px(4)))

        self.value_label = tk.Label(
            value_row,
            textvariable=self.value_var,
            bg=PANEL,
            fg=OK,
            font=("Consolas", 60, "bold"),
            width=6,
            anchor="e",
        )
        self.value_label.pack(side="left")

        unit = tk.Frame(value_row, bg=PANEL)
        unit.pack(side="left", anchor="s", pady=(0, px(16)))
        tk.Label(unit, text="℃", bg=PANEL, fg=TEXT, font=(CN_FONT, 22, "bold")).pack()

        self.lens_status_label = tk.Label(
            left, textvariable=self.lens_status_var, bg=PANEL, fg=MUTED, font=(CN_FONT, 10)
        )
        self.lens_status_label.pack(anchor="w", padx=px(22))

        tk.Label(
            left, text="MAX6675 · 芯片内部冷端补偿", bg=PANEL, fg=MUTED, font=(CN_FONT, 9)
        ).pack(anchor="w", padx=px(22), pady=(px(4), 0))

        tk.Frame(left, bg=BORDER, height=1).pack(fill="x", padx=px(22), pady=px(10))

        # 环境温湿度（SHT40）
        env_grid = tk.Frame(left, bg=PANEL)
        env_grid.pack(anchor="w", padx=px(22), fill="x")

        tk.Label(env_grid, text="环境温度", bg=PANEL, fg=MUTED, font=(CN_FONT, 10)).grid(
            row=0, column=0, sticky="w"
        )
        tk.Label(env_grid, text="相对湿度", bg=PANEL, fg=MUTED, font=(CN_FONT, 10)).grid(
            row=0, column=1, sticky="w", padx=(px(20), 0)
        )

        env_t_cell = tk.Frame(env_grid, bg=PANEL)
        env_t_cell.grid(row=1, column=0, sticky="w")
        self.env_t_label = tk.Label(
            env_t_cell,
            textvariable=self.env_t_var,
            bg=PANEL,
            fg=MUTED,
            font=("Consolas", 24, "bold"),
        )
        self.env_t_label.pack(side="left")
        tk.Label(env_t_cell, text="℃", bg=PANEL, fg=TEXT, font=(CN_FONT, 13)).pack(
            side="left", anchor="s", padx=(px(4), 0), pady=(0, px(6))
        )

        env_rh_cell = tk.Frame(env_grid, bg=PANEL)
        env_rh_cell.grid(row=1, column=1, sticky="w", padx=(px(20), 0))
        self.env_rh_label = tk.Label(
            env_rh_cell,
            textvariable=self.env_rh_var,
            bg=PANEL,
            fg=MUTED,
            font=("Consolas", 24, "bold"),
        )
        self.env_rh_label.pack(side="left")
        tk.Label(env_rh_cell, text="%RH", bg=PANEL, fg=TEXT, font=(CN_FONT, 13)).pack(
            side="left", anchor="s", padx=(px(4), 0), pady=(0, px(6))
        )

        self.env_status_label = tk.Label(
            left, textvariable=self.env_status_var, bg=PANEL, fg=MUTED, font=(CN_FONT, 10)
        )
        self.env_status_label.pack(anchor="w", padx=px(22), pady=(px(2), 0))

        tk.Frame(left, bg=BORDER, height=1).pack(fill="x", padx=px(22), pady=px(10))

        # 露点与防雾余量
        self.dew_label = tk.Label(
            left, textvariable=self.dew_var, bg=PANEL, fg=MUTED, font=(CN_FONT, 11, "bold")
        )
        self.dew_label.pack(anchor="w", padx=px(22))

        tk.Frame(left, bg=BORDER, height=1).pack(fill="x", padx=px(22), pady=px(10))

        tk.Label(left, textvariable=self.stat_var, bg=PANEL, fg=TEXT, font=(CN_FONT, 10)).pack(
            anchor="w", padx=px(22)
        )
        tk.Label(left, textvariable=self.rate_var, bg=PANEL, fg=MUTED, font=(CN_FONT, 9)).pack(
            anchor="w", padx=px(22), pady=(px(6), px(14))
        )

        # 曲线区
        chart_box = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        chart_box.pack(side="left", fill="both", expand=True)

        self.canvas = tk.Canvas(chart_box, bg=PANEL, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=px(8), pady=px(8))

    # ---------- 串口选择与连接 ----------

    def refresh_ports(self) -> None:
        options: list[str] = []
        self._ports = []

        if HAVE_PYSERIAL:
            try:
                for p in list_ports.comports():
                    desc = p.description or ""
                    self._ports.append((p.device, desc))
                    options.append(f"{p.device}  {desc}" if desc else p.device)
            except Exception:  # noqa: BLE001 —— 枚举失败不该让界面崩掉
                pass

        options.append("演示模式（无需硬件）")
        self.port_combo["values"] = options

        current = self.port_var.get()
        if current not in options:
            # 优先选描述里带 Arduino 的串口，否则第一个
            preferred = next(
                (opt for opt in options if "Arduino" in opt or "CH340" in opt or "USB-SERIAL" in opt.upper()),
                options[0],
            )
            self.port_var.set(preferred)

    def _select_port(self, needle: str, force_demo: bool = False) -> None:
        values = list(self.port_combo["values"])
        if force_demo:
            self.port_var.set(values[-1])
            return
        for opt in values:
            if needle.upper() in opt.upper():
                self.port_var.set(opt)
                return

    def _toggle_connect(self) -> None:
        if self.reader is not None:
            self._disconnect()
            return

        selection = self.port_var.get()
        if not selection:
            self.status_var.set("没有可用串口，插上 USB 后点“刷新”")
            return

        if selection.startswith("演示"):
            self.reader = DemoReader(self.q)
            self.reader.start()
            self.status_var.set("演示模式运行中…")
            self.status_label.config(fg=WARN)
            self.connect_btn.config(text="断开")
            return

        if not HAVE_PYSERIAL:
            self.status_var.set("缺少 pyserial：请运行 pip install pyserial")
            self.status_label.config(fg=ERR)
            return

        port = selection.split()[0]
        self.reader = SerialReader(port, BAUD_DEFAULT, self.q)
        self.reader.start()
        self.status_var.set(f"正在连接 {port} …")
        self.status_label.config(fg=WARN)
        self.connect_btn.config(text="断开")

    def _disconnect(self) -> None:
        self._user_disconnect = True
        if self.reader is not None:
            self.reader.stop()
            self.reader = None
        self.status_var.set("未连接")
        self.status_label.config(fg=MUTED)
        self.connect_btn.config(text="连接")

    # ---------- 数据流 ----------

    def _tick(self) -> None:
        drained = 0
        while drained < 400:
            try:
                kind, payload = self.q.get_nowait()
            except queue.Empty:
                break
            drained += 1
            if kind == "sample":
                self._on_sample(payload)
            elif kind == "error":
                self.status_var.set(payload)
                self.status_label.config(fg=ERR)
                self.reader = None
                self.connect_btn.config(text="连接")
            elif kind == "closed":
                if not self._user_disconnect and self.reader is not None:
                    self.status_var.set("串口已断开")
                    self.status_label.config(fg=ERR)
                    self.connect_btn.config(text="连接")
                self.reader = None
                self._user_disconnect = False

        self._update_labels()
        self._draw_chart()
        self.root.after(TICK_MS, self._tick)

    def _on_sample(self, s: Sample) -> None:
        self.sample_count += 1
        self.last_sample_wall = time.time()

        if s.kind == "lens":
            self.lens_count += 1
            self.lens_times.append(s.host_time)
            self.last_lens_faults = s.faults

            if s.faults == 0:
                self.last_lens = s.temp_c
                self.lens_values.append(s.temp_c)
                self.lens_series.append((s.host_time, s.temp_c))
            else:
                self.lens_series.append((s.host_time, None))  # 故障点断开曲线

            cutoff = s.host_time - WINDOW_SECONDS
            while self.lens_series and self.lens_series[0][0] < cutoff:
                self.lens_series.popleft()
            return

        # kind == "env"
        self.env_count += 1
        self.env_times.append(s.host_time)
        self.last_env_faults = s.faults

        if s.faults == 0:
            self.last_env_t = s.temp_c
            self.last_env_rh = s.humidity
            self.env_series.append((s.host_time, s.temp_c))
            self.rh_series.append((s.host_time, s.humidity))
        else:
            self.env_series.append((s.host_time, None))
            self.rh_series.append((s.host_time, None))

        cutoff = s.host_time - WINDOW_SECONDS
        while self.env_series and self.env_series[0][0] < cutoff:
            self.env_series.popleft()
        while self.rh_series and self.rh_series[0][0] < cutoff:
            self.rh_series.popleft()

    def _update_labels(self) -> None:
        fresh = (time.time() - self.last_sample_wall) < 2.0

        # ---- 镜片温度（MAX6675）----
        if self.lens_count == 0:
            self.value_var.set("--.--")
            self.value_label.config(fg=MUTED)
            self.lens_status_var.set("等待 MAX6675 数据…")
            self.lens_status_label.config(fg=MUTED)
        elif self.last_lens_faults == 0:
            self.value_var.set(f"{self.last_lens:.2f}")
            self.value_label.config(fg=OK if fresh else WARN)
            self.lens_status_var.set("● 测温正常" if fresh else "● 数据停止更新")
            self.lens_status_label.config(fg=OK if fresh else WARN)
        else:
            shown = f"{self.last_lens:.2f}" if self.last_lens is not None else "--.--"
            self.value_var.set(shown)
            self.value_label.config(fg=ERR)
            self.lens_status_var.set("● 故障：" + fault_text(self.last_lens_faults, FAULT_LENS))
            self.lens_status_label.config(fg=ERR)

        # ---- 环境温湿度（SHT40）----
        if self.env_count == 0:
            self.env_t_var.set("--.--")
            self.env_rh_var.set("--.--")
            self.env_t_label.config(fg=MUTED)
            self.env_rh_label.config(fg=MUTED)
            self.env_status_var.set("等待 SHT40 数据…")
            self.env_status_label.config(fg=MUTED)
        elif self.last_env_faults == 0:
            self.env_t_var.set(f"{self.last_env_t:.2f}")
            self.env_rh_var.set(f"{self.last_env_rh:.2f}")
            self.env_t_label.config(fg=TEXT)
            self.env_rh_label.config(fg=TEXT)
            self.env_status_var.set("● 环境正常" if fresh else "● 数据停止更新")
            self.env_status_label.config(fg=OK if fresh else WARN)
        else:
            self.env_t_var.set("--.--")
            self.env_rh_var.set("--.--")
            self.env_t_label.config(fg=ERR)
            self.env_rh_label.config(fg=ERR)
            self.env_status_var.set("● 故障：" + fault_text(self.last_env_faults, FAULT_ENV))
            self.env_status_label.config(fg=ERR)

        # ---- 露点与防雾余量（用最近一次健康的读数算，故障期间保持不变）----
        if self.last_env_t is not None and self.last_lens is not None:
            dew = dew_point_c(self.last_env_t, self.last_env_rh)
            margin = self.last_lens - dew
            if margin >= MARGIN_SAFE_C:
                color, tag = OK, "安全"
            elif margin >= 0.0:
                color, tag = WARN, "接近露点"
            else:
                color, tag = ERR, "有起雾风险"
            self.dew_var.set(f"露点 {dew:.2f} ℃   防雾余量 {margin:+.2f} ℃ · {tag}")
        else:
            color = MUTED
            self.dew_var.set("露点 -- ℃   防雾余量 -- ℃")
        self.dew_label.config(fg=color)

        # ---- 统计与采样率 ----
        if self.lens_values:
            self.stat_var.set(
                f"镜片最低 {min(self.lens_values):.2f} ℃   最高 {max(self.lens_values):.2f} ℃   "
                f"平均 {_avg(self.lens_values):.2f} ℃"
            )

        lens_rate = self._rate(self.lens_times)
        env_rate = self._rate(self.env_times)
        self.rate_var.set(
            f"MAX6675 {lens_rate:.1f} Hz · SHT40 {env_rate:.1f} Hz · 共 {self.sample_count} 点"
        )

    @staticmethod
    def _rate(times: collections.deque) -> float:
        if len(times) >= 5:
            span = times[-1] - times[0]
            return (len(times) - 1) / span if span > 0 else 0.0
        return 0.0

    # ---------- 曲线绘制 ----------

    def _draw_series(self, c, visible, color, sx, sy) -> None:
        """画一条曲线，None 处断开；只有一个点时画个圆点。"""
        px = self._px
        segments: list[list[tuple[float, float]]] = []
        current: list[tuple[float, float]] = []
        for t, v in visible:
            if v is None:
                if len(current) > 1:
                    segments.append(current)
                current = []
                continue
            current.append((sx(t), sy(v)))
        if len(current) > 1:
            segments.append(current)
        elif len(current) == 1 and not segments:
            x, y = current[0]
            r = px(2)
            c.create_oval(x - r, y - r, x + r, y + r, fill=color, outline="")

        for seg in segments:
            flat = [coord for point in seg for coord in point]
            if len(flat) >= 4:
                c.create_line(*flat, fill=color, width=max(2, px(1)), smooth=False)

    def _draw_chart(self) -> None:
        c = self.canvas
        c.delete("all")

        w = c.winfo_width()
        h = c.winfo_height()
        if w < 80 or h < 80:
            return

        px = self._px
        pad_l, pad_r, pad_t, pad_b = px(58), px(36), px(14), px(28)
        plot_w = w - pad_l - pad_r
        plot_h = h - pad_t - pad_b
        if plot_w < px(60) or plot_h < px(60):
            return

        now = time.monotonic()
        x_start = now - WINDOW_SECONDS
        vis_lens = [(t, v) for (t, v) in self.lens_series if t >= x_start]
        vis_env = [(t, v) for (t, v) in self.env_series if t >= x_start]
        vis_rh = [(t, v) for (t, v) in self.rh_series if t >= x_start]
        values = [v for _, v in vis_lens if v is not None] + [v for _, v in vis_env if v is not None]

        # 左轴（℃）范围：两路温度自适应，带一点滞回，避免每帧都跳
        if values:
            target_lo = min(values) - 1.0
            target_hi = max(values) + 1.0
            if target_hi - target_lo < 3.0:
                mid = (target_hi + target_lo) / 2.0
                target_lo, target_hi = mid - 1.5, mid + 1.5
        else:
            target_lo, target_hi = 20.0, 40.0

        self.y_lo += (target_lo - self.y_lo) * 0.25
        self.y_hi += (target_hi - self.y_hi) * 0.25
        lo, hi = self.y_lo, self.y_hi
        span = max(hi - lo, 0.1)

        def sx(t: float) -> float:
            return pad_l + (t - x_start) / WINDOW_SECONDS * plot_w

        def sy(v: float) -> float:
            return pad_t + (hi - v) / span * plot_h

        def sy_rh(v: float) -> float:
            return pad_t + (100.0 - v) / 100.0 * plot_h

        # 横向网格 + 左轴温度刻度
        rows = 4
        decimals = 1 if span < 6 else 0
        for i in range(rows + 1):
            v = lo + span * i / rows
            y = sy(v)
            c.create_line(pad_l, y, pad_l + plot_w, y, fill="#1F2A3D")
            c.create_text(
                pad_l - px(8), y, text=f"{v:.{decimals}f}", fill=MUTED, anchor="e",
                font=(CN_FONT, 8),
            )

        # 右轴：湿度刻度（0~100 %RH，固定范围）
        for v in (0, 25, 50, 75, 100):
            y = sy_rh(v)
            c.create_text(
                pad_l + plot_w + px(8), y, text=str(v), fill="#3F8F6E", anchor="w",
                font=(CN_FONT, 8),
            )

        # 纵向网格 + 时间刻度：按实际宽度自动选间隔，避免文字叠在一起
        step = 60
        if plot_w * 15 / WINDOW_SECONDS >= px(90):
            step = 15
        elif plot_w * 30 / WINDOW_SECONDS >= px(90):
            step = 30

        total = int(WINDOW_SECONDS)
        for sec in range(0, total + 1, step):
            x = pad_l + sec / WINDOW_SECONDS * plot_w
            c.create_line(x, pad_t, x, pad_t + plot_h, fill="#1B2536")

            if sec == total:
                label, anchor = "现在", "e"
            elif sec == 0:
                label, anchor = f"-{total}s", "w"
            else:
                label, anchor = f"-{total - sec}s", "center"

            c.create_text(
                x, pad_t + plot_h + px(12), text=label, fill=MUTED, anchor=anchor,
                font=(CN_FONT, 8),
            )

        # 轴标题与图例
        c.create_text(
            pad_l + px(2), pad_t + px(2), text="温度 / ℃", fill=MUTED, anchor="nw",
            font=(CN_FONT, 9),
        )
        legend_y = pad_t + px(2)
        c.create_text(
            pad_l + plot_w - px(4), legend_y, text="● 镜片", fill=ACCENT, anchor="ne",
            font=(CN_FONT, 9),
        )
        c.create_text(
            pad_l + plot_w - px(4) - px(74), legend_y, text="● 环境", fill=ENV_COLOR, anchor="ne",
            font=(CN_FONT, 9),
        )
        c.create_text(
            pad_l + plot_w - px(4) - px(148), legend_y, text="● 湿度(右轴)", fill=RH_COLOR,
            anchor="ne", font=(CN_FONT, 9),
        )

        # 45 ℃ 限温参考线（只在可视范围内画）
        if lo < LIMIT_C < hi:
            y = sy(LIMIT_C)
            for x in range(pad_l, pad_l + plot_w, px(10)):
                c.create_line(x, y, min(x + px(5), pad_l + plot_w), y, fill="#6B3B3B")
            c.create_text(
                pad_l + px(6), y - px(9), text="45 ℃ 限温", fill="#C97B7B", anchor="w",
                font=(CN_FONT, 8),
            )

        # 三条曲线（故障处断开）
        self._draw_series(c, vis_lens, ACCENT, sx, sy)
        self._draw_series(c, vis_env, ENV_COLOR, sx, sy)
        self._draw_series(c, vis_rh, RH_COLOR, sx, sy_rh)

        # 最新点高亮
        if vis_lens and vis_lens[-1][1] is not None:
            t, v = vis_lens[-1]
            cx, cy = sx(t), sy(v)
            r = px(4)
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=BG, outline=ACCENT,
                          width=max(2, px(1)))
        if vis_env and vis_env[-1][1] is not None:
            t, v = vis_env[-1]
            cx, cy = sx(t), sy(v)
            r = px(4)
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=BG, outline=ENV_COLOR,
                          width=max(2, px(1)))

        if not values:
            c.create_text(
                pad_l + plot_w / 2,
                pad_t + plot_h / 2,
                text="等待数据…",
                fill=MUTED,
                font=(CN_FONT, 11),
            )

    def run(self) -> None:
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()

    def _on_close(self) -> None:
        if self.reader is not None:
            self._user_disconnect = True
            self.reader.stop()
        self.root.destroy()


# ---------------------------------------------------------------- 命令行


def run_cli(port: str | None, demo: bool, exit_after: float | None) -> int:
    q: queue.Queue = queue.Queue()

    if demo:
        reader: _ReaderBase = DemoReader(q)
    else:
        if not HAVE_PYSERIAL:
            print("缺少 pyserial，请先运行：pip install pyserial", file=sys.stderr)
            return 2
        if not port:
            print("请用 --port COM3 指定串口，或加 --demo 看演示。", file=sys.stderr)
            return 2
        reader = SerialReader(port, BAUD_DEFAULT, q)

    reader.start()
    started = time.monotonic()
    try:
        while True:
            try:
                kind, payload = q.get(timeout=0.2)
            except queue.Empty:
                kind, payload = "idle", None

            if kind == "sample":
                s = payload
                if s.kind == "lens":
                    print(
                        f"{s.device_ms:>8d} ms   镜片 {s.temp_c:7.2f} ℃   "
                        f"{fault_text(s.faults, FAULT_LENS)}",
                        flush=True,
                    )
                else:
                    dew = (
                        f"   露点 {dew_point_c(s.temp_c, s.humidity):6.2f} ℃"
                        if s.faults == 0
                        else ""
                    )
                    print(
                        f"{s.device_ms:>8d} ms   环境 {s.temp_c:7.2f} ℃   RH {s.humidity:6.2f} %"
                        f"{dew}   {fault_text(s.faults, FAULT_ENV)}",
                        flush=True,
                    )
            elif kind == "error":
                print(f"错误：{payload}", file=sys.stderr)
                return 1
            elif kind == "closed":
                return 0

            if exit_after and time.monotonic() - started > exit_after:
                return 0
    except KeyboardInterrupt:
        return 0
    finally:
        reader.stop()


def run_selftest() -> int:
    """不接硬件、不开窗口，验证解析与计算逻辑。"""
    # DATA（MAX6675）4 列
    ok = parse_line("DATA,12345,36.25,0")
    assert ok is not None and ok.kind == "lens"
    assert abs(ok.temp_c - 36.25) < 1e-6 and ok.faults == 0
    assert ok.humidity is None and ok.device_ms == 12345

    neg = parse_line("DATA,0,0.00,0")
    assert neg is not None and neg.temp_c == 0.0

    fault = parse_line("DATA,7,0.00,1")
    assert fault is not None and fault.faults == 1
    frame = parse_line("DATA,8,0.00,4")
    assert frame is not None and frame.faults == 4

    # v1（MAX31855）5 列仍兼容
    legacy = parse_line("DATA,12345,36.25,25.06,0")
    assert legacy is not None and legacy.kind == "lens" and abs(legacy.temp_c - 36.25) < 1e-6

    # ENV（SHT40）5 列
    env = parse_line("ENV,1001,26.43,48.71,0")
    assert env is not None and env.kind == "env"
    assert abs(env.temp_c - 26.43) < 1e-6 and abs(env.humidity - 48.71) < 1e-6
    assert env.faults == 0 and env.device_ms == 1001

    env_fault = parse_line("ENV,1002,0.00,0.00,4")
    assert env_fault is not None and env_fault.kind == "env" and env_fault.faults == 4

    # 坏行与超量程
    assert parse_line("# comment line") is None
    assert parse_line("") is None
    assert parse_line("DATA,1,abc,0") is None
    assert parse_line("DATA,1,36.25") is None  # 列数不对
    assert parse_line("DATA,1,9999.0,0") is None  # 超量程
    assert parse_line("ENV,1,999,48.71,0") is None
    assert parse_line("ENV,1,26.43,101,0") is None
    assert parse_line("ENV,1,26.43,48.71") is None
    assert parse_line("TMP,1,26.43,48.71,0") is None  # 未知标签

    # 露点（Magnus）：26.43 ℃ / 48.71 %RH → 约 14.75 ℃；RH=100% 时露点=气温
    dew = dew_point_c(26.43, 48.71)
    assert 14.5 < dew < 15.0, f"dew={dew}"
    assert abs(dew_point_c(20.0, 100.0) - 20.0) < 0.01

    assert fault_text(0, FAULT_LENS) == "正常"
    assert "开路" in fault_text(1, FAULT_LENS)
    assert "读不到芯片" in fault_text(2, FAULT_LENS)
    assert "帧" in fault_text(4, FAULT_LENS)
    assert "I2C" in fault_text(4, FAULT_ENV)

    # 演示数据源能连续产出两路帧
    q: queue.Queue = queue.Queue()
    demo = DemoReader(q)
    demo.start()
    got, lens_seen, env_seen = 0, False, False
    while got < 12:
        kind, payload = q.get(timeout=5)
        if kind == "sample":
            got += 1
            lens_seen = lens_seen or payload.kind == "lens"
            env_seen = env_seen or payload.kind == "env"
    demo.stop()
    assert lens_seen and env_seen, "演示数据源应同时产出镜片与环境两路"

    print("selftest: 全部通过")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="SmartDefogGlasses MAX6675 + SHT40 双传感器上位机")
    parser.add_argument("--port", help="串口名，例如 COM3")
    parser.add_argument("--demo", action="store_true", help="不接硬件，用模拟数据看界面")
    parser.add_argument("--cli", action="store_true", help="不开窗口，只在终端打印")
    parser.add_argument("--selftest", action="store_true", help="跑解析逻辑自检后退出")
    parser.add_argument("--exit-after", type=float, default=None, help="秒数后自动退出（演示/自动测试用）")
    args = parser.parse_args()

    if args.selftest:
        return run_selftest()

    if args.cli:
        return run_cli(args.port, args.demo, args.exit_after)

    if sys.platform == "win32":
        try:
            from ctypes import windll

            windll.shcore.SetProcessDpiAwareness(1)  # 高分屏下别糊
        except Exception:  # noqa: BLE001
            pass

    app = MonitorApp(args.port, args.demo, args.exit_after)
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
