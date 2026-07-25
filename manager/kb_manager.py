#!/usr/bin/env python3
"""
Keyboard Configuration Manager
================================
Cross-platform GUI tool for configuring RP2040 keyboard via CDC protocol.
Requires: pyserial (pip install pyserial)
"""

import tkinter as tk
from tkinter import ttk, messagebox
import serial
import serial.tools.list_ports
import threading
import struct
import time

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

    # State machine matching firmware
    state = 0  # 0=WAIT_SYNC0, 1=WAIT_SYNC1, 2=READ_VER, 3=READ_LEN, 4=READ_CMD, 5=READ_PAYLOAD, 6=READ_CRC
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
# Application
# ============================================================
class KBManager:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Keyboard Configuration Manager")
        self.root.resizable(False, False)

        self.ser: serial.Serial | None = None
        self.btn_keys = [[], [], [], []]  # 4 buttons, each a list of keycode strings

        self._build_ui()
        self._refresh_ports()

    # ---- UI Construction ----

    def _build_ui(self):
        main = ttk.Frame(self.root, padding="10")
        main.grid(row=0, column=0, sticky="nsew")

        row = 0

        # --- Serial Port ---
        ttk.Label(main, text="Serial Port", font=("", 10, "bold")).grid(
            row=row, column=0, columnspan=4, sticky="w", pady=(0, 2))
        row += 1

        port_frame = ttk.Frame(main)
        port_frame.grid(row=row, column=0, columnspan=4, sticky="ew")
        self.port_var = tk.StringVar()
        self.port_cb = ttk.Combobox(port_frame, textvariable=self.port_var, width=18, state="readonly")
        self.port_cb.pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(port_frame, text="Refresh", width=7, command=self._refresh_ports).pack(side=tk.LEFT, padx=2)
        self.connect_btn = ttk.Button(port_frame, text="Connect", width=9, command=self._toggle_connect)
        self.connect_btn.pack(side=tk.LEFT, padx=2)
        self.status_lbl = ttk.Label(port_frame, text="Disconnected", foreground="gray")
        self.status_lbl.pack(side=tk.LEFT, padx=5)
        row += 1

        # --- Debounce ---
        ttk.Separator(main, orient="horizontal").grid(
            row=row, column=0, columnspan=4, sticky="ew", pady=8)
        row += 1

        ttk.Label(main, text="Debounce Delay", font=("", 10, "bold")).grid(
            row=row, column=0, columnspan=2, sticky="w")
        row += 1

        debounce_frame = ttk.Frame(main)
        debounce_frame.grid(row=row, column=0, columnspan=4, sticky="w")
        self.debounce_var = tk.StringVar(value="10")
        self.debounce_spin = ttk.Spinbox(
            debounce_frame, from_=1, to=255, textvariable=self.debounce_var,
            width=6, validate="key",
            validatecommand=(self.root.register(self._validate_byte), "%P"))
        self.debounce_spin.pack(side=tk.LEFT)
        ttk.Label(debounce_frame, text="ms  (1-255, recommended: 10 ms)").pack(side=tk.LEFT, padx=5)
        row += 1

        # --- bInterval ---
        ttk.Label(main, text="Polling Interval (bInterval)", font=("", 10, "bold")).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(8, 0))
        row += 1

        interval_frame = ttk.Frame(main)
        interval_frame.grid(row=row, column=0, columnspan=4, sticky="w")
        self.interval_var = tk.StringVar(value="1")
        self.interval_spin = ttk.Spinbox(
            interval_frame, from_=1, to=255, textvariable=self.interval_var,
            width=6, validate="key",
            validatecommand=(self.root.register(self._validate_int), "%P"))
        self.interval_spin.pack(side=tk.LEFT)
        ttk.Label(interval_frame, text="ms  (1-255, recommended: 1 ms)").pack(side=tk.LEFT, padx=5)
        row += 1

        # --- Buttons ---
        ttk.Separator(main, orient="horizontal").grid(
            row=row, column=0, columnspan=4, sticky="ew", pady=8)
        row += 1

        ttk.Label(main, text="Button Key Mapping", font=("", 10, "bold")).grid(
            row=row, column=0, columnspan=4, sticky="w")
        row += 1

        self.key_widgets = []  # list of (combo_vars, combo_widgets) for each button
        for btn_idx in range(4):
            ttk.Label(main, text=f"Button {btn_idx}").grid(
                row=row, column=0, sticky="w", padx=(0, 10), pady=(4, 0))

            btn_frame = ttk.Frame(main)
            btn_frame.grid(row=row, column=1, columnspan=3, sticky="ew", pady=(4, 0))

            btn_vars = []
            btn_combos = []
            for k in range(4):
                var = tk.StringVar()
                combo = ttk.Combobox(btn_frame, textvariable=var, values=list(HID_KEYS.keys()),
                                     width=14, state="normal")
                combo.pack(side=tk.LEFT, padx=1)
                combo.bind("<<ComboboxSelected>>", lambda e, bi=btn_idx: self._on_key_change(bi))
                btn_vars.append(var)
                btn_combos.append(combo)

            ttk.Button(btn_frame, text="Clear", width=5,
                       command=lambda bi=btn_idx: self._clear_btn(bi)).pack(side=tk.LEFT, padx=3)

            self.key_widgets.append((btn_vars, btn_combos))
            row += 1

        # --- Actions ---
        ttk.Separator(main, orient="horizontal").grid(
            row=row, column=0, columnspan=4, sticky="ew", pady=8)
        row += 1

        action_frame = ttk.Frame(main)
        action_frame.grid(row=row, column=0, columnspan=4, sticky="ew")
        ttk.Button(action_frame, text="Read Config", command=self._read_config).pack(side=tk.LEFT, padx=2)
        ttk.Button(action_frame, text="Write Config", command=self._write_config).pack(side=tk.LEFT, padx=2)
        row += 1

        # --- Log ---
        ttk.Label(main, text="Log", font=("", 10, "bold")).grid(
            row=row, column=0, columnspan=4, sticky="w", pady=(8, 2))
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

    @staticmethod
    def _validate_byte(val: str) -> bool:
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

    # RP2040 USB VID/PID pairs
    RP2040_IDS = {
        (0x2E8A, None),  # Raspberry Pi RP2040 (any PID)
        (0x239A, None),  # Adafruit RP2040 (any PID)
    }

    def _refresh_ports(self):
        all_ports = list(serial.tools.list_ports.comports())
        rp2040_ports = []
        other_ports = []

        for p in all_ports:
            is_rp2040 = False
            # Check by VID
            if p.vid is not None:
                for vid, pid in self.RP2040_IDS:
                    if p.vid == vid and (pid is None or p.pid == pid):
                        is_rp2040 = True
                        break
            # Check by description as fallback
            if not is_rp2040 and p.description:
                desc_lower = p.description.lower()
                if any(kw in desc_lower for kw in ("rp2040", "adafruit rp2", "pico")):
                    is_rp2040 = True

            if is_rp2040:
                rp2040_ports.append(p.device)
            else:
                other_ports.append(p.device)

        # RP2040 ports first, then others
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
            messagebox.showwarning("Warning", "Please select a serial port.")
            return

        try:
            self.ser = serial.Serial(port, 115200, timeout=0.1)
            time.sleep(0.3)  # Wait for DTR to propagate
            self.connect_btn.configure(text="Disconnect")
            self.status_lbl.configure(text="Connected", foreground="green")
            self._log(f"Connected to {port} (DTR enabled)", "blue")
            self._log("Device entered config mode", "blue")
        except Exception as e:
            self._log(f"Connection failed: {e}", "red")
            messagebox.showerror("Error", f"Failed to open {port}:\n{e}")

    def _disconnect(self):
        if self.ser:
            port = self.ser.port
            self.ser.close()
            self.ser = None
            self.connect_btn.configure(text="Connect")
            self.status_lbl.configure(text="Disconnected", foreground="gray")
            self._log(f"Disconnected from {port} (DTR released)", "blue")
            self._log("Device exited config mode, new config active", "blue")

    # ---- Key Mapping ----

    def _on_key_change(self, btn_idx: int):
        """Update self.btn_keys from UI widgets."""
        vars_list, _ = self.key_widgets[btn_idx]
        self.btn_keys[btn_idx] = [v.get() for v in vars_list if v.get()]

    def _clear_btn(self, btn_idx: int):
        vars_list, _ = self.key_widgets[btn_idx]
        for v in vars_list:
            v.set("")
        self.btn_keys[btn_idx] = []

    # ---- Protocol Operations ----

    def _send_and_receive(self, cmd: int, payload: bytes) -> tuple:
        """Send a frame and wait for response. Returns (cmd, payload)."""
        if not self.ser:
            self._log("Not connected to device", "red")
            return (None, None)

        frame = build_frame(cmd, payload)
        self.ser.reset_input_buffer()
        self.ser.write(frame)

        return read_frame(self.ser, timeout=3.0)

    def _read_config(self):
        if not self.ser:
            self._log("Not connected to device", "red")
            return

        self._log("Sending CONFIG_GET...", "blue")
        cmd, payload = self._send_and_receive(CMD_CONFIG_GET, b"")

        if cmd is None:
            self._log("No response from device", "red")
            return

        if cmd == CMD_CONFIG_SET:
            self._parse_config_response(payload)
            self._log("Config loaded from device", "green")
        else:
            self._log(f"Unexpected response: cmd=0x{cmd:02X}", "red")

    def _parse_config_response(self, payload: bytes):
        if len(payload) < 6:
            self._log("Invalid config response (too short)", "red")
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
                v.set(keys[i] if i < len(keys) else "")

    def _write_config(self):
        if not self.ser:
            self._log("Not connected to device", "red")
            return

        # Gather from UI
        for btn_idx in range(4):
            self._on_key_change(btn_idx)

        try:
            binterval = int(self.interval_var.get())
        except ValueError:
            self._log("Invalid bInterval value", "red")
            return

        if binterval < 1 or binterval > 255:
            self._log("bInterval must be 1-255", "red")
            return

        try:
            debounce = int(self.debounce_var.get())
        except ValueError:
            self._log("Invalid debounce value", "red")
            return

        if debounce < 1 or debounce > 255:
            self._log("Debounce must be 1-255", "red")
            return

        payload = bytes([binterval, debounce])
        for btn_idx in range(4):
            keys = self.btn_keys[btn_idx]
            if len(keys) > 4:
                self._log(f"Button {btn_idx}: max 4 keys allowed", "red")
                return
            payload += bytes([len(keys)])
            for kname in keys:
                kc = HID_KEYS.get(kname)
                if kc is None:
                    self._log(f"Unknown key: {kname}", "red")
                    return
                payload += bytes([kc])

        self._log(f"Sending CONFIG_SET (bInterval={binterval})...", "blue")
        cmd, resp_payload = self._send_and_receive(CMD_CONFIG_SET, payload)

        if cmd is None:
            self._log("No response from device", "red")
            return

        if cmd == CMD_ACK:
            self._log("Config written successfully", "green")
        elif cmd == CMD_NAK:
            err_code = resp_payload[0] if resp_payload else 0
            msg = NAK_MSG.get(err_code, f"Unknown error 0x{err_code:02X}")
            self._log(f"Device rejected config: {msg}", "red")
        else:
            self._log(f"Unexpected response: cmd=0x{cmd:02X}", "red")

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