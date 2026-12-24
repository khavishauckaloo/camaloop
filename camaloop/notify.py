# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""Desktop notifications, through whatever this desktop has."""

from __future__ import annotations

import shutil
import subprocess


def _command(title: str, body: str):
    if shutil.which("notify-send"):
        return ["notify-send", "--app-name=Camaloop", "--icon=camaloop", title, body]
    if shutil.which("gdbus"):
        return [
            "gdbus", "call", "--session",
            "--dest", "org.freedesktop.Notifications",
            "--object-path", "/org/freedesktop/Notifications",
            "--method", "org.freedesktop.Notifications.Notify",
            "Camaloop", "0", "camaloop", title, body, "[]", "{}", "5000",
        ]
    return None


def send(title: str, body: str = "") -> bool:
    """Show a notification. False when there is no way to, never an error."""
    command = _command(title, body)
    if command is None:
        return False
    try:
        return subprocess.run(command, capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
