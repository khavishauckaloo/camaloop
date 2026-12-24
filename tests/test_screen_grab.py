# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""Screen grabbing with the desktop, the portal and the tools stood in for."""

import io
import json
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

import _support                                              # noqa: F401

from camaloop.core import screen
from camaloop.core.screen import PortalScreenCast, ScreenGrabber, ScreenGrabError


def env(**values):
    return mock.patch.dict(os.environ, values, clear=True)


def tools(*names):
    return mock.patch.object(screen.shutil, "which",
                             side_effect=lambda n: n if n in names else None)


class Unpackable:
    def __init__(self, *value):
        self.value = value

    def unpack(self):
        return self.value


class FakeBus:
    """Answers each portal request the way a desktop would."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.callback = None
        self.closed = False

    def call_sync(self, *args):
        if args[3] == "Close":
            self.closed = True
        if args[3] == "NameHasOwner":
            return Unpackable(True)
        return Unpackable("/request")

    def signal_subscribe(self, *args):
        self.callback = args[-1]
        return 1

    def signal_unsubscribe(self, sub):
        self.callback = None

    def call_with_unix_fd_list_sync(self, *args):
        fds = mock.Mock()
        fds.get.return_value = os.open(os.devnull, os.O_RDONLY)
        return Unpackable(0), fds


def fake_gi(bus):
    gio, glib = mock.Mock(), mock.Mock()
    gio.bus_get_sync.return_value = bus

    class Loop:
        def __init__(self):
            self.running = False

        def run(self):
            self.running = True
            answer = bus.answers.pop(0)
            if answer is not None:
                bus.callback(None, None, None, None, None, Unpackable(*answer))

        def is_running(self):
            return self.running

        def quit(self):
            self.running = False

    glib.MainLoop = Loop
    glib.timeout_add_seconds.side_effect = lambda _s, fn: self_call(fn)
    repository = types.ModuleType("gi.repository")
    repository.Gio, repository.GLib = gio, glib
    gi = types.ModuleType("gi")
    gi.repository = repository
    return {"gi": gi, "gi.repository": repository}


def self_call(function):
    return 0


GOOD = [
    (0, {"session_handle": "/session"}),
    (0, {}),
    (0, {"streams": [(42, {"size": (641, 481)})]}),
]


class Portal(unittest.TestCase):
    def test_a_whole_conversation(self):
        bus = FakeBus(GOOD)
        with mock.patch.dict(sys.modules, fake_gi(bus)):
            cast = PortalScreenCast(sources="window")
            cast.start()
            self.assertEqual((cast.node_id, cast.size), (42, (641, 481)))
            cast.close()
            cast.close()
        self.assertTrue(bus.closed)

    def test_every_way_it_can_be_refused(self):
        cases = (
            [None],
            [(1, {})],
            [(0, {})],
            [(0, {"session_handle": "/s"}), (0, {}), (0, {})],
        )
        for answers in cases:
            with mock.patch.dict(sys.modules, fake_gi(FakeBus(answers))):
                with self.assertRaises(ScreenGrabError):
                    PortalScreenCast().start()

    def test_no_bindings_or_no_bus(self):
        with mock.patch.dict(sys.modules, {"gi": None, "gi.repository": None}):
            with self.assertRaises(ScreenGrabError):
                PortalScreenCast().start()
            with env(XDG_SESSION_TYPE="wayland"):
                self.assertFalse(screen.portal_available())
        modules = fake_gi(FakeBus([]))
        modules["gi.repository"].Gio.bus_get_sync.side_effect = RuntimeError("no bus")
        with mock.patch.dict(sys.modules, modules):
            with self.assertRaises(ScreenGrabError):
                PortalScreenCast().start()
            with env(XDG_SESSION_TYPE="wayland"):
                self.assertFalse(screen.portal_available())

    def test_availability_and_backends(self):
        with mock.patch.dict(sys.modules, fake_gi(FakeBus([]))), \
                env(XDG_SESSION_TYPE="wayland", DISPLAY=":0"), \
                tools("ffmpeg", "grim"):
            self.assertTrue(screen.portal_available())
            self.assertEqual(screen.backends(), ["portal", "grim", "x11"])
        for usable, words in ((["portal"], "desktop portal"), (["grim"], "grim"),
                              (["x11"], "XWayland"), ([], "nothing here")):
            with env(XDG_SESSION_TYPE="wayland"), \
                    mock.patch.object(screen, "backends", return_value=usable):
                self.assertIn(words, screen.describe_support())
        for kind, names, words in (("x11", ("ffmpeg",), "available"),
                                   ("", ("ffmpeg",), "Could not tell"),
                                   ("x11", (), "needs ffmpeg")):
            with env(XDG_SESSION_TYPE=kind), tools(*names):
                self.assertIn(words, screen.describe_support())

    def test_which_desktop(self):
        for values, name in (({"SWAYSOCK": "1"}, "sway"),
                             ({"HYPRLAND_INSTANCE_SIGNATURE": "1"}, "hyprland"),
                             ({"DESKTOP_SESSION": "KDE:x"}, "kde"), ({}, "")):
            with env(**values):
                self.assertEqual(screen.desktop_name(), name)


def process(data=b"", errors=b"why", running=True):
    child = mock.Mock()
    child.stdout = io.BytesIO(data)
    child.stderr = io.BytesIO(errors)
    child.poll.return_value = None if running else 0
    return child


class Grabbers(unittest.TestCase):
    def test_x11_reads_whole_frames(self):
        child = process(bytes(4 * 2 * 3))
        with env(XDG_SESSION_TYPE="x11"), tools("ffmpeg"), \
                mock.patch.object(screen.subprocess, "Popen", return_value=child):
            grabber = ScreenGrabber("4x2+1+1")
            self.assertEqual(grabber.backend, "x11")
            self.assertEqual(grabber.read().shape, (2, 4, 3))
            self.assertIsNone(grabber.read())
            self.assertEqual(grabber.error_text(), "why")
            child.wait.side_effect = subprocess.TimeoutExpired("x", 2)
            grabber.close()
        child.kill.assert_called_once()
        self.assertIsNone(grabber.read())
        self.assertEqual(grabber.error_text(), "")

    def test_nothing_to_grab_with(self):
        with env(XDG_SESSION_TYPE="x11"), tools():
            with self.assertRaises(ScreenGrabError):
                ScreenGrabber()
            for backend in ("x11", "grim", "portal", "other"):
                with mock.patch.dict(sys.modules,
                                     {"gi": None, "gi.repository": None}):
                    with self.assertRaises(ScreenGrabError):
                        ScreenGrabber(backend=backend)
        with env(), tools("ffmpeg"), \
                mock.patch.object(screen.subprocess, "Popen", side_effect=OSError):
            with self.assertRaises(ScreenGrabError):
                ScreenGrabber("4x2", backend="x11")
        with self.assertRaises(ScreenGrabError):
            ScreenGrabber._parse("wide")
        self.assertEqual(ScreenGrabber._parse("4x2"), (4, 2, 0, 0))

    def portal(self, fd=5, node=1, size=(65, 49)):
        fake = mock.Mock(fd=fd, node_id=node, size=size)
        return mock.patch.object(screen, "PortalScreenCast", return_value=fake)

    def test_the_portal_through_ffmpeg_or_gstreamer(self):
        for names, filters, program in (
                (("ffmpeg",), "pipewiregrab", "ffmpeg"),
                (("ffmpeg", "gst-launch-1.0"), "", "gst-launch-1.0")):
            done = mock.Mock(stdout=filters)
            for geometry, size in (("", (65, 49)), ("8x8", None), ("", None)):
                with tools(*names), self.portal(size=size), \
                        mock.patch.object(screen.subprocess, "run", return_value=done), \
                        mock.patch.object(screen.subprocess, "Popen",
                                          return_value=process(running=False)) as popen, \
                        mock.patch.object(ScreenGrabber, "screen_size",
                                          return_value=(100, 80)):
                    ScreenGrabber(geometry, backend="portal").close()
                    self.assertEqual(popen.call_args[0][0][0], program)

    def test_a_portal_stream_nothing_can_read(self):
        for kwargs, names in (({}, ()), ({"fd": None}, ("ffmpeg",))):
            with tools(*names), self.portal(**kwargs):
                with self.assertRaises(ScreenGrabError):
                    ScreenGrabber(backend="portal")
        with tools("ffmpeg"), mock.patch.object(screen.subprocess, "run",
                                                side_effect=OSError):
            self.assertFalse(ScreenGrabber._ffmpeg_has_pipewire())

    def test_grim(self):
        shot = b"P6\n# note\n2 1\n255\n" + bytes(6)
        done = mock.Mock(returncode=0, stdout=shot)
        with tools("grim"), mock.patch.object(screen.subprocess, "run",
                                              return_value=done), \
                mock.patch.object(ScreenGrabber, "screen_size", return_value=(2, 1)):
            for geometry in ("", "2x1+0+0"):
                grabber = ScreenGrabber(geometry, backend="grim")
                self.assertEqual(grabber.read().shape, (1, 2, 3))
        for result in ({"side_effect": OSError},
                       {"return_value": mock.Mock(returncode=1, stdout=b"")}):
            with tools("grim"), mock.patch.object(screen.subprocess, "run", **result):
                with self.assertRaises(ScreenGrabError):
                    ScreenGrabber("2x1", backend="grim")
        for bad in (b"P5", b"P6 2", b"P6 2 1 255\n"):
            self.assertIsNone(ScreenGrabber._read_ppm(bad))


class Sizes(unittest.TestCase):
    def size_from(self, names, output, kind="x11"):
        done = mock.Mock(stdout=output)
        with env(XDG_SESSION_TYPE=kind), tools(*names), \
                mock.patch.object(screen.subprocess, "run", return_value=done):
            return ScreenGrabber.screen_size()

    def test_every_source_of_truth(self):
        self.assertEqual(self.size_from(("xdpyinfo",), "  dimensions: 800x600 px"),
                         (800, 600))
        self.assertEqual(self.size_from(("xrandr",), "HDMI connected 640x480+0+0 x"),
                         (640, 480))
        self.assertEqual(self.size_from(("wlr-randr",), "  1920x1200 px", "wayland"),
                         (1920, 1200))
        sway = json.dumps([{"current_mode": {"width": 30, "height": 20}}])
        self.assertEqual(self.size_from(("swaymsg",), sway, "wayland"), (30, 20))
        hypr = json.dumps([{"width": 50, "height": 40}])
        self.assertEqual(self.size_from(("hyprctl",), hypr, "wayland"), (50, 40))
        self.assertEqual(self.size_from(("swaymsg", "hyprctl"), "junk", "wayland"),
                         (1920, 1080))

    def test_tools_that_fail(self):
        with env(XDG_SESSION_TYPE="wayland"), \
                tools("wlr-randr", "xdpyinfo", "xrandr"), \
                mock.patch.object(screen.subprocess, "run", side_effect=OSError):
            self.assertEqual(ScreenGrabber.screen_size(), (1920, 1080))


if __name__ == "__main__":
    unittest.main()
