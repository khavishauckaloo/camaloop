# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""The uninstall window: every line of what is happening, and a progress bar.

It runs the uninstall script and reads its output, or - when the removal was
started elsewhere, by apt - follows the log that removal is writing. Either
way each line is also printed, so a terminal shows the same thing.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys

from PyQt5.QtCore import QProcess, QTimer
from PyQt5.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar,
    QPushButton, QVBoxLayout, QWidget,
)

from . import notify
from .ui import theme

# "@@STEP 2 5 Removing the menu entry"
STEP = re.compile(r"^@@STEP (\d+) (\d+) (.*)$")
# "@@END 0"
END = re.compile(r"^@@END (\d+)$")

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(PACKAGE_DIR)


def find_script() -> str:
    """The uninstall script that belongs to this copy, or '' when none does."""
    path = os.path.join(APP_DIR, "uninstall.sh")
    return path if os.path.isfile(path) else ""


def install_kind(app_dir: str = APP_DIR) -> str:
    """'deb', 'system', 'user' or 'source'."""
    if app_dir == "/usr/share/camaloop":
        return "deb"
    if app_dir == os.path.expanduser("~/.local/lib/camaloop"):
        return "user"
    if app_dir == "/usr/local/lib/camaloop":
        return "system"
    return "source"


def privilege_prefix() -> list:
    """What to put in front of a command that needs root."""
    if os.geteuid() == 0:
        return []
    if shutil.which("sudo"):
        try:
            if subprocess.run(["sudo", "-n", "true"], capture_output=True,
                              timeout=10).returncode == 0:
                return ["sudo", "-n"]
        except (OSError, subprocess.SubprocessError):
            pass
    if shutil.which("pkexec"):
        return ["pkexec"]
    raise RuntimeError(
        "Removing this copy needs root, and neither sudo nor pkexec can ask "
        "for it here. Run the uninstall from a terminal instead."
    )


def command_for(kind: str, script: str) -> list:
    """The command that removes a copy of this kind."""
    if kind not in ("deb", "system", "user"):
        raise RuntimeError(
            "This copy was not installed by Camaloop's installer or package, so "
            "there is nothing to remove. If pip installed it: pip uninstall camaloop"
        )
    command = ["bash", script, "--worker", f"--{kind}"]
    return command if kind == "user" else privilege_prefix() + command


class UninstallWindow(QWidget):
    def __init__(self, command=None, follow: str = "", purge: bool = False,
                 config_dir: str = "", echo=sys.stdout):
        super().__init__()
        self.command = command
        self.follow = follow
        self.purge = purge
        self.config_dir = config_dir
        self.echo = echo
        self.result = None          # None while running, then the exit code
        self._pending = ""
        self._position = 0
        self._process = None
        self._timer = None

        self.setWindowTitle("Uninstalling Camaloop")
        self.resize(760, 480)

        self.title = QLabel("Uninstalling Camaloop")
        self.title.setProperty("role", "heading")
        self.status = QLabel("Starting...")
        self.status.setProperty("role", "sub")
        self.status.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.close_button = QPushButton("Close")
        self.close_button.setEnabled(False)
        self.close_button.clicked.connect(self.close)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        for widget in (self.title, self.status, self.bar):
            layout.addWidget(widget)
        layout.addWidget(self.log, 1)
        layout.addLayout(row)

    # -- running -----------------------------------------------------------

    def start(self) -> None:
        notify.send("Uninstalling Camaloop", "Removal has started.")
        if self.follow:
            self._timer = QTimer(self)
            self._timer.timeout.connect(self.poll)
            self._timer.start(200)
            return
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.MergedChannels)
        self._process.readyReadStandardOutput.connect(self._read)
        self._process.finished.connect(self._ended)
        self._process.errorOccurred.connect(self._could_not_run)
        self.append("$ " + " ".join(self.command))
        self._process.start(self.command[0], self.command[1:])

    def _read(self) -> None:
        self.feed(bytes(self._process.readAllStandardOutput()).decode("utf-8", "replace"))

    def _ended(self, code: int, status=QProcess.NormalExit) -> None:
        self._read()
        self.feed("\n")
        self.finish(code if status == QProcess.NormalExit else 1)

    def _could_not_run(self, error) -> None:
        if error == QProcess.FailedToStart:
            self.append(f"Could not start {self.command[0]}.")
            self.finish(127)

    def poll(self) -> None:
        """Read whatever the followed log has gained."""
        try:
            with open(self.follow, "r", errors="replace") as handle:
                handle.seek(self._position)
                text = handle.read()
                self._position = handle.tell()
        except OSError:
            return
        self.feed(text)

    # -- showing -----------------------------------------------------------

    def feed(self, text: str) -> None:
        lines = (self._pending + text).split("\n")
        self._pending = lines.pop()
        for line in lines:
            step, end = STEP.match(line), END.match(line)
            if step:
                index, total = int(step[1]), max(1, int(step[2]))
                # A step announced is a step begun, not one done.
                self.bar.setValue(int(100 * (index - 1) / total))
                self.status.setText(step[3])
                self.append(f"[{index}/{total}] {step[3]}")
            elif end:
                self.finish(int(end[1]))
            elif line:
                self.append(line)

    def append(self, line: str) -> None:
        self.log.appendPlainText(line)
        if self.echo is not None:
            print(line, file=self.echo, flush=True)

    def finish(self, code: int) -> None:
        if self.result is not None:
            return
        self.result = code
        if self._timer is not None:
            self._timer.stop()
        if code == 0 and self.purge and self.config_dir:
            self.append(f"Removing your settings and saved looks: {self.config_dir}")
            shutil.rmtree(self.config_dir, ignore_errors=True)
        if code == 0:
            self.bar.setValue(100)
            self.status.setText("Camaloop has been uninstalled.")
            notify.send("Camaloop uninstalled", "Removal has finished.")
        else:
            self.status.setText(
                f"The uninstall did not finish (exit code {code}). The lines below say why."
            )
            notify.send("Camaloop uninstall failed", "Open the window for details.")
        self.append(self.status.text())
        self.close_button.setEnabled(True)

    def closeEvent(self, event) -> None:
        if self.result is None and not self.follow and self._process is not None:
            event.ignore()      # half an uninstall is worse than waiting
            return
        event.accept()


def launch_detached(purge: bool = False) -> bool:
    """Open the window in a process of its own, so the app can quit."""
    command = [sys.executable, "-m", "camaloop.uninstaller"]
    if purge:
        command.append("--purge")
    env = dict(os.environ)
    env["PYTHONPATH"] = APP_DIR + os.pathsep + env.get("PYTHONPATH", "")
    try:
        subprocess.Popen(command, env=env, start_new_session=True, cwd="/")
    except OSError:
        return False
    return True


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="camaloop-uninstall")
    parser.add_argument("--follow", default="", help="show the log of a removal")
    parser.add_argument("--purge", action="store_true", help="remove settings too")
    parser.add_argument("--script", default="", help="the uninstall script to run")
    parser.add_argument("--kind", default="", choices=["", "deb", "system", "user"])
    args = parser.parse_args(argv)

    app = QApplication.instance() or QApplication(["camaloop-uninstall"])
    theme.apply(app)
    app.setWindowIcon(theme.app_icon())

    command, problem = None, ""
    if not args.follow:
        script = args.script or find_script()
        try:
            command = command_for(args.kind or install_kind(), script)
        except RuntimeError as exc:
            problem = str(exc)

    from .core.settings import CONFIG_DIR

    window = UninstallWindow(command, args.follow, args.purge, CONFIG_DIR)
    window.show()
    if problem:
        window.append(problem)
        window.finish(1)
    else:
        window.start()
    app.exec_()
    return window.result if window.result is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
