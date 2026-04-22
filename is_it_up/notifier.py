from __future__ import annotations

import logging
import subprocess
import sys

log = logging.getLogger(__name__)

APP_NAME = "Is It Up"


def notify(title: str, message: str) -> None:
    try:
        if sys.platform == "darwin":
            _notify_macos(title, message)
        else:
            _notify_plyer(title, message)
    except Exception as exc:
        log.warning("notification failed (%s): %s — %s", exc, title, message)


def _notify_macos(title: str, message: str) -> None:
    script = (
        f'display notification {_applescript_quote(message)} '
        f'with title {_applescript_quote(APP_NAME)} '
        f'subtitle {_applescript_quote(title)}'
    )
    subprocess.run(
        ["osascript", "-e", script],
        check=True,
        capture_output=True,
        timeout=5,
    )


def _notify_plyer(title: str, message: str) -> None:
    from plyer import notification

    notification.notify(title=title, message=message, app_name=APP_NAME)


def _applescript_quote(s: str) -> str:
    escaped = s.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
