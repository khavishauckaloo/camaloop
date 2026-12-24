# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""The command line, notifications and the uninstall window."""

import io
import os
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import _support

from camaloop import app, notify, uninstaller
from camaloop.core import loopback, screen, v4l2


def quietly(function, *args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        result = function(*args)
    return result, out.getvalue(), err.getvalue()


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.qt = _support.qapp()

    def test_listing_devices(self):
        _, out, _ = quietly(app.main, ["--list-devices"])
        self.assertTrue(out)
        devices = [
            v4l2.VideoDevice(path="/dev/video0", index=0, card="Cam", driver="uvc"),
            v4l2.VideoDevice(path="/dev/video1", index=1, card="V",
                             driver="v4l2loopback", accessible=False, error="denied"),
        ]
        with mock.patch.object(v4l2, "list_devices", return_value=devices):
            _, out, _ = quietly(app.main, ["--list-devices"])
        self.assertIn("cannot open: denied", out)
        self.assertIn("1 virtual camera(s)", out)
        with mock.patch.object(v4l2, "list_devices", return_value=[]):
            self.assertIn("No video devices", quietly(app.main, ["--list-devices"])[1])

    def test_check_with_and_without_the_tools_folder(self):
        with mock.patch("runpy.run_path"), mock.patch.object(sys, "argv", ["x"]):
            self.assertEqual(app.main(["--check"]), 0)
        with mock.patch("runpy.run_path", side_effect=SystemExit(3)), \
                mock.patch.object(sys, "argv", ["x"]):
            self.assertEqual(app.main(["--check"]), 3)
        with mock.patch.object(app.os.path, "isfile", return_value=False), \
                mock.patch.object(screen, "backends", return_value=[]), \
                mock.patch.object(loopback, "environment_report", return_value="env"):
            result, out, _ = quietly(app.main, ["--check"])
        self.assertEqual(result, 0)
        self.assertIn("screen capture: none", out)

    def test_not_linux(self):
        with mock.patch.object(app.platform, "system", return_value="Plan9"):
            result, _, err = quietly(app.main, [])
        self.assertEqual(result, 1)
        self.assertIn("only runs on Linux", err)

    def test_uninstall_flag(self):
        with mock.patch.object(uninstaller, "install_kind", return_value="source"):
            result, _, err = quietly(app.main, ["--uninstall"])
        self.assertEqual(result, 1)
        self.assertIn("nothing to remove", err)
        with mock.patch.object(uninstaller, "install_kind", return_value="user"), \
                mock.patch.object(app.os, "execvp") as execvp:
            app.main(["--uninstall"])
        self.assertEqual(execvp.call_args[0][1][-1], "--user")

    def test_missing_libraries_are_explained(self):
        real = __import__

        def missing(name, *args, **kwargs):
            if name == "cv2":
                raise ImportError
            return real(name, *args, **kwargs)

        for other in ("/usr/bin/python3", ""):
            err = io.StringIO()
            with mock.patch("builtins.__import__", missing), redirect_stderr(err), \
                    mock.patch.object(app, "_other_interpreter_with_deps",
                                      return_value=other):
                with self.assertRaises(SystemExit):
                    app._check_dependencies()
            self.assertIn("OpenCV", err.getvalue())

    def test_looking_for_another_interpreter(self):
        with mock.patch.object(app.sys, "executable", "/opt/python"), \
                mock.patch.object(app.os.path, "isfile", return_value=True):
            for result, expected in ((mock.Mock(returncode=0), "/usr/bin/python3"),
                                     (mock.Mock(returncode=1), "")):
                with mock.patch("subprocess.run", return_value=result):
                    self.assertEqual(app._other_interpreter_with_deps(), expected)
            with mock.patch("subprocess.run", side_effect=OSError):
                self.assertEqual(app._other_interpreter_with_deps(), "")

    def test_the_window_opens(self):
        from PyQt5 import QtWidgets

        from camaloop.ui import main_window, theme

        for flags, settings in ((["--tray"], {"lock_window": False}),
                                ([], {"lock_window": True}),
                                ([], {"lock_window": False})):
            window = mock.Mock(_tray=object())
            window.settings = dict(settings, start_minimised=False)
            fake = mock.Mock()
            fake.return_value.exec_.return_value = 0
            with mock.patch.object(QtWidgets, "QApplication", fake), \
                    mock.patch.object(theme, "apply"), \
                    mock.patch.object(theme, "app_icon"), \
                    mock.patch.object(main_window, "MainWindow", return_value=window):
                self.assertEqual(app.main(flags), 0)


class Notifications(unittest.TestCase):
    def test_whatever_the_desktop_has(self):
        ok = mock.Mock(returncode=0)
        for found, program in (("notify-send", "notify-send"), ("gdbus", "gdbus")):
            with mock.patch.object(notify.shutil, "which",
                                   side_effect=lambda n: n if n == found else None), \
                    mock.patch.object(notify.subprocess, "run",
                                      return_value=ok) as run:
                self.assertTrue(notify.send("Title", "Body"))
                self.assertEqual(run.call_args[0][0][0], program)
        with mock.patch.object(notify.shutil, "which", return_value=None):
            self.assertFalse(notify.send("Title"))
        with mock.patch.object(notify.shutil, "which", return_value="x"), \
                mock.patch.object(notify.subprocess, "run", side_effect=OSError):
            self.assertFalse(notify.send("Title"))


class Deciding(unittest.TestCase):
    def test_what_kind_of_install(self):
        home = os.path.expanduser("~/.local/lib/camaloop")
        for path, kind in (("/usr/share/camaloop", "deb"), (home, "user"),
                           ("/usr/local/lib/camaloop", "system"), ("/src", "source")):
            self.assertEqual(uninstaller.install_kind(path), kind)
        self.assertTrue(uninstaller.find_script().endswith("uninstall.sh"))
        with mock.patch.object(uninstaller, "APP_DIR", "/nowhere"):
            self.assertEqual(uninstaller.find_script(), "")

    def prefix(self, uid=1000, found=(), result=None, error=None):
        with mock.patch.object(uninstaller.os, "geteuid", return_value=uid), \
                mock.patch.object(uninstaller.shutil, "which",
                                  side_effect=lambda n: n if n in found else None), \
                mock.patch.object(uninstaller.subprocess, "run",
                                  return_value=result, side_effect=error):
            return uninstaller.privilege_prefix()

    def test_how_root_is_reached(self):
        self.assertEqual(self.prefix(uid=0), [])
        self.assertEqual(self.prefix(found=("sudo",), result=mock.Mock(returncode=0)),
                         ["sudo", "-n"])
        self.assertEqual(self.prefix(found=("sudo", "pkexec"),
                                     result=mock.Mock(returncode=1)), ["pkexec"])
        self.assertEqual(self.prefix(found=("sudo", "pkexec"), error=OSError),
                         ["pkexec"])
        with self.assertRaises(RuntimeError):
            self.prefix()

    def test_the_command(self):
        self.assertEqual(uninstaller.command_for("user", "u.sh"),
                         ["bash", "u.sh", "--worker", "--user"])
        with mock.patch.object(uninstaller, "privilege_prefix", return_value=["P"]):
            self.assertEqual(uninstaller.command_for("deb", "u.sh")[0], "P")
        with self.assertRaises(RuntimeError):
            uninstaller.command_for("source", "u.sh")

    def test_launching(self):
        with mock.patch.object(uninstaller.subprocess, "Popen") as popen:
            self.assertTrue(uninstaller.launch_detached(purge=True))
        self.assertIn("--purge", popen.call_args[0][0])
        with mock.patch.object(uninstaller.subprocess, "Popen", side_effect=OSError):
            self.assertFalse(uninstaller.launch_detached())


class Window(unittest.TestCase):
    def setUp(self):
        self.qt = _support.qapp()
        patcher = mock.patch.object(uninstaller.notify, "send")
        self.sent = patcher.start()
        self.addCleanup(patcher.stop)

    def wait(self, window):
        deadline = time.time() + 10
        while window.result is None and time.time() < deadline:
            self.qt.processEvents()
            time.sleep(0.01)
        return window.result

    def window(self, script, **kwargs):
        echo = io.StringIO()
        window = uninstaller.UninstallWindow(["bash", "-c", script], echo=echo, **kwargs)
        window.start()
        return window, echo

    def test_steps_move_the_bar_and_settings_are_purged(self):
        config = os.path.join(_support.SCRATCH, "purge-me")
        os.makedirs(config)
        window, echo = self.window(
            "echo '@@STEP 1 2 First'; echo removed; echo '@@STEP 2 2 Second'",
            purge=True, config_dir=config)
        self.assertEqual(self.wait(window), 0)
        self.assertEqual(window.bar.value(), 100)
        self.assertFalse(os.path.exists(config))
        self.assertIn("[2/2] Second", echo.getvalue())
        self.assertIn("removed", window.log.toPlainText())
        self.assertTrue(window.close_button.isEnabled())
        self.assertEqual(self.sent.call_count, 2)
        window.finish(1)
        self.assertEqual(window.result, 0)
        self.assertTrue(window.close())

    def test_failure_is_said(self):
        window, _ = self.window("echo '@@STEP 2 2 x'; exit 3")
        self.assertEqual(self.wait(window), 3)
        self.assertIn("exit code 3", window.status.text())

    def test_a_command_that_cannot_start(self):
        window = uninstaller.UninstallWindow(["/no/such"], echo=None)
        window.start()
        self.assertEqual(self.wait(window), 127)

    def test_it_will_not_close_half_way(self):
        window, _ = self.window("sleep 0.4")
        window.show()
        self.assertFalse(window.close())
        self.wait(window)
        self.assertTrue(window.close())

    def test_following_a_log(self):
        log = os.path.join(_support.SCRATCH, "follow.log")
        window = uninstaller.UninstallWindow(follow=log, echo=None)
        window.start()
        window.poll()                       # not there yet
        with open(log, "w") as fh:
            fh.write("@@STEP 1 2 Removing\n@@EN")
        window.poll()
        self.assertIsNone(window.result)
        with open(log, "a") as fh:
            fh.write("D 0\n")
        self.assertEqual(self.wait(window), 0)

    def test_main(self):
        def run(argv, command=None):
            with mock.patch.object(uninstaller.QApplication, "exec_",
                                   return_value=0), \
                    mock.patch.object(uninstaller.UninstallWindow, "start") as start, \
                    mock.patch.object(uninstaller, "command_for", **(command or {})), \
                    redirect_stdout(io.StringIO()):
                return uninstaller.main(argv), start

        self.assertEqual(run(["--follow", "/x"])[0], 0)
        self.assertEqual(run(["--kind", "user", "--script", "s"])[0], 0)
        result, start = run([], {"side_effect": RuntimeError("nothing")})
        self.assertEqual(result, 1)
        start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
