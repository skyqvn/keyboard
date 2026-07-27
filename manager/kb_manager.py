#!/usr/bin/env python3
"""
Keyboard Configuration Manager / 键盘配置管理器
=================================================
Cross-platform GUI tool for configuring RP2040 keyboard via CDC protocol.
Requires: pyserial (pip install pyserial)
"""

import tkinter as tk
from tkinter import ttk, messagebox
import serial
import serial.tools.list_ports
import struct
import time
import locale
import ctypes

# ============================================================
# Protocol Constants (matches firmware/config.h)
# ============================================================
SYNC0 = 0xAA
SYNC1 = 0x55
PROTO_VER = 0x01
CMD_CONFIG_SET = 0x01
CMD_CONFIG_GET = 0x02
CMD_ACK = 0xF0
CMD_NAK = 0xF1

NAK_MSG = {
    0x01: "CRC check failed",
    0x02: "Invalid bInterval (value is 0)",
    0x03: "Key count exceeds MAX_KEYS_PER_BUTTON (4)",
    0x04: "Unknown command",
    0x05: "Frame length mismatch",
    0x06: "Unsupported protocol version",
    0x07: "Invalid debounce delay (value is 0)",
}

# Empty slot placeholder (not a real key) — updated on language switch
EMPTY_KEY = "(Empty)"

# Common HID keycodes
HID_KEYS = {
    # Modifiers
    "Left Ctrl": 0xE0,  "Left Shift": 0xE1, "Left Alt": 0xE2, "Left GUI": 0xE3,
    "Right Ctrl": 0xE4, "Right Shift": 0xE5, "Right Alt": 0xE6, "Right GUI": 0xE7,
    # Letters
    "A": 0x04, "B": 0x05, "C": 0x06, "D": 0x07, "E": 0x08, "F": 0x09,
    "G": 0x0A, "H": 0x0B, "I": 0x0C, "J": 0x0D, "K": 0x0E, "L": 0x0F,
    "M": 0x10, "N": 0x11, "O": 0x12, "P": 0x13, "Q": 0x14, "R": 0x15,
    "S": 0x16, "T": 0x17, "U": 0x18, "V": 0x19, "W": 0x1A, "X": 0x1B,
    "Y": 0x1C, "Z": 0x1D,
    # Numbers
    "1": 0x1E, "2": 0x1F, "3": 0x20, "4": 0x21, "5": 0x22,
    "6": 0x23, "7": 0x24, "8": 0x25, "9": 0x26, "0": 0x27,
    # Function keys
    "F1": 0x3A, "F2": 0x3B, "F3": 0x3C, "F4": 0x3D,
    "F5": 0x3E, "F6": 0x3F, "F7": 0x40, "F8": 0x41,
    "F9": 0x42, "F10": 0x43, "F11": 0x44, "F12": 0x45,
    # Navigation
    "Enter": 0x28, "Escape": 0x29, "Backspace": 0x2A, "Tab": 0x2B,
    "Space": 0x2C, "Caps Lock": 0x39,
    # Arrows
    "Up": 0x52, "Down": 0x51, "Left": 0x50, "Right": 0x4F,
    # Editing
    "Insert": 0x49, "Home": 0x4A, "Page Up": 0x4B,
    "Delete": 0x4C, "End": 0x4D, "Page Down": 0x4E,
    # Symbols
    "-": 0x2D, "=": 0x2E, "[": 0x2F, "]": 0x30, "\\": 0x31,
    ";": 0x33, "'": 0x34, "`": 0x35, ",": 0x36, ".": 0x37, "/": 0x38,
    # Media
    "Vol Mute": 0x7F, "Vol Up": 0x80, "Vol Down": 0x81,
    "Play/Pause": 0xCD, "Next Track": 0xB5, "Prev Track": 0xB6,
    # Numpad
    "Num /": 0x54, "Num *": 0x55, "Num -": 0x56, "Num +": 0x57,
    "Num Enter": 0x58, "Num 1": 0x59, "Num 2": 0x5A, "Num 3": 0x5B,
    "Num 4": 0x5C, "Num 5": 0x5D, "Num 6": 0x5E, "Num 7": 0x5F,
    "Num 8": 0x60, "Num 9": 0x61, "Num 0": 0x62, "Num .": 0x63,
}

# Reverse lookup: keycode -> name
KEYCODE_TO_NAME = {v: k for k, v in HID_KEYS.items()}


# ============================================================
# CRC-8-ATM (matches firmware/cdc_protocol.cpp)
# ============================================================
def crc8(data: bytes) -> int:
    crc = 0x00
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


# ============================================================
# Frame I/O
# ============================================================
def build_frame(cmd: int, payload: bytes) -> bytes:
    header = struct.pack("BBB", PROTO_VER, len(payload), cmd)
    return bytes([SYNC0, SYNC1]) + header + payload + bytes([crc8(header + payload)])


def read_frame(ser: serial.Serial, timeout: float = 2.0) -> tuple:
    """Read and parse one frame. Returns (cmd, payload) or (None, None)."""
    deadline = time.time() + timeout

    state = 0
    ver = 0
    length = 0
    cmd = 0
    payload = b""
    payload_idx = 0

    while time.time() < deadline:
        if ser.in_waiting == 0:
            time.sleep(0.005)
            continue

        b = ser.read(1)[0]

        if state == 0:
            if b == SYNC0:
                state = 1
        elif state == 1:
            if b == SYNC1:
                state = 2
            elif b != SYNC0:
                state = 0
        elif state == 2:
            ver = b
            state = 3
        elif state == 3:
            length = b
            state = 4
        elif state == 4:
            cmd = b
            payload = b""
            payload_idx = 0
            state = 5 if length > 0 else 6
        elif state == 5:
            payload += bytes([b])
            payload_idx += 1
            if payload_idx >= length:
                state = 6
        elif state == 6:
            received_crc = b
            check_data = struct.pack("BBB", ver, length, cmd) + payload
            if crc8(check_data) == received_crc:
                return (cmd, payload)
            else:
                return (None, None)

    return (None, None)


# ============================================================
# System Language Detection
# ============================================================
def detect_system_language() -> str:
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        primary = lang_id & 0xFF
        if primary == 0x04:  # Chinese
            return "zh"
        return "en"
    except Exception:
        try:
            sys_lang, _ = locale.getdefaultlocale()
            if sys_lang and sys_lang.startswith("zh"):
                return "zh"
        except Exception:
            pass
        return "en"


# ============================================================
# I18N Strings Dictionary
# ============================================================
I18N = {
    "en": {
        "title": "Keyboard Configuration Manager",
        "empty_key": "(Empty)",
        "menu_language": "Language",
        "menu_help": "Help",
        "menu_usage": "Usage Guide",
        "menu_about": "About",
        "lang_zh": "中文",
        "lang_en": "English",
        "label_serial_port": "Serial Port",
        "btn_refresh": "Refresh",
        "btn_connect": "Connect",
        "btn_disconnect": "Disconnect",
        "status_disconnected": "Disconnected",
        "status_connected": "Connected",
        "label_debounce": "Debounce Delay",
        "debounce_unit": "ms  (1-255, recommended: 15-20 ms)",
        "label_polling": "Polling Interval (bInterval)",
        "polling_unit": "ms  (1-255, recommended: 1 ms)",
        "label_button_mapping": "Button Key Mapping",
        "btn_clear": "Clear",
        "btn_read_config": "Read Config",
        "btn_write_config": "Write Config",
        "label_log": "Log",
        "warn_select_port": "Please select a serial port.",
        "err_connection_failed": "Failed to open {port}:\n{error}",
        "log_connected": "Connected to {port} (DTR enabled)",
        "log_device_config_mode": "Device entered config mode",
        "log_disconnected": "Disconnected from {port} (DTR released)",
        "log_device_exit_config": "Device exited config mode, new config active",
        "log_not_connected": "Not connected to device",
        "log_sending_get": "Sending CONFIG_GET...",
        "log_no_response": "No response from device",
        "log_config_loaded": "Config loaded from device",
        "log_unexpected_response": "Unexpected response: cmd=0x{cmd:02X}",
        "log_invalid_config_short": "Invalid config response (too short)",
        "log_invalid_binterval": "Invalid bInterval value",
        "log_binterval_range": "bInterval must be 1-255",
        "log_invalid_debounce": "Invalid debounce value",
        "log_debounce_range": "Debounce must be 1-255",
        "log_max_keys": "Button {btn}: max 4 keys allowed",
        "log_unknown_key": "Unknown key: {key}",
        "log_sending_set": "Sending CONFIG_SET (bInterval={bi}, debounce={db})...",
        "log_config_written": "Config written successfully",
        "log_device_rejected": "Device rejected config: {msg}",
        "usage_title": "Usage Guide",
        "usage_content": (
            "Usage Guide\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "1. Connect Device\n"
            "   Connect the keyboard to the computer via USB.\n"
            "   The device will automatically enter config mode.\n\n"
            "2. Identify Serial Port\n"
            "   Open Windows Device Manager (right-click\n"
            '   "This PC" \u2192 "Manage" \u2192 "Device Manager"),\n'
            '   expand "Ports (COM & LPT)", find the COM port\n'
            "   for your development board (e.g. COM3, COM4).\n"
            '   Back in this tool, click "Refresh" to update\n'
            "   the port list, select the matching COM port,\n"
            '   then click "Connect".\n\n'
            "3. Read Current Config\n"
            '   After connecting, click "Read Config" to load\n'
            "   the current key mapping and parameters.\n\n"
            "4. Configure Parameters\n"
            '   \u2022 Debounce Delay: key debounce time (1-255 ms),\n'
            "     recommended 15-20 ms, prevents false triggers.\n"
            '   \u2022 Polling Interval (bInterval): USB polling\n'
            "     interval (1-255 ms), recommended 1 ms.\n\n"
            "5. Set Key Mapping\n"
            "   Each button (Button 0-3) can bind up to 4 keys.\n"
            "   Select keys from the dropdown. Supports combos\n"
            "   like Ctrl+C for copy shortcut.\n"
            '   Click "Clear" to reset a button.\n\n'
            "6. Write Config\n"
            '   After configuration, click "Write Config" to\n'
            "   send settings to the device. Success shows green.\n\n"
            "7. Disconnect\n"
            '   Click "Disconnect" to exit config mode. The new\n'
            "   key mapping takes effect immediately.\n\n"
            "Tips:\n"
            "\u2022 Log area shows operation status: red=error,\n"
            "  green=success, blue=info.\n"
            "\u2022 After disconnecting, the device auto-restarts\n"
            "  HID function with the new config active."
        ),
        "about_title": "About",
        "about_content": (
            "Keyboard Configuration Manager\n"
            "Version: 1.0\n\n"
            "Cross-platform GUI tool for RP2040 keyboard\n"
            "configuration via CDC serial protocol.\n"
            "Supports key mapping, debounce delay,\n"
            "polling interval and more.\n\n"
            "Dependency: pyserial"
        ),
    },
    "zh": {
        "title": "键盘配置管理器",
        "empty_key": "（空）",
        "menu_language": "语言",
        "menu_help": "帮助",
        "menu_usage": "使用流程",
        "menu_about": "关于",
        "lang_zh": "中文",
        "lang_en": "English",
        "label_serial_port": "串口",
        "btn_refresh": "刷新",
        "btn_connect": "连接",
        "btn_disconnect": "断开",
        "status_disconnected": "未连接",
        "status_connected": "已连接",
        "label_debounce": "消抖延时",
        "debounce_unit": "ms  (1-255, 推荐: 15-20 ms)",
        "label_polling": "轮询间隔 (bInterval)",
        "polling_unit": "ms  (1-255, 推荐: 1 ms)",
        "label_button_mapping": "按键映射",
        "btn_clear": "清空",
        "btn_read_config": "读取配置",
        "btn_write_config": "写入配置",
        "label_log": "日志",
        "warn_select_port": "请先选择一个串口。",
        "err_connection_failed": "无法打开 {port}:\n{error}",
        "log_connected": "已连接到 {port} (DTR 已启用)",
        "log_device_config_mode": "设备已进入配置模式",
        "log_disconnected": "已断开 {port} (DTR 已释放)",
        "log_device_exit_config": "设备已退出配置模式，新配置已生效",
        "log_not_connected": "未连接设备",
        "log_sending_get": "正在发送 CONFIG_GET...",
        "log_no_response": "设备无响应",
        "log_config_loaded": "已从设备读取配置",
        "log_unexpected_response": "意外的响应: cmd=0x{cmd:02X}",
        "log_invalid_config_short": "无效的配置响应（数据过短）",
        "log_invalid_binterval": "无效的 bInterval 值",
        "log_binterval_range": "bInterval 必须在 1-255 之间",
        "log_invalid_debounce": "无效的消抖延时值",
        "log_debounce_range": "消抖延时必须在 1-255 之间",
        "log_max_keys": "按键 {btn}: 最多允许 4 个按键",
        "log_unknown_key": "未知按键: {key}",
        "log_sending_set": "正在发送 CONFIG_SET (bInterval={bi}, debounce={db})...",
        "log_config_written": "配置写入成功",
        "log_device_rejected": "设备拒绝了配置: {msg}",
        "usage_title": "使用流程",
        "usage_content": (
            "使用流程简介\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "1. 连接设备\n"
            "   将键盘通过 USB 连接到电脑，设备会自动进入配置模式。\n\n"
            "2. 确认串口并连接\n"
            "   打开 Windows 设备管理器（右键「此电脑」\n"
            "   →「管理」→「设备管理器」），展开「端口\n"
            "   (COM 和 LPT)」节点，找到开发板对应的\n"
            "   COM 端口号（如 COM3、COM4 等）。\n"
            "   回到本工具，点击「刷新」更新串口列表，\n"
            "   在下拉框中选择对应的 COM 端口，\n"
            "   然后点击「连接」建立连接。\n\n"
            "3. 读取现有配置\n"
            "   连接成功后，点击「读取配置」从设备读取\n"
            "   当前的按键映射和参数设置。\n\n"
            "4. 配置参数\n"
            "   • 消抖延时：按键消抖时间（1-255 ms），\n"
            "     推荐 15-20 ms，用于防止按键抖动触发误操作。\n"
            "   • 轮询间隔 (bInterval)：USB 轮询间隔\n"
            "     （1-255 ms），推荐 1 ms，值越小响应越快。\n\n"
            "5. 设置按键映射\n"
            "   每个按钮（Button 0-3）最多可绑定 4 个按键，\n"
            "   从下拉框中选择所需按键即可。支持组合键，\n"
            "   例如同时绑定 Ctrl+C 实现复制快捷键。\n"
            "   点击「清空」可重置该按钮的所有按键。\n\n"
            "6. 写入配置\n"
            "   配置完成后，点击「写入配置」将设置写入\n"
            "   设备。写入成功会显示绿色提示。\n\n"
            "7. 断开连接\n"
            "   点击「断开」断开连接，设备将退出配置\n"
            "   模式，新的按键映射立即生效。\n\n"
            "提示：\n"
            "• 日志区域会显示操作状态，红色表示错误，\n"
            "  绿色表示成功，蓝色表示信息。\n"
            "• 断开连接后设备自动重启 HID 功能，\n"
            "  新配置即时生效。"
        ),
        "about_title": "关于",
        "about_content": (
            "键盘配置管理器\n"
            "版本: 1.0\n\n"
            "用于配置 RP2040 键盘的跨平台 GUI 工具。\n"
            "通过 CDC 串口协议与固件通信，支持\n"
            "按键映射、消抖延时、轮询间隔等参数配置。\n\n"
            "依赖: pyserial"
        ),
    },
}


# ============================================================
# Application
# ============================================================
class KBManager:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.lang = detect_system_language()
        self.S = I18N[self.lang]

        self.root.title(self.S["title"])
        self.root.resizable(False, False)

        self.ser: serial.Serial | None = None
        self.btn_keys = [[], [], [], []]

        self._widget_refs = {}
        self._build_menu()
        self._build_ui()
        self._refresh_ports()

    def tr(self, text_key: str, **kwargs) -> str:
        s = self.S.get(text_key, text_key)
        if kwargs:
            s = s.format(**kwargs)
        return s

    # ---- Menu ----

    def _build_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        lang_menu = tk.Menu(menubar, tearoff=0)
        lang_menu.add_radiobutton(
            label="中文",
            command=lambda: self._switch_language("zh"))
        lang_menu.add_radiobutton(
            label="English",
            command=lambda: self._switch_language("en"))
        menubar.add_cascade(label=self.S["menu_language"], menu=lang_menu)

        # Help menu
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label=self.S["menu_usage"], command=self._show_usage_guide)
        help_menu.add_separator()
        help_menu.add_command(label=self.S["menu_about"], command=self._show_about)
        menubar.add_cascade(label=self.S["menu_help"], menu=help_menu)

    def _switch_language(self, lang: str):
        if lang == self.lang:
            return
        self.lang = lang
        self.S = I18N[lang]
        global EMPTY_KEY
        EMPTY_KEY = self.S["empty_key"]
        self.root.title(self.S["title"])
        self._rebuild_menu()
        self._apply_language()
        self._refresh_combobox_values()

    def _rebuild_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        lang_menu = tk.Menu(menubar, tearoff=0)
        lang_menu.add_radiobutton(
            label="中文",
            command=lambda: self._switch_language("zh"))
        lang_menu.add_radiobutton(
            label="English",
            command=lambda: self._switch_language("en"))
        menubar.add_cascade(label=self.S["menu_language"], menu=lang_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label=self.S["menu_usage"], command=self._show_usage_guide)
        help_menu.add_separator()
        help_menu.add_command(label=self.S["menu_about"], command=self._show_about)
        menubar.add_cascade(label=self.S["menu_help"], menu=help_menu)

    def _apply_language(self):
        for ref in self._widget_refs.values():
            if not ref:
                continue
            wtype = ref["type"]
            widget = ref["widget"]
            key = ref["key"]
            text = self.S.get(key, key)
            try:
                if wtype == "label":
                    widget.configure(text=text)
                elif wtype == "button":
                    widget.configure(text=text)
                elif wtype == "label_widget":
                    widget.configure(text=text)
            except Exception:
                pass

        # Update status label
        if self.ser:
            self.status_lbl.configure(text=self.S["status_connected"])
        else:
            self.status_lbl.configure(text=self.S["status_disconnected"])

        # Update connect button text
        if self.ser:
            self.connect_btn.configure(text=self.S["btn_disconnect"])
        else:
            self.connect_btn.configure(text=self.S["btn_connect"])

        # Update clear buttons
        for btn_idx in range(4):
            ref_name = f"clear_btn_{btn_idx}"
            if ref_name in self._widget_refs:
                self._widget_refs[ref_name]["widget"].configure(
                    text=self.S["btn_clear"])

    def _register_widget(self, name: str, widget, wtype: str, key: str):
        self._widget_refs[name] = {"widget": widget, "type": wtype, "key": key}

    def _register_label(self, name: str, widget, key: str):
        self._register_widget(name, widget, "label", key)

    def _register_button(self, name: str, widget, key: str):
        self._register_widget(name, widget, "button", key)

    def _refresh_combobox_values(self):
        """Refresh the dropdown values of all key comboboxes after language switch."""
        self.key_values = [EMPTY_KEY] + list(HID_KEYS.keys())
        for _, combos in self.key_widgets:
            for combo in combos:
                current_val = combo.get()
                combo["values"] = self.key_values
                if current_val not in self.key_values:
                    combo.set(EMPTY_KEY)

    def _show_usage_guide(self):
        messagebox.showinfo(self.S["usage_title"], self.S["usage_content"])

    def _show_about(self):
        messagebox.showinfo(self.S["about_title"], self.S["about_content"])

    # ---- UI Construction ----

    def _build_ui(self):
        main = ttk.Frame(self.root, padding="10")
        main.grid(row=0, column=0, sticky="nsew")

        row = 0

        # --- Serial Port ---
        lbl = ttk.Label(main, text=self.S["label_serial_port"], font=("", 10, "bold"))
        lbl.grid(row=row, column=0, columnspan=4, sticky="w", pady=(0, 2))
        self._register_label("serial_port_title", lbl, "label_serial_port")
        row += 1

        port_frame = ttk.Frame(main)
        port_frame.grid(row=row, column=0, columnspan=4, sticky="ew")
        self.port_var = tk.StringVar()
        self.port_cb = ttk.Combobox(port_frame, textvariable=self.port_var, width=18, state="readonly")
        self.port_cb.pack(side=tk.LEFT, padx=(0, 5))

        refresh_btn = ttk.Button(port_frame, text=self.S["btn_refresh"], width=7, command=self._refresh_ports)
        refresh_btn.pack(side=tk.LEFT, padx=2)
        self._register_button("refresh_btn", refresh_btn, "btn_refresh")

        self.connect_btn = ttk.Button(port_frame, text=self.S["btn_connect"], width=9, command=self._toggle_connect)
        self.connect_btn.pack(side=tk.LEFT, padx=2)

        self.status_lbl = ttk.Label(port_frame, text=self.S["status_disconnected"], foreground="gray")
        self.status_lbl.pack(side=tk.LEFT, padx=5)
        row += 1

        # --- Debounce ---
        ttk.Separator(main, orient="horizontal").grid(
            row=row, column=0, columnspan=4, sticky="ew", pady=8)
        row += 1

        lbl = ttk.Label(main, text=self.S["label_debounce"], font=("", 10, "bold"))
        lbl.grid(row=row, column=0, columnspan=2, sticky="w")
        self._register_label("debounce_title", lbl, "label_debounce")
        row += 1

        debounce_frame = ttk.Frame(main)
        debounce_frame.grid(row=row, column=0, columnspan=4, sticky="w")
        self.debounce_var = tk.StringVar(value="10")
        self.debounce_spin = ttk.Spinbox(
            debounce_frame, from_=1, to=255, textvariable=self.debounce_var,
            width=6, validate="key",
            validatecommand=(self.root.register(self._validate_int), "%P"))
        self.debounce_spin.pack(side=tk.LEFT)
        lbl = ttk.Label(debounce_frame, text=self.S["debounce_unit"])
        lbl.pack(side=tk.LEFT, padx=5)
        self._register_label("debounce_unit", lbl, "debounce_unit")
        row += 1

        # --- bInterval ---
        lbl = ttk.Label(main, text=self.S["label_polling"], font=("", 10, "bold"))
        lbl.grid(row=row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self._register_label("polling_title", lbl, "label_polling")
        row += 1

        interval_frame = ttk.Frame(main)
        interval_frame.grid(row=row, column=0, columnspan=4, sticky="w")
        self.interval_var = tk.StringVar(value="1")
        self.interval_spin = ttk.Spinbox(
            interval_frame, from_=1, to=255, textvariable=self.interval_var,
            width=6, validate="key",
            validatecommand=(self.root.register(self._validate_int), "%P"))
        self.interval_spin.pack(side=tk.LEFT)
        lbl = ttk.Label(interval_frame, text=self.S["polling_unit"])
        lbl.pack(side=tk.LEFT, padx=5)
        self._register_label("polling_unit", lbl, "polling_unit")
        row += 1

        # --- Buttons ---
        ttk.Separator(main, orient="horizontal").grid(
            row=row, column=0, columnspan=4, sticky="ew", pady=8)
        row += 1

        lbl = ttk.Label(main, text=self.S["label_button_mapping"], font=("", 10, "bold"))
        lbl.grid(row=row, column=0, columnspan=4, sticky="w")
        self._register_label("button_mapping_title", lbl, "label_button_mapping")
        row += 1

        self.key_widgets = []
        self.key_values = [EMPTY_KEY] + list(HID_KEYS.keys())
        for btn_idx in range(4):
            ttk.Label(main, text=f"Button {btn_idx}").grid(
                row=row, column=0, sticky="w", padx=(0, 10), pady=(4, 0))

            btn_frame = ttk.Frame(main)
            btn_frame.grid(row=row, column=1, columnspan=3, sticky="ew", pady=(4, 0))

            btn_vars = []
            btn_combos = []
            for k in range(4):
                var = tk.StringVar(value=EMPTY_KEY)
                combo = ttk.Combobox(btn_frame, textvariable=var, values=self.key_values,
                                     width=14, state="readonly")
                combo.pack(side=tk.LEFT, padx=1)
                self._style_empty_combo(var, combo)
                var.trace_add("write", lambda *args, bi=btn_idx: self._on_key_change(bi))
                btn_vars.append(var)
                btn_combos.append(combo)

            clear_btn = ttk.Button(btn_frame, text=self.S["btn_clear"], width=5,
                                   command=lambda bi=btn_idx: self._clear_btn(bi))
            clear_btn.pack(side=tk.LEFT, padx=3)
            self._register_button(f"clear_btn_{btn_idx}", clear_btn, "btn_clear")

            self.key_widgets.append((btn_vars, btn_combos))
            row += 1

        # --- Actions ---
        ttk.Separator(main, orient="horizontal").grid(
            row=row, column=0, columnspan=4, sticky="ew", pady=8)
        row += 1

        action_frame = ttk.Frame(main)
        action_frame.grid(row=row, column=0, columnspan=4, sticky="ew")
        read_btn = ttk.Button(action_frame, text=self.S["btn_read_config"], command=self._read_config)
        read_btn.pack(side=tk.LEFT, padx=2)
        self._register_button("read_config_btn", read_btn, "btn_read_config")
        write_btn = ttk.Button(action_frame, text=self.S["btn_write_config"], command=self._write_config)
        write_btn.pack(side=tk.LEFT, padx=2)
        self._register_button("write_config_btn", write_btn, "btn_write_config")
        row += 1

        # --- Log ---
        lbl = ttk.Label(main, text=self.S["label_log"], font=("", 10, "bold"))
        lbl.grid(row=row, column=0, columnspan=4, sticky="w", pady=(8, 2))
        self._register_label("log_title", lbl, "label_log")
        row += 1

        self.log = tk.Text(main, height=8, width=70, state="disabled", bg="#f5f5f5",
                           font=("Consolas", 9))
        self.log.grid(row=row, column=0, columnspan=4, sticky="ew")

    # ---- Validation ----

    @staticmethod
    def _validate_int(val: str) -> bool:
        if val == "":
            return True
        try:
            v = int(val)
            return 1 <= v <= 255
        except ValueError:
            return False

    # ---- Logging ----

    def _log(self, msg: str, color: str = "black"):
        self.log.configure(state="normal")
        self.log.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        self.log.tag_add(color, f"end-{len(msg)+1}c", "end-1c")
        self.log.tag_config("red", foreground="red")
        self.log.tag_config("green", foreground="green")
        self.log.tag_config("blue", foreground="blue")
        self.log.see(tk.END)
        self.log.configure(state="disabled")

    # ---- Serial Port ----

    RP2040_IDS = {
        (0x2E8A, None),
        (0x239A, None),
    }

    def _refresh_ports(self):
        all_ports = list(serial.tools.list_ports.comports())
        rp2040_ports = []
        other_ports = []

        for p in all_ports:
            is_rp2040 = False
            if p.vid is not None:
                for vid, pid in self.RP2040_IDS:
                    if p.vid == vid and (pid is None or p.pid == pid):
                        is_rp2040 = True
                        break
            if not is_rp2040 and p.description:
                desc_lower = p.description.lower()
                if any(kw in desc_lower for kw in ("rp2040", "adafruit rp2", "pico")):
                    is_rp2040 = True

            if is_rp2040:
                rp2040_ports.append(p.device)
            else:
                other_ports.append(p.device)

        ports = rp2040_ports + other_ports
        self.port_cb["values"] = ports
        if ports and not self.port_var.get():
            self.port_var.set(ports[0])

    def _toggle_connect(self):
        if self.ser:
            self._disconnect()
        else:
            self._connect()

    def _connect(self):
        port = self.port_var.get()
        if not port:
            messagebox.showwarning("Warning", self.S["warn_select_port"])
            return

        try:
            self.ser = serial.Serial(port, 115200, timeout=0.1)
            time.sleep(0.3)
            self.connect_btn.configure(text=self.S["btn_disconnect"])
            self.status_lbl.configure(text=self.S["status_connected"], foreground="green")
            self._log(self.tr("log_connected", port=port), "blue")
            self._log(self.S["log_device_config_mode"], "blue")
        except Exception as e:
            self._log(self.tr("err_connection_failed", port=port, error=e), "red")
            messagebox.showerror("Error", self.tr("err_connection_failed", port=port, error=e))

    def _disconnect(self):
        if self.ser:
            port = self.ser.port
            self.ser.close()
            self.ser = None
            self.connect_btn.configure(text=self.S["btn_connect"])
            self.status_lbl.configure(text=self.S["status_disconnected"], foreground="gray")
            self._log(self.tr("log_disconnected", port=port), "blue")
            self._log(self.S["log_device_exit_config"], "blue")

    # ---- Key Mapping ----

    def _style_empty_combo(self, var: tk.StringVar, combo: ttk.Combobox):
        """Apply foreground color based on whether the slot is empty."""
        if var.get() == EMPTY_KEY:
            combo.configure(foreground="gray")
        else:
            combo.configure(foreground="black")

    def _on_key_change(self, btn_idx: int):
        vars_list, combos = self.key_widgets[btn_idx]
        self.btn_keys[btn_idx] = [v.get() for v in vars_list
                                  if v.get() and v.get() != EMPTY_KEY]
        for var, combo in zip(vars_list, combos):
            self._style_empty_combo(var, combo)

    def _clear_btn(self, btn_idx: int):
        vars_list, _ = self.key_widgets[btn_idx]
        for v in vars_list:
            v.set(EMPTY_KEY)
        self.btn_keys[btn_idx] = []

    # ---- Protocol Operations ----

    def _send_and_receive(self, cmd: int, payload: bytes) -> tuple:
        if not self.ser:
            self._log(self.S["log_not_connected"], "red")
            return (None, None)

        frame = build_frame(cmd, payload)
        self.ser.reset_input_buffer()
        self.ser.write(frame)

        return read_frame(self.ser, timeout=3.0)

    def _read_config(self):
        if not self.ser:
            self._log(self.S["log_not_connected"], "red")
            return

        self._log(self.S["log_sending_get"], "blue")
        cmd, payload = self._send_and_receive(CMD_CONFIG_GET, b"")

        if cmd is None:
            self._log(self.S["log_no_response"], "red")
            return

        if cmd == CMD_CONFIG_GET:
            self._parse_config_response(payload)
            self._log(self.S["log_config_loaded"], "green")
        else:
            self._log(self.tr("log_unexpected_response", cmd=cmd), "red")

    def _parse_config_response(self, payload: bytes):
        if len(payload) < 6:
            self._log(self.S["log_invalid_config_short"], "red")
            return

        self.interval_var.set(str(payload[0]))
        self.debounce_var.set(str(payload[1]))
        pos = 2
        for btn_idx in range(4):
            if pos >= len(payload):
                break
            count = payload[pos]
            pos += 1
            keys = []
            for _ in range(count):
                if pos >= len(payload):
                    break
                kc = payload[pos]
                pos += 1
                name = KEYCODE_TO_NAME.get(kc, f"0x{kc:02X}")
                keys.append(name)
            self.btn_keys[btn_idx] = keys
            vars_list, _ = self.key_widgets[btn_idx]
            for i, v in enumerate(vars_list):
                if i < len(keys):
                    v.set(keys[i])
                else:
                    v.set(EMPTY_KEY)

    def _write_config(self):
        if not self.ser:
            self._log(self.S["log_not_connected"], "red")
            return

        for btn_idx in range(4):
            self._on_key_change(btn_idx)

        try:
            binterval = int(self.interval_var.get())
        except ValueError:
            self._log(self.S["log_invalid_binterval"], "red")
            return

        if binterval < 1 or binterval > 255:
            self._log(self.S["log_binterval_range"], "red")
            return

        try:
            debounce = int(self.debounce_var.get())
        except ValueError:
            self._log(self.S["log_invalid_debounce"], "red")
            return

        if debounce < 1 or debounce > 255:
            self._log(self.S["log_debounce_range"], "red")
            return

        payload = bytes([binterval, debounce])
        for btn_idx in range(4):
            keys = self.btn_keys[btn_idx]
            if len(keys) > 4:
                self._log(self.tr("log_max_keys", btn=btn_idx), "red")
                return
            payload += bytes([len(keys)])
            for kname in keys:
                kc = HID_KEYS.get(kname)
                if kc is None:
                    self._log(self.tr("log_unknown_key", key=kname), "red")
                    return
                payload += bytes([kc])

        self._log(self.tr("log_sending_set", bi=binterval, db=debounce), "blue")
        cmd, resp_payload = self._send_and_receive(CMD_CONFIG_SET, payload)

        if cmd is None:
            self._log(self.S["log_no_response"], "red")
            return

        if cmd == CMD_ACK:
            self._log(self.S["log_config_written"], "green")
        elif cmd == CMD_NAK:
            err_code = resp_payload[0] if resp_payload else 0
            msg = NAK_MSG.get(err_code, f"Unknown error 0x{err_code:02X}")
            self._log(self.tr("log_device_rejected", msg=msg), "red")
        else:
            self._log(self.tr("log_unexpected_response", cmd=cmd), "red")

    def on_close(self):
        self._disconnect()
        self.root.destroy()


# ============================================================
# Entry Point
# ============================================================
def main():
    root = tk.Tk()
    app = KBManager(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
