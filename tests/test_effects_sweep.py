# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""Every effect, at every choice and both ends of every slider."""

import os
import sys
import types
import unittest
from unittest import mock

import _support                                              # noqa: F401
import cv2
import numpy as np

from camaloop.core import effects, faces
from camaloop.core.effects import EFFECTS, EFFECTS_BY_ID, Pipeline

SIZES = ((160, 120), (2, 2), (1, 1), (31, 17))


def picture(width=160, height=120):
    rng = np.random.default_rng(1)
    return rng.integers(0, 255, (height, width, 3), dtype=np.uint8)


def variants(effect):
    """The defaults, then each parameter moved on its own."""
    base = effect.defaults()
    yield base
    for param in effect.params:
        if param.kind == "choice":
            values = list(param.choices)
        elif param.kind == "bool":
            values = [True, False]
        elif param.kind in ("float", "int"):
            values = [param.minimum, param.maximum]
            if param.kind == "int":
                values = [int(v) for v in values]
        elif param.kind == "color":
            values = ["#000000", "#ff8800", "nonsense"]
        elif param.kind == "text":
            values = ["", "Jos\u00e9 %T", "\u4f60\u597d"]
        else:
            values = ["", "/no/such/file"]
        for value in values:
            yield dict(base, **{param.key: value})


FACE = faces.Face(centre=(80.0, 55.0), width=60.0, angle=8.0, box=(50, 30, 60, 60))


class Sweep(unittest.TestCase):
    def run_all(self, only_first_size=False):
        for effect in EFFECTS:
            if effect.id == "portrait":
                continue                     # needs mediapipe: tested below
            for params in variants(effect):
                for width, height in SIZES[:1] if only_first_size else SIZES[:1]:
                    for index in (0, 7):
                        ctx = {"frame_index": index, "fps": 30, "t": index / 30}
                        out = effect.apply(picture(width, height), dict(params), ctx)
                        self.assertEqual(out.ndim, 3, effect.id)
                        self.assertEqual(out.dtype, np.uint8, effect.id)

    def test_without_a_face(self):
        self.run_all()

    def test_with_two_faces(self):
        other = faces.Face(centre=(5.0, 5.0), width=30.0, angle=-20.0, box=(0, 0, 30, 30))
        with mock.patch.object(faces.FaceTracker, "detect",
                               return_value=[FACE, other]):
            self.run_all()

    def test_tiny_frames_never_raise(self):
        for effect in EFFECTS:
            if effect.id == "portrait":
                continue
            for width, height in SIZES[1:]:
                for params in variants(effect):
                    out = effect.apply(picture(width, height), dict(params),
                                       {"frame_index": 0, "t": 0.5})
                    self.assertEqual(out.dtype, np.uint8, effect.id)

    def test_overlays_read_pictures_and_video(self):
        logo = EFFECTS_BY_ID["logo"]
        folder = _support.SCRATCH
        files = {}
        for name, shape in (("grey.png", (20, 30)), ("alpha.png", (20, 30, 4)),
                            ("tiny.png", (3, 3, 3))):
            files[name] = os.path.join(folder, name)
            cv2.imwrite(files[name], np.full(shape, 200, dtype=np.uint8))
        video = os.path.join(folder, "clip.avi")
        writer = cv2.VideoWriter(video, cv2.VideoWriter_fourcc(*"MJPG"), 10, (32, 24))
        for _ in range(3):
            writer.write(picture(32, 24))
        writer.release()
        files["clip"] = video
        junk = files["junk"] = os.path.join(folder, "junk.dat")
        with open(junk, "w") as fh:
            fh.write("not a picture")
        for path in files.values():
            for extra in ({}, {"angle": 45.0, "key_black": True, "position": "Free"},
                          {"loop": False}):
                params = dict(logo.defaults(), path=path, **extra)
                for step in range(8):
                    out = logo.apply(picture(), params, {"t": step * 0.2})
                    self.assertEqual(out.shape, (120, 160, 3))
        background = EFFECTS_BY_ID["chroma"]
        for path in (files["alpha.png"], video, junk):
            for key in ("path", "image", "background", "file"):
                params = dict(background.defaults(), **{key: path})
                for mode in next((p.choices for p in background.params
                                  if p.kind == "choice"), ()):
                    named = next(p.key for p in background.params if p.kind == "choice")
                    params[named] = mode
                    background.apply(picture(), params, {"t": 0.0})

    def test_a_failing_effect_does_not_stop_the_stream(self):
        pipeline = Pipeline()
        pipeline.set_enabled("look", True)
        ctx = {}
        with mock.patch.object(EFFECTS_BY_ID["look"], "apply",
                               side_effect=RuntimeError("boom")):
            pipeline.process(picture(), ctx)
        self.assertIn("boom", ctx["errors"][0])
        with mock.patch.object(EFFECTS_BY_ID["look"], "availability",
                               return_value=(False, "no")):
            pipeline.process(picture(), {})
        pipeline.restore({"nothing": {}, "look": {"enabled": True}})
        self.assertTrue(pipeline.is_enabled("look"))


class Segmentation(unittest.TestCase):
    """The background effect against a stand-in for mediapipe."""

    def fake_mediapipe(self, solutions, masks=2):
        mp = types.ModuleType("mediapipe")
        mp.Image = mock.Mock()
        mp.ImageFormat = mock.Mock()
        mask = np.ones((60, 80), dtype=np.float32) * 0.7
        if solutions:
            mp.solutions = mock.Mock()
            seg = mp.solutions.selfie_segmentation.SelfieSegmentation.return_value
            seg.process.return_value = mock.Mock(segmentation_mask=mask)
        tasks = types.ModuleType("mediapipe.tasks")
        python = types.ModuleType("mediapipe.tasks.python")
        vision = mock.Mock()
        python.vision, python.BaseOptions = vision, mock.Mock()
        tasks.python = python
        if not solutions:
            mp.tasks = tasks
        one = mock.Mock()
        one.numpy_view.return_value = mask
        seg = vision.ImageSegmenter.create_from_options.return_value
        seg.segment_for_video.return_value = mock.Mock(
            confidence_masks=[one] * masks)
        return {"mediapipe": mp, "mediapipe.tasks": tasks,
                "mediapipe.tasks.python": python,
                "mediapipe.tasks.python.vision": vision}

    def effect(self):
        return type(EFFECTS_BY_ID["portrait"])()

    def test_every_background_with_either_interface(self):
        model = os.path.join(_support.SCRATCH, "model.tflite")
        with open(model, "wb") as fh:
            fh.write(b"0" * 4000)
        for solutions, masks in ((True, 2), (False, 2), (False, 1), (False, 0)):
            with mock.patch.dict(sys.modules, self.fake_mediapipe(solutions, masks)):
                effect = self.effect()
                for params in variants(effect):
                    params = dict(params)
                    if "model" in params:
                        params["model"] = model
                    out = effect.apply(picture(), params, {"frame_index": 1})
                    self.assertEqual(out.shape, (120, 160, 3))

    def test_no_mediapipe(self):
        with mock.patch.dict(sys.modules, {"mediapipe": None}):
            effect = self.effect()
            usable, why = effect.availability()
            self.assertFalse(usable)
            self.assertTrue(why)
            frame = picture()
            self.assertIs(effect.apply(frame, effect.defaults(), {}), frame)

    def test_an_unusable_build_and_a_crashing_one(self):
        bare = types.ModuleType("mediapipe")
        with mock.patch.dict(sys.modules, {"mediapipe": bare}):
            self.assertFalse(self.effect().availability()[0])
        fake = self.fake_mediapipe(True)
        with mock.patch.dict(sys.modules, fake):
            effect = self.effect()
            fake["mediapipe"].solutions.selfie_segmentation.SelfieSegmentation \
                .side_effect = RuntimeError("bad")
            ctx = {}
            effect.apply(picture(), effect.defaults(), ctx)
            self.assertIn("bad", ctx["errors"][0])

    def test_fetching_the_model(self):
        cache = os.path.join(_support.SCRATCH, "cache")
        for opener, state in ((mock.mock_open(), "ready"), (None, "failed")):
            effect = self.effect()
            effect._SYSTEM_MODEL_PATHS = ()
            response = mock.MagicMock()
            response.__enter__.return_value.read.return_value = b"0" * 4000
            fetch = mock.Mock(return_value=response) if opener else \
                mock.Mock(side_effect=OSError)
            thread = mock.Mock(side_effect=lambda target, daemon: mock.Mock(start=target))
            with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache + state}), \
                    mock.patch("urllib.request.urlopen", fetch), \
                    mock.patch.object(effects.threading, "Thread", thread):
                ctx = {}
                self.assertFalse(effect._ensure_model(ctx))
                self.assertEqual(effect._model_state, state)
                self.assertEqual(effect._ensure_model(ctx), state == "ready")
                if state == "ready":
                    effect._model_state = "unknown"
                    self.assertTrue(effect._ensure_model(ctx))
                else:
                    effect._model_state = "fetching"
                    self.assertFalse(effect._ensure_model(ctx))
        effect = self.effect()
        effect._SYSTEM_MODEL_PATHS = (__file__,)
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache + "system"}):
            self.assertTrue(effect._ensure_model({}))


class Mesh(unittest.TestCase):
    """The precise face tracker, with mediapipe stood in for."""

    def modules(self, marks):
        mp = types.ModuleType("mediapipe")
        mp.Image, mp.ImageFormat = mock.Mock(), mock.Mock()
        vision = mock.Mock()
        python = types.ModuleType("mediapipe.tasks.python")
        python.vision, python.BaseOptions = vision, mock.Mock()
        tasks = types.ModuleType("mediapipe.tasks")
        tasks.python = python
        landmarker = vision.FaceLandmarker.create_from_options.return_value
        landmarker.detect_for_video.return_value = mock.Mock(face_landmarks=marks)
        return {"mediapipe": mp, "mediapipe.tasks": tasks,
                "mediapipe.tasks.python": python,
                "mediapipe.tasks.python.vision": vision}, landmarker

    def test_landmarks_become_a_face(self):
        marks = [mock.Mock(x=(i % 10) / 10, y=(i % 7) / 10) for i in range(478)]
        modules, landmarker = self.modules([marks])
        tracker = faces.FaceTracker()
        with mock.patch.dict(sys.modules, modules), \
                mock.patch.object(faces.FaceTracker, "_model_path",
                                  return_value="model"):
            found = tracker._detect_mesh(picture(), 0)
            self.assertEqual(len(found), 1)
            self.assertIsNotNone(found[0].landmarks)
            tracker.detect(picture(), 0)
            tracker.detect(picture(), 1)
            landmarker.detect_for_video.side_effect = RuntimeError
            self.assertIsNone(tracker._detect_mesh(picture(), 2))
            self.assertIsNone(tracker._mesh_tracker())

    def test_without_a_model_or_mediapipe(self):
        modules, _ = self.modules([])
        with mock.patch.dict(sys.modules, modules), \
                mock.patch.object(faces.FaceTracker, "_model_path", return_value=""):
            self.assertIsNone(faces.FaceTracker()._detect_mesh(picture(), 0))
        with mock.patch.dict(sys.modules, {"mediapipe": None, "mediapipe.tasks": None}):
            self.assertIsNone(faces.FaceTracker()._mesh_tracker())
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": _support.SCRATCH}):
            self.assertEqual(faces.FaceTracker._model_path(), "")


if __name__ == "__main__":
    unittest.main()
