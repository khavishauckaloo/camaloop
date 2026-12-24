# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""The capture loop's less travelled roads, run on this thread."""

import os
import unittest
from unittest import mock

import _support                                              # noqa: F401
import cv2
import numpy as np

from camaloop.core import engine as engine_module
from camaloop.core import screen
from camaloop.core.effects import Pipeline
from camaloop.core.engine import Engine, SourceSettings
from camaloop.core.v4l2 import V4L2OutputError


def picture(width=64, height=48):
    return np.full((height, width, 3), 90, dtype=np.uint8)


class FakeCapture:
    def __init__(self, frames=(), opened=True, size=(64, 48), fps=25):
        self.frames = list(frames)
        self.opened, self.size, self.fps = opened, size, fps
        self.released, self.grabs, self.sets = False, 0, []

    def isOpened(self):
        return self.opened

    def read(self):
        if not self.frames:
            return False, None
        return True, self.frames.pop(0)

    def grab(self):
        self.grabs += 1
        return True

    def set(self, key, value):
        self.sets.append((key, value))

    def get(self, key):
        return {cv2.CAP_PROP_FRAME_WIDTH: self.size[0],
                cv2.CAP_PROP_FRAME_HEIGHT: self.size[1],
                cv2.CAP_PROP_FPS: self.fps}.get(key, 0)

    def release(self):
        self.released = True


class FakeOutput:
    fail_open = False
    fail_send = False

    def __init__(self, path, width, height, pixel_format):
        if FakeOutput.fail_open:
            raise V4L2OutputError("no such device")
        self.path, self.size = path, (width, height)
        self.requested_format = pixel_format
        self.format = mock.Mock(code="YU12")
        self.sent, self.closed = 0, False

    def accepts(self, width, height):
        return (width, height) == self.size

    def describe(self):
        return "64x48 YU12"

    def send(self, frame):
        if FakeOutput.fail_send:
            raise OSError("gone")
        self.sent += 1

    def close(self):
        self.closed = True


class Base(unittest.TestCase):
    def setUp(self):
        _support.qapp()
        FakeOutput.fail_open = FakeOutput.fail_send = False
        self.engine = Engine(Pipeline())
        self.events = {}
        for name in ("failed", "notice", "output_changed", "recording_changed",
                     "recording_tick", "snapshot_saved", "raw_ready",
                     "stats_ready", "frame_ready"):
            bucket = self.events[name] = []
            getattr(self.engine, name).connect(
                lambda *a, bucket=bucket: bucket.append(a))

    def run_frames(self, source, frames, each=None):
        """Run the loop on this thread for a set number of processed frames."""
        self.engine.configure(source)
        original = self.engine.pipeline.process
        count = [0]

        def process(frame, ctx):
            count[0] += 1
            if each:
                each(count[0])
            if count[0] >= frames:
                self.engine.stop()
            ctx.setdefault("errors", []).append("note")
            return original(frame, ctx)

        self.engine.pipeline.process = process
        self.engine._running = True
        self.engine.run()
        return count[0]


class Sources(Base):
    def open_with(self, capture, source):
        with mock.patch.object(engine_module.cv2, "VideoCapture",
                               return_value=capture), \
                mock.patch.object(engine_module.os.path, "exists", return_value=True):
            return self.engine._open_capture(source)

    def test_a_missing_camera_is_reported(self):
        self.run_frames(SourceSettings(kind="camera", device="/dev/video999"), 1)
        self.assertIn("not there any more", self.events["failed"][0][0])

    def test_a_camera_that_will_not_open(self):
        source = SourceSettings(kind="camera", device="/dev/video0")
        self.assertIsNone(self.open_with(FakeCapture(opened=False), source))
        self.assertIn("video' group", self.events["failed"][0][0])

    def test_a_stream_that_will_not_open(self):
        source = SourceSettings(kind="network", device="rtsp://x")
        self.assertIsNone(self.open_with(FakeCapture(opened=False), source))
        self.assertIn("Check the address", self.events["failed"][0][0])

    def test_a_camera_of_another_size_is_mentioned(self):
        source = SourceSettings(kind="camera", device="/dev/video0",
                                width=1280, height=720, use_mjpeg=True)
        capture = self.open_with(FakeCapture(size=(640, 480)), source)
        self.assertTrue(capture.sets)
        self.assertIn("640x480", self.events["notice"][0][0])

    def test_a_camera_that_stops_sending(self):
        capture = FakeCapture([picture()])
        with mock.patch.object(self.engine, "_open_capture", return_value=capture):
            self.run_frames(SourceSettings(kind="camera", device="x"), 99)
        self.assertIn("stopped sending", self.events["failed"][0][0])
        self.assertTrue(capture.released)

    def test_an_unreadable_video_file_fails_and_does_not_spin(self):
        with mock.patch.object(self.engine, "_open_capture",
                               return_value=FakeCapture()):
            self.run_frames(SourceSettings(kind="file", device="x"), 99)
        self.assertIn("could not be read", self.events["failed"][0][0])

    def test_a_frozen_camera_keeps_being_drained(self):
        capture = FakeCapture([picture()] * 3)

        def each(n):
            self.engine.set_paused(True)

        with mock.patch.object(self.engine, "_open_capture", return_value=capture):
            self.run_frames(SourceSettings(kind="camera", device="x"), 4, each)
        self.assertEqual(capture.grabs, 3)
        self.assertEqual(self.events["failed"], [])

    def test_freeze_holds_the_picture(self):
        self.engine.set_preview_raw(True)

        def each(n):
            self.engine.set_paused(True)

        self.run_frames(SourceSettings(kind="pattern", width=160, height=120), 3, each)
        first, last = self.events["raw_ready"][0][0], self.events["raw_ready"][-1][0]
        np.testing.assert_array_equal(first, last)

    def test_a_still_image(self):
        path = os.path.join(_support.SCRATCH, "still.png")
        cv2.imwrite(path, picture())
        self.assertEqual(self.run_frames(SourceSettings(kind="image", device=path), 2), 2)

    def test_an_image_that_cannot_be_read(self):
        self.run_frames(SourceSettings(kind="image", device="/nope.png"), 1)
        self.assertIn("Could not read the image", self.events["failed"][0][0])

    def test_screen_grabbing(self):
        for device, frames in (("screen", [picture(), None]), ("64x48+0+0", [None])):
            grabber = mock.Mock(backend="x11", width=64, height=48)
            grabber.read.side_effect = frames
            grabber.error_text.return_value = "display closed"
            with mock.patch.object(screen, "ScreenGrabber", return_value=grabber):
                self.run_frames(SourceSettings(kind="screen", device=device), 99)
            grabber.close.assert_called_once()
        self.assertIn("display closed", self.events["failed"][-1][0])

    def test_screen_grabbing_that_cannot_start(self):
        with mock.patch.object(screen, "ScreenGrabber",
                               side_effect=screen.ScreenGrabError("no ffmpeg")):
            self.run_frames(SourceSettings(kind="screen", device="window"), 1)
        self.assertEqual(self.events["failed"][0][0], "no ffmpeg")

    def test_the_settings_can_be_read_back(self):
        source = SourceSettings(kind="pattern")
        self.engine.configure(source)
        self.assertIs(self.engine.source(), source)
        self.engine.set_output_format("")
        self.assertEqual(self.engine._output_format, "auto")


class Output(Base):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(engine_module, "V4L2Output", FakeOutput)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_it_opens_sends_reopens_and_closes(self):
        self.engine.set_output("/dev/video10", True, "YU12")
        self.engine._pump_output(picture())
        first = self.engine._output
        self.assertEqual(first.sent, 1)
        self.engine._pump_output(picture(32, 24))
        self.assertTrue(first.closed)
        self.engine.set_output("/dev/video10", False)
        self.engine._pump_output(picture())
        self.assertIsNone(self.engine._output)
        self.assertEqual([a[0] for a in self.events["output_changed"]],
                         [True, False, True, False])

    def test_no_path_opens_nothing(self):
        self.engine.set_output("", True)
        self.engine._pump_output(picture())
        self.assertIsNone(self.engine._output)

    def test_a_device_that_will_not_open(self):
        FakeOutput.fail_open = True
        self.engine.set_output("/dev/video10", True)
        self.engine._pump_output(picture())
        self.assertEqual(self.events["failed"][0][0], "no such device")
        self.assertFalse(self.engine._want_output)

    def test_a_device_that_goes_away(self):
        FakeOutput.fail_send = True
        self.engine.set_output("/dev/video10", True)
        self.engine._pump_output(picture())
        self.assertIn("Stopped streaming", self.events["failed"][0][0])
        self.assertIsNone(self.engine._output)


class Recording(Base):
    def test_record_resize_and_stop(self):
        path = os.path.join(_support.SCRATCH, "take.mp4")
        self.engine.start_recording(path)
        self.engine._pump_recording(picture(), 30)
        self.assertTrue(self.engine.is_recording())
        self.engine._record_started -= 1.0
        self.engine._pump_recording(picture(32, 32), 30)
        self.assertGreaterEqual(self.engine._record_frames, 30)
        self.assertTrue(self.events["recording_tick"])
        self.engine.stop_recording()
        self.engine._pump_recording(picture(), 30)
        self.assertFalse(self.engine.is_recording())
        self.assertGreater(os.path.getsize(path), 0)
        self.engine._close_recorder()

    def test_no_encoder(self):
        writer = mock.Mock()
        writer.isOpened.return_value = False
        self.engine.start_recording("/nope/take.mp4")
        with mock.patch.object(engine_module.cv2, "VideoWriter", return_value=writer):
            self.engine._pump_recording(picture(), 500)
        self.assertIn("Could not start recording", self.events["failed"][0][0])

    def test_snapshots(self):
        path = os.path.join(_support.SCRATCH, "shot.png")
        self.engine.take_snapshot(path)
        self.engine._pump_snapshot(picture())
        self.assertEqual(self.events["snapshot_saved"][0][0], path)
        for behaviour in ({"return_value": False}, {"side_effect": RuntimeError("x")}):
            self.engine.take_snapshot(path)
            with mock.patch.object(engine_module.cv2, "imwrite", **behaviour):
                self.engine._pump_snapshot(picture())
        self.assertEqual(len(self.events["failed"]), 2)


if __name__ == "__main__":
    unittest.main()
