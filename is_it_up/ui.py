from __future__ import annotations

import logging
import queue
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .config import Machine, load_config
from .notifier import notify
from .pinger import PingResult, Poller

log = logging.getLogger(__name__)

CONFIG_PATH = Path("config.toml")
QUEUE_POLL_MS = 250

COLOR_UP = "#22c55e"
COLOR_DOWN = "#ef4444"
COLOR_UNKNOWN = "#6b7280"

BG = "#1e1e2e"
CARD_BG = "#2b2d42"


class MachineRow(QFrame):
    def __init__(self, parent: QWidget, machine: Machine) -> None:
        super().__init__(parent)
        self.machine = machine
        self.setObjectName("machineRow")
        self.setStyleSheet(f"""
            QFrame#machineRow {{ background-color: {CARD_BG}; border-radius: 8px; }}
            QFrame#machineRow QLabel {{ background: transparent; border: none; }}
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        self._dot = QLabel("●")
        dot_font = QFont()
        dot_font.setPointSize(16)
        self._dot.setFont(dot_font)
        self._dot.setStyleSheet(f"color: {COLOR_UNKNOWN};")
        self._dot.setFixedWidth(24)
        self._dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._dot)

        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)
        info_layout.setContentsMargins(0, 0, 0, 0)

        self._alias = QLabel(machine.alias)
        alias_font = QFont()
        alias_font.setPointSize(10)
        alias_font.setBold(True)
        self._alias.setFont(alias_font)
        self._alias.setStyleSheet("color: #ffffff;")
        info_layout.addWidget(self._alias)

        host_text = machine.host
        if machine.alert:
            host_text += "  •  alerts on"
        self._host = QLabel(host_text)
        host_font = QFont()
        host_font.setPointSize(8)
        self._host.setFont(host_font)
        self._host.setStyleSheet("color: #9ca3af;")
        info_layout.addWidget(self._host)

        layout.addLayout(info_layout)
        layout.addStretch()

        self._status = QLabel("checking…")
        status_font = QFont()
        status_font.setPointSize(9)
        self._status.setFont(status_font)
        self._status.setStyleSheet("color: #9ca3af;")
        self._status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._status)

    def update_state(self, up: bool, checked_at: datetime) -> None:
        color = COLOR_UP if up else COLOR_DOWN
        self._dot.setStyleSheet(f"color: {color};")
        label = "Up" if up else "Down"
        self._status.setText(f"{label}  ·  {checked_at.strftime('%H:%M:%S')}")


class _MainWindow(QMainWindow):
    def __init__(self, on_close) -> None:
        super().__init__()
        self._on_close = on_close

    def closeEvent(self, event) -> None:
        self._on_close()
        event.accept()


class App:
    def __init__(self) -> None:
        logging.basicConfig(level=logging.INFO)

        self._machines = load_config(CONFIG_PATH)
        self._by_host = {m.host: m for m in self._machines}
        self._previous_up: dict[str, bool] = {}

        self._app = QApplication.instance() or QApplication([])
        self._app.setStyle("Fusion")

        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(BG))
        palette.setColor(QPalette.ColorRole.WindowText, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.Base, QColor("#181825"))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(BG))
        palette.setColor(QPalette.ColorRole.Text, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.Button, QColor(CARD_BG))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor("#ffffff"))
        self._app.setPalette(palette)

        window_height = min(700, 100 + 72 * len(self._machines))

        self._window = _MainWindow(self._cleanup)
        self._window.setWindowTitle("Is It Up")
        self._window.resize(460, window_height)
        self._window.setMinimumSize(380, 160)
        self._window.setStyleSheet(f"QMainWindow {{ background-color: {BG}; }}")

        central = QWidget()
        central.setStyleSheet(f"background-color: {BG};")
        self._window.setCentralWidget(central)

        outer = QVBoxLayout(central)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(8)

        header = QLabel("Machines")
        header_font = QFont()
        header_font.setPointSize(11)
        header_font.setBold(True)
        header.setFont(header_font)
        header.setStyleSheet("color: #ffffff; padding: 4px 0;")
        outer.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background-color: transparent; border: none; }}
            QWidget#scrollContents {{ background-color: transparent; }}
            QScrollBar:vertical {{ background: {CARD_BG}; width: 8px; border-radius: 4px; }}
            QScrollBar::handle:vertical {{ background: #6b7280; border-radius: 4px; min-height: 20px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        """)

        scroll_contents = QWidget()
        scroll_contents.setObjectName("scrollContents")
        scroll_layout = QVBoxLayout(scroll_contents)
        scroll_layout.setContentsMargins(0, 0, 4, 0)
        scroll_layout.setSpacing(6)

        self._rows: dict[str, MachineRow] = {}
        for machine in self._machines:
            row = MachineRow(scroll_contents, machine)
            scroll_layout.addWidget(row)
            self._rows[machine.host] = row

        scroll_layout.addStretch()
        scroll.setWidget(scroll_contents)
        outer.addWidget(scroll)

        self._queue: queue.Queue[PingResult] = queue.Queue()
        self._poller = Poller(self._machines, self._queue)

        self._timer = QTimer()
        self._timer.setInterval(QUEUE_POLL_MS)
        self._timer.timeout.connect(self._drain_queue)

    def run(self) -> None:
        self._poller.start()
        self._timer.start()
        self._window.show()
        self._app.exec()

    def _drain_queue(self) -> None:
        try:
            while True:
                result = self._queue.get_nowait()
                self._apply_result(result)
        except queue.Empty:
            pass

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

    def _cleanup(self) -> None:
        self._timer.stop()
        self._poller.stop()
