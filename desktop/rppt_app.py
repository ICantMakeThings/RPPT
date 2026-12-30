#!/usr/bin/env python3
"""
RPPT, a CB Radio Channel Switcher (control your CB radio via Windows or Linux!)

Requires: Python 3.8+ and pyserial   ->   pip install pyserial
"""

from __future__ import annotations

import ctypes
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox
from tkinter import font as tkfont

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print("The 'pyserial' package is not found.  Install it with:\n"
          "    pip install pyserial")
    raise SystemExit(1)

APP_NAME = "RPPT"
CHANNELS = 40 

BG       = "#14161b"   
PANEL    = "#1f242c"  
PANEL_HI = "#2b323d"  
FG       = "#e8eaed"  
MUTED    = "#98a1ab"   
UP_CLR   = "#3fd45f"
DOWN_CLR = "#ff7a45"
CH_CLR   = "#ffd166"   
OK_CLR   = "#3fd45f"
BAD_CLR  = "#ff5c5c"
WARN_CLR = "#ffc247"

def config_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / APP_NAME / "settings.json"

DEFAULTS = {
    "port": "",
    "baud": 115200,
    "start_channel": 12,
    "remember_channel": True,
    "last_channel": 12,
}

def load_settings() -> dict:
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(config_path().read_text(encoding="utf-8")))
    except Exception:
        pass
    try:
        s["baud"] = int(s.get("baud") or 115200)
    except (TypeError, ValueError):
        s["baud"] = 115200
    for key in ("start_channel", "last_channel"):
        try:
            s[key] = int(s.get(key) or 12)
        except (TypeError, ValueError):
            s[key] = 12
        s[key] = min(CHANNELS, max(1, s[key]))
    s["remember_channel"] = bool(s.get("remember_channel"))
    return s

def save_settings(s: dict) -> None:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(s, indent=2), encoding="utf-8")


class SerialWorker(threading.Thread):
    """
        ("connected", port) | ("disconnected", None) | ("line", text)
    """

    def __init__(self, events):
        super().__init__(daemon=True)
        self.events = events
        self.lock = threading.Lock()
        self.ser = None
        self.connected_port = ""
        self.verified = False
        self.wanted_port = ""
        self.wanted_baud = 115200
        self.next_try = 0.0
        self.last_ping = 0.0
        self.last_pong = 0.0
        self.stop_flag = False

    def configure(self, port: str, baud: int) -> None:
        with self.lock:
            self.wanted_port = port or ""
            self.wanted_baud = int(baud)
            if self.ser is not None and (
                self.ser.port != self.wanted_port
                or self.ser.baudrate != self.wanted_baud
            ):
                self._close()
            self.next_try = 0.0

    def send(self, cmd: str) -> bool:
        with self.lock:
            if self.ser is None or not self.verified:
                return False
            try:
                self.ser.write((cmd + "\n").encode("ascii"))
                return True
            except OSError:
                self._close()
                return False

    def is_connected(self) -> bool:
        with self.lock:
            return self.verified

    def stop(self) -> None:
        self.stop_flag = True

    def _close(self) -> None:
        if self.ser is not None:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
        self.connected_port = ""
        self.verified = False

    def _probe(self, port: str, baud: int,
               requested: tuple[str, int]) -> bool:
        try:
            candidate = serial.Serial(port, baud, timeout=0.2,
                                      write_timeout=0.5)
        except OSError:
            return False

        deadline = time.monotonic() + 2.5
        next_ping = 0.0
        while not self.stop_flag and time.monotonic() < deadline:
            with self.lock:
                if (self.wanted_port, self.wanted_baud) != requested:
                    candidate.close()
                    return False
            try:
                if time.monotonic() >= next_ping:
                    candidate.write(b"PING\n")
                    next_ping = time.monotonic() + 0.4
                raw = candidate.readline()
            except OSError:
                candidate.close()
                return False

            if raw.decode("ascii", "ignore").strip() == "PONG RPPT":
                with self.lock:
                    if ((self.wanted_port, self.wanted_baud) == requested
                            and self.ser is None):
                        self.ser = candidate
                        self.connected_port = port
                        self.verified = True
                        self.last_ping = time.monotonic()
                        self.last_pong = self.last_ping
                        accepted = True
                    else:
                        accepted = False
                if accepted:
                    self.events.put(("connected", port))
                    return True
                candidate.close()
                return False

        candidate.close()
        return False

    def run(self) -> None:
        while not self.stop_flag:
            with self.lock:
                port, baud = self.wanted_port, self.wanted_baud
                ser = self.ser

            if ser is None and time.monotonic() >= self.next_try:
                self.next_try = time.monotonic() + 1.0
                ports = ([port] if port else
                         [p.device for p in list_ports.comports()])
                for candidate_port in ports:
                    if self._probe(candidate_port, baud, (port, baud)):
                        break

            with self.lock:
                ser = self.ser
            if ser is not None:
                now = time.monotonic()
                if now - self.last_ping >= 2.0:
                    try:
                        ser.write(b"PING\n")
                        self.last_ping = now
                    except OSError:
                        with self.lock:
                            self._close()
                        self.events.put(("disconnected", None))
                        continue
                try:
                    raw = ser.readline()
                except OSError:
                    with self.lock:
                        self._close()
                    self.events.put(("disconnected", None))
                    continue
                if raw:
                    text = raw.decode("ascii", "ignore").strip()
                    if text == "PONG RPPT":
                        with self.lock:
                            self.last_pong = time.monotonic()
                    elif text:
                        self.events.put(("line", text))
                with self.lock:
                    expired = (self.verified
                               and time.monotonic() - self.last_pong > 6.0)
                    if expired:
                        self._close()
                if expired:
                    self.events.put(("disconnected", None))
            else:
                time.sleep(0.05)


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.settings = load_settings()
        self.channel = (self.settings["last_channel"]
                        if self.settings["remember_channel"]
                        else self.settings["start_channel"])
        self.connected_port = ""
        self.events = queue.Queue()
        self._warn_after = None
        self._ports = {}

        self.worker = SerialWorker(self.events)
        self.worker.configure(self.settings["port"], self.settings["baud"])
        self.worker.start()

        self._build_ui()
        self._bind_keys()
        self._refresh_status()

        self.root.after(100, self._poll)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        self.root.title(f"{APP_NAME} | CB PlusMinus")
        self.root.configure(bg=BG)
        self.root.minsize(640, 470)
        try:
            self.root.state("zoomed") 
        except tk.TclError:
            try:
                self.root.attributes("-zoomed", True) 
            except tk.TclError:
                pass

        self.f_caption = tkfont.Font(family="Helvetica", size=-18)
        self.f_ch      = tkfont.Font(family="Helvetica", size=-170, weight="bold")
        self.f_btn     = tkfont.Font(family="Helvetica", size=-64, weight="bold")
        self.f_status  = tkfont.Font(family="Helvetica", size=-16)
        self.f_cog     = tkfont.Font(family="Helvetica", size=-26)

        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=20, pady=(14, 0))
        tk.Label(header, text=f"{APP_NAME} · CB PlusMinus",
                 font=self.f_caption, fg=MUTED, bg=BG).pack(side="left")
        tk.Button(header, text="⚙", font=self.f_cog, bg=BG, fg=FG,
                  activebackground=BG, activeforeground=UP_CLR, bd=0,
                  cursor="hand2", takefocus=0,
                  command=self._open_settings).pack(side="right")

        mid = tk.Frame(self.root, bg=BG)
        mid.pack(fill="both", expand=True, padx=20, pady=8)
        mid.columnconfigure((0, 1), weight=1, uniform="btns")
        mid.rowconfigure(0, weight=3)
        mid.rowconfigure(1, weight=2)

        ch_box = tk.Frame(mid, bg=BG)
        ch_box.grid(row=0, column=0, columnspan=2, sticky="nsew")
        tk.Label(ch_box, text="CHANNEL", font=self.f_caption,
                 fg=MUTED, bg=BG).pack(pady=(10, 0))
        self.ch_lbl = tk.Label(ch_box, text=str(self.channel),
                               font=self.f_ch, fg=CH_CLR, bg=BG)
        self.ch_lbl.pack(expand=True)

        self.btn_down = tk.Button(
            mid, text="▼  -", font=self.f_btn, fg=DOWN_CLR, bg=PANEL,
            activebackground=PANEL_HI, activeforeground=DOWN_CLR, bd=0,
            relief="flat", cursor="hand2", takefocus=0,
            command=lambda: self.step(-1))
        self.btn_down.grid(row=1, column=0, sticky="nsew",
                           padx=(0, 10), pady=10, ipady=18)

        self.btn_up = tk.Button(
            mid, text="▲  +", font=self.f_btn, fg=UP_CLR, bg=PANEL,
            activebackground=PANEL_HI, activeforeground=UP_CLR, bd=0,
            relief="flat", cursor="hand2", takefocus=0,
            command=lambda: self.step(+1))
        self.btn_up.grid(row=1, column=1, sticky="nsew",
                         padx=(10, 0), pady=10, ipady=18)

        # status bar
        status = tk.Frame(self.root, bg=BG)
        status.pack(fill="x", padx=20, pady=(0, 14))
        self.dot = tk.Label(status, text="●", font=self.f_status,
                            fg=BAD_CLR, bg=BG)
        self.dot.pack(side="left")
        self.status_lbl = tk.Label(status, text="Starting…",
                                   font=self.f_status, fg=MUTED, bg=BG)
        self.status_lbl.pack(side="left", padx=(8, 0))

    def _bind_keys(self):
        self.root.bind("<Up>",   lambda e: self.step(+1))
        self.root.bind("<Down>", lambda e: self.step(-1))

    def step(self, delta: int):
        if not self.worker.is_connected():
            self._warn("OI NONONO...")
            return
        self.channel = (self.channel - 1 + delta) % CHANNELS + 1
        ok = self.worker.send("UP" if delta > 0 else "DOWN")
        if not ok:
            self.channel = (self.channel - 1 - delta) % CHANNELS + 1
            self._warn("con, lost. retrying…")
        self._update_channel()
        self._flash(self.btn_up if delta > 0 else self.btn_down,
                    UP_CLR if delta > 0 else DOWN_CLR)

    def _update_channel(self):
        self.ch_lbl.config(text=str(self.channel))
        self.settings["last_channel"] = self.channel
        save_settings(self.settings)

    def _flash(self, btn: tk.Button, color: str):
        btn.config(bg=color, fg="#101418")
        self.root.after(160, lambda: btn.config(bg=PANEL, fg=color))

    def _refresh_status(self):
        port = (self.connected_port or self.settings["port"]
                or "Automatic detection")
        if self.worker.is_connected():
            self.dot.config(fg=OK_CLR)
            self.status_lbl.config(text=f" {port} OK", fg=MUTED)
        elif self.settings["port"]:
            self.dot.config(fg=WARN_CLR)
            self.status_lbl.config(
                text=f" {self.settings['port']} not found...", fg=MUTED)
        else:
            self.dot.config(fg=WARN_CLR)
            self.status_lbl.config(text="Searching for RPPT...", fg=MUTED)

    def _warn(self, msg: str):
        self.status_lbl.config(text=msg, fg=BAD_CLR)
        self.dot.config(fg=BAD_CLR)
        if self._warn_after is not None:
            self.root.after_cancel(self._warn_after)
        self._warn_after = self.root.after(1800, self._refresh_status)

    def _poll(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "connected":
                    self.connected_port = data
                    self._refresh_status()
                elif kind == "disconnected":
                    self.connected_port = ""
                    self._refresh_status()
        except queue.Empty:
            pass
        self.root.after(150, self._poll)

    def _open_settings(self):
        dlg = tk.Toplevel(self.root)
        dlg.title(f"{APP_NAME} Settings")
        dlg.configure(bg=BG)
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.resizable(False, False)

        frm = tk.Frame(dlg, bg=BG)
        frm.pack(fill="both", expand=True, padx=22, pady=(18, 8))
        frm.columnconfigure(1, weight=1)

        f_lbl = tkfont.Font(family="Helvetica", size=-16)
        f_val = tkfont.Font(family="Helvetica", size=-18)

        def mklabel(r, text):
            tk.Label(frm, text=text, font=f_lbl, fg=MUTED, bg=BG)\
                .grid(row=r, column=0, sticky="w", pady=8)

        mklabel(0, "port")
        port_var = tk.StringVar()
        combo = ttk.Combobox(frm, textvariable=port_var, state="readonly",
                             font=f_val, width=34)
        combo.grid(row=0, column=1, sticky="w", padx=10)

        auto_port = "Automatic (find RPPT)"

        def refresh_ports():
            selected_port = self._ports.get(port_var.get(),
                                            self.settings["port"])
            self._ports = {f"{p.device}  ||  {p.description}": p.device
                           for p in list_ports.comports()}
            self._ports[auto_port] = ""
            combo["values"] = list(self._ports)
            port_var.set(next(
                (label for label, device in self._ports.items()
                 if device == selected_port),
                auto_port))

        tk.Button(frm, text="⟳", font=f_lbl, bg=PANEL, fg=FG, bd=0,
                  cursor="hand2", takefocus=0, command=refresh_ports)\
            .grid(row=0, column=2, padx=(10, 0), ipadx=8, ipady=2)
        refresh_ports()

        mklabel(1, "Baud rate")
        baud_var = tk.StringVar(value=str(self.settings["baud"]))
        ttk.Combobox(frm, textvariable=baud_var, state="readonly", width=10,
                     font=f_val,
                     values=["9600", "19200", "38400", "57600", "115200",
                             "230400", "460800", "921600"])\
            .grid(row=1, column=1, sticky="w", padx=10)

        mklabel(2, "Starting channel (1–40)")
        ch_var = tk.StringVar(value=str(self.settings["start_channel"]))
        ttk.Spinbox(frm, from_=1, to=CHANNELS, textvariable=ch_var,
                    width=6, font=f_val)\
            .grid(row=2, column=1, sticky="w", padx=10)

        rem_var = tk.BooleanVar(value=self.settings["remember_channel"])
        tk.Checkbutton(frm, text="Remember channel between launches",
                       variable=rem_var, font=f_lbl, fg=FG, bg=BG,
                       activebackground=BG, activeforeground=FG,
                       selectcolor=PANEL, highlightthickness=0, bd=0)\
            .grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))

        jump_var = tk.BooleanVar(value=True)
        tk.Checkbutton(frm,
                       text="On save: jump the counter to the starting channel\n"
                            "(use this to re-sync app ↔ radio)",
                       variable=jump_var, font=f_lbl, fg=FG, bg=BG,
                       activebackground=BG, activeforeground=FG,
                       selectcolor=PANEL, highlightthickness=0, bd=0)\
            .grid(row=4, column=0, columnspan=3, sticky="w", pady=(2, 0))

        def apply():
            dev = self._ports.get(port_var.get(), "")
            try:
                baud = int(baud_var.get())
                start = int(ch_var.get())
            except ValueError:
                messagebox.showerror(APP_NAME,
                                     "Baud and channel must be numbers.",
                                     parent=dlg)
                return
            if not (1 <= start <= CHANNELS):
                messagebox.showerror(APP_NAME,
                                     f"Channel must be 1–{CHANNELS}.",
                                     parent=dlg)
                return
            self.settings["port"] = dev
            self.settings["baud"] = baud
            self.settings["start_channel"] = start
            self.settings["remember_channel"] = bool(rem_var.get())
            if jump_var.get():
                self.channel = start
                self._update_channel()
            save_settings(self.settings)
            self.connected_port = ""
            self.worker.configure(dev, baud)
            self._refresh_status()
            dlg.destroy()

        btns = tk.Frame(dlg, bg=BG)
        btns.pack(fill="x", padx=22, pady=(8, 18))
        tk.Button(btns, text="Save & Apply", font=f_lbl, bg=UP_CLR,
                  fg="#101418", bd=0, cursor="hand2", takefocus=0,
                  command=apply).pack(side="right", ipadx=14, ipady=6)
        tk.Button(btns, text="Cancel", font=f_lbl, bg=PANEL, fg=FG, bd=0,
                  cursor="hand2", takefocus=0,
                  command=dlg.destroy).pack(side="right", padx=(0, 10),
                                             ipadx=14, ipady=6)

    def _on_close(self):
        self.settings["last_channel"] = self.channel
        save_settings(self.settings)
        self.worker.stop()
        self.root.destroy()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
