# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""Every change to a virtual camera, with the root commands only recorded."""

import subprocess
import unittest
from unittest import mock

import _support                                              # noqa: F401

from camaloop.core import loopback
from camaloop.core.loopback import LoopbackError, VirtualCamera


def camera(index=10, label="Cam", in_use=False):
    return VirtualCamera(f"/dev/video{index}", index, label, in_use)


class Base(unittest.TestCase):
    def patch(self, name, **kwargs):
        patcher = mock.patch.object(loopback, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def setUp(self):
        self.root = self.patch("_run_privileged", return_value=(0, "done"))
        self.loaded = self.patch("module_loaded", return_value=True)
        self.dynamic = self.patch("supports_dynamic_devices", return_value=True)
        self.ctl = self.patch("ctl_path", return_value="/usr/bin/v4l2loopback-ctl")
        self.cameras = self.patch("list_cameras", return_value=[])
        patcher = mock.patch.object(loopback.v4l2, "list_devices", return_value=[])
        self.addCleanup(patcher.stop)
        self.devices = patcher.start()

    def command(self):
        return self.root.call_args[0][0]


class Lifecycle(Base):
    def test_create_live(self):
        made = loopback.create_camera('My, "Cam"', index=12)
        self.assertEqual(self.command()[1], "add")
        self.assertEqual(made.label, "My Cam")

    def test_create_loads_the_module(self):
        self.loaded.return_value = False
        loopback.create_camera("A")
        self.assertIn("devices=1", self.command())

    def test_create_by_reload(self):
        self.dynamic.return_value = False
        self.cameras.return_value = [camera(10, "Old")]
        loopback.create_camera("New", index=11)
        self.assertIn("card_label=Old,New", self.command()[2])

    def test_a_taken_number_is_refused(self):
        self.devices.return_value = [mock.Mock(index=10)]
        with self.assertRaises(LoopbackError):
            loopback.create_camera("A", index=10)
        self.assertEqual(loopback.next_free_index(), 11)

    def test_delete(self):
        with self.assertRaises(LoopbackError):
            loopback.delete_camera(camera(in_use=True))
        loopback.delete_camera(camera())
        self.assertEqual(self.command()[1], "delete")

    def test_delete_by_reload(self):
        self.dynamic.return_value = False
        self.cameras.return_value = [camera(10), camera(11, "B")]
        loopback.delete_camera(camera(10))
        self.assertIn("devices=1", self.command()[2])
        self.cameras.return_value = [camera(10)]
        loopback.delete_camera(camera(10))
        self.assertIn("-r", self.command())

    def test_reload_refuses_while_in_use(self):
        self.cameras.return_value = [camera(in_use=True)]
        with self.assertRaises(LoopbackError):
            loopback._reload_with([camera()], True, 4, "x")

    def test_rename(self):
        for bad in ((camera(), "  "), (camera(in_use=True), "Other")):
            with self.assertRaises(LoopbackError):
                loopback.rename_camera(*bad)
        same = camera()
        self.assertIs(loopback.rename_camera(same, "Cam"), same)
        self.assertEqual(loopback.rename_camera(same, "Other").label, "Other")

    def test_found_again_after_creation(self):
        real = camera(10, "Real")
        self.cameras.return_value = [real]
        self.assertIs(loopback._find_camera(10, "x"), real)


class Tuning(Base):
    def test_fps_caps_and_placeholder(self):
        loopback.set_fps(camera(), 30)
        self.assertEqual(self.command()[1], "set-fps")
        loopback.set_caps(camera(), 640, 480)
        self.assertIn("YU12:640x480", self.command()[2])
        self.assertIn("||", self.command()[2])
        self.assertIn("pic.png", loopback.set_placeholder_image(camera(), "/a/pic.png"))

    def test_all_need_the_control_tool(self):
        self.ctl.return_value = None
        for call, args in ((loopback.set_fps, (30,)), (loopback.set_caps, (1, 1)),
                           (loopback.set_placeholder_image, ("x",))):
            with self.assertRaises(LoopbackError):
                call(camera(), *args)

    def test_module_load_and_unload(self):
        self.assertEqual(loopback.load_module(2), "done")
        self.assertIn("devices=2", self.command())
        loopback.unload_module()
        self.assertIn("-r", self.command())

    def test_persisting(self):
        loopback.make_persistent([camera()])
        self.assertIn("modprobe.d", self.command()[-1])

    def test_the_report_says_what_is_there(self):
        self.patch("module_version", return_value="0.13")
        installed = self.patch("module_installed", return_value=True)
        self.assertIn("loaded 0.13", loopback.environment_report())
        self.loaded.return_value = False
        self.assertIn("not loaded", loopback.environment_report())
        installed.return_value = False
        self.dynamic.return_value = False
        for found, words in (("pkexec", "pkexec"), ("sudo", "sudo"), (None, "none found")):
            with mock.patch.object(loopback.os, "geteuid", return_value=1000), \
                    mock.patch.object(loopback.shutil, "which",
                                      side_effect=lambda n: n if n == found else None):
                self.assertIn(words, loopback.environment_report())
        with mock.patch.object(loopback.os, "geteuid", return_value=0):
            self.assertIn("root", loopback.environment_report())


class Probing(unittest.TestCase):
    def test_module_state(self):
        with mock.patch.object(loopback.os.path, "isdir", return_value=True):
            self.assertTrue(loopback.module_installed())
        with mock.patch.object(loopback, "module_loaded", return_value=False):
            with mock.patch.object(loopback.subprocess, "run",
                                   return_value=mock.Mock(returncode=0)):
                self.assertTrue(loopback.module_installed())
            with mock.patch.object(loopback.subprocess, "run", side_effect=OSError):
                self.assertFalse(loopback.module_installed())
        self.assertIsInstance(loopback.module_version(), str)
        with mock.patch("builtins.open", mock.mock_open(read_data="0.13\n")):
            self.assertEqual(loopback.module_version(), "0.13")

    def test_busy_devices(self):
        links = {"/proc/1/fd/3": "/dev/video10"}

        def listdir(path):
            if path == "/proc":
                return ["self", "2", "1"]
            if path == "/proc/2/fd":
                raise PermissionError
            return ["4", "3"]

        def readlink(path):
            if path not in links:
                raise OSError
            return links[path]

        with mock.patch.object(loopback.os, "listdir", listdir), \
                mock.patch.object(loopback.os, "readlink", readlink):
            self.assertTrue(loopback._device_busy(10))
            self.assertFalse(loopback._device_busy(11))
            with mock.patch.object(loopback.v4l2, "list_loopback_devices",
                                   return_value=[mock.Mock(path="/dev/video10",
                                                           index=10, card="C")]):
                found = loopback.list_cameras()
        self.assertTrue(found[0].in_use)
        self.assertEqual(found[0].device_number, 10)


class Privileged(unittest.TestCase):
    def run_as(self, uid=1000, tools=(), display="", result=None, error=None):
        run = mock.Mock(return_value=result, side_effect=error)
        with mock.patch.object(loopback.os, "geteuid", return_value=uid), \
                mock.patch.object(loopback.shutil, "which",
                                  side_effect=lambda n: n if n in tools else None), \
                mock.patch.dict(loopback.os.environ, {"DISPLAY": display}), \
                mock.patch.object(loopback.subprocess, "run", run):
            loopback._sh("true", "test")
        return run.call_args[0][0]

    def test_how_root_is_reached(self):
        good = mock.Mock(returncode=0, stdout="", stderr="")
        self.assertEqual(self.run_as(uid=0, result=good)[0], "/bin/sh")
        self.assertEqual(self.run_as(tools=("pkexec",), display=":0",
                                     result=good)[0], "pkexec")
        self.assertEqual(self.run_as(tools=("sudo",), result=good)[:2], ["sudo", "-n"])

    def test_every_failure_offers_the_command(self):
        bad = mock.Mock(returncode=1, stdout="", stderr="nope")
        cases = (
            {},
            {"tools": ("sudo",), "result": bad},
            {"tools": ("sudo",), "error": subprocess.TimeoutExpired("x", 1)},
            {"tools": ("sudo",), "error": OSError("boom")},
        )
        for case in cases:
            with self.assertRaises(LoopbackError) as caught:
                self.run_as(**case)
            self.assertTrue(caught.exception.command.startswith("sudo "))


if __name__ == "__main__":
    unittest.main()
