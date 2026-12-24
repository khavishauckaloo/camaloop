# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""Shared setup: a headless Qt, and a config folder that is thrown away."""

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_SCRATCH = tempfile.mkdtemp(prefix="camaloop-tests-")
atexit.register(shutil.rmtree, _SCRATCH, True)

from camaloop.core import presets, settings                 # noqa: E402

# Never the real settings of whoever runs the tests.
settings.CONFIG_DIR = os.path.join(_SCRATCH, "config")
settings.SETTINGS_FILE = os.path.join(settings.CONFIG_DIR, "settings.json")
settings.AUTOSTART_DIR = os.path.join(_SCRATCH, "autostart")
settings.AUTOSTART_FILE = os.path.join(settings.AUTOSTART_DIR, "camaloop.desktop")
if hasattr(presets, "PRESET_DIR"):
    presets.PRESET_DIR = os.path.join(settings.CONFIG_DIR, "presets")

SCRATCH = _SCRATCH


def qapp():
    from PyQt5.QtWidgets import QApplication

    return QApplication.instance() or QApplication(["camaloop-tests"])
