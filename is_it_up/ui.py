from __future__ import annotations

import logging
import queue
from datetime import datetime
from pathlib import Path

import customtkinter as ctk

from .config import Machine, load_config
from .notifier import notify
from .pinger import PingResult, Poller

log = logging.getLogger(__name__)

CONFIG_PATH = Path("config.toml")
QUEUE_POLL_MS = 250

COLOR_UP = "#22c55e"
COLOR_DOWN = "#ef4444"
COLOR_UNKNOWN = "#6b7280"


class MachineRow(ctk.CTkFrame):
    def __init__(self, parent: ctk.CTkBaseClass, machine: Machine) -> None:
        super().__init__(parent, corner_radius=8)
        self.machine = machine

        self.columnconfigure(2, weight=1)

        self._dot = ctk.CTkLabel(
            self,
            text="●",
            text_color=COLOR_UNKNOWN,
            font=ctk.CTkFont(size=20),
            width=24,
        )
        self._dot.grid(row=0, column=0, rowspan=2, padx=(12, 8), pady=8)

        self._alias = ctk.CTkLabel(
            self,
            text=machine.alias,
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w",
        )
        self._alias.grid(row=0, column=1, sticky="w", padx=(0, 8), pady=(8, 0))

        host_text = machine.host
        if machine.alert:
            host_text += "  •  alerts on"
        self._host = ctk.CTkLabel(
            self,
            text=host_text,
            font=ctk.CTkFont(size=11),
            text_color="gray70",
            anchor="w",
        )
        self._host.grid(row=1, column=1, sticky="w", padx=(0, 8), pady=(0, 8))

        self._status = ctk.CTkLabel(
            self,
            text="checking…",
            font=ctk.CTkFont(size=12),
            text_color="gray70",
            anchor="e",
        )
        self._status.grid(row=0, column=2, rowspan=2, sticky="e", padx=(8, 12))

    def update_state(self, up: bool, checked_at: datetime) -> None:
        self._dot.configure(text_color=COLOR_UP if up else COLOR_DOWN)
        label = "Up" if up else "Down"
        self._status.configure(text=f"{label}  ·  {checked_at.strftime('%H:%M:%S')}")


class App:
    def __init__(self) -> None:
        logging.basicConfig(level=logging.INFO)

        self._machines = load_config(CONFIG_PATH)
        self._by_host = {m.host: m for m in self._machines}
        self._previous_up: dict[str, bool] = {}

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._root = ctk.CTk()
        self._root.title("Is It Up")
        self._root.geometry("460x" + str(min(700, 80 + 68 * len(self._machines))))
        self._root.minsize(380, 160)
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)

        container = ctk.CTkScrollableFrame(self._root, label_text="Machines")
        container.pack(fill="both", expand=True, padx=12, pady=12)
        container.columnconfigure(0, weight=1)

        self._rows: dict[str, MachineRow] = {}
        for i, machine in enumerate(self._machines):
            row = MachineRow(container, machine)
            row.grid(row=i, column=0, sticky="ew", pady=4)
            self._rows[machine.host] = row

        self._queue: queue.Queue[PingResult] = queue.Queue()
        self._poller = Poller(self._machines, self._queue)

    def run(self) -> None:
        self._poller.start()
        self._root.after(QUEUE_POLL_MS, self._drain_queue)
        self._root.mainloop()

    def _drain_queue(self) -> None:
        try:
            while True:
                result = self._queue.get_nowait()
                self._apply_result(result)
        except queue.Empty:
            pass
        finally:
            self._root.after(QUEUE_POLL_MS, self._drain_queue)

    def _apply_result(self, result: PingResult) -> None:
        row = self._rows.get(result.host)
        if row is None:
            return
        row.update_state(result.up, result.checked_at)

        machine = self._by_host[result.host]
        previous = self._previous_up.get(result.host)
        self._previous_up[result.host] = result.up

        if machine.alert and previous is not None and previous != result.up:
            if result.up:
                notify(f"{machine.alias} is back UP", machine.host)
            else:
                notify(f"{machine.alias} is DOWN", machine.host)

    def _on_close(self) -> None:
        self._poller.stop()
        self._root.destroy()
