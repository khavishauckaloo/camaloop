# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""install.sh and uninstall.sh, run for real against a scratch prefix."""

import os
import subprocess
import sys
import tempfile
import unittest

import _support

ROOT = str(_support.ROOT)


class Scripts(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        base = self.folder.name
        self.prefix = os.path.join(base, "prefix")
        self.notes = os.path.join(base, "notes")
        bin_dir = os.path.join(base, "bin")
        os.makedirs(bin_dir)
        stub = os.path.join(bin_dir, "notify-send")
        with open(stub, "w") as fh:
            fh.write(f'#!/bin/sh\necho "$*" >> "{self.notes}"\n')
        os.chmod(stub, 0o755)
        self.env = dict(
            os.environ, HOME=base, CAMALOOP_PREFIX=self.prefix,
            CAMALOOP_PYTHON=sys.executable,
            XDG_CONFIG_HOME=os.path.join(base, "config"),
            XDG_CACHE_HOME=os.path.join(base, "cache"),
            PATH=bin_dir + os.pathsep + os.environ["PATH"],
        )
        for name in ("DISPLAY", "WAYLAND_DISPLAY"):
            self.env.pop(name, None)

    def run_script(self, *args):
        return subprocess.run(["bash", *args], cwd=ROOT, env=self.env, text=True,
                              capture_output=True, timeout=120,
                              stdin=subprocess.DEVNULL)

    def files(self):
        return [name for _, _, names in os.walk(self.prefix) for name in names]

    def notified(self):
        with open(self.notes) as fh:
            return fh.read()

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0,
                     "install.sh refuses to run as root")
    def test_install_then_uninstall(self):
        done = self.run_script("install.sh", "--no-deps")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for words in ("1/5", "5/5", "theme.py"):
            self.assertIn(words, done.stdout)
        self.assertIn("uninstall.sh", self.files())
        self.assertIn("Installation has finished", self.notified())
        done = self.run_script("install.sh", "--uninstall", "--no-window")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.files(), [])
        self.assertIn("Removal has finished", self.notified())

    def populate(self):
        for path in ("lib/camaloop/app.py", "bin/camaloop",
                     "share/applications/camaloop.desktop"):
            full = os.path.join(self.prefix, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            open(full, "w").close()
        config = os.path.join(self.env["XDG_CONFIG_HOME"], "camaloop")
        os.makedirs(config)
        return config

    def test_uninstall_shows_every_step_and_keeps_settings(self):
        config = self.populate()
        done = self.run_script("uninstall.sh", "--user", "--no-window")
        self.assertEqual(done.returncode, 0, done.stderr)
        for words in ("[------------------------------] 1/5", "5/5",
                      "removed", "has been uninstalled"):
            self.assertIn(words, done.stdout)
        self.assertEqual(self.files(), [])
        self.assertTrue(os.path.isdir(config))
        self.assertIn("Removal has started", self.notified())

    def test_purge_and_worker_output(self):
        config = self.populate()
        self.assertEqual(
            self.run_script("uninstall.sh", "--user", "--no-window",
                            "--purge").returncode, 0)
        self.assertFalse(os.path.exists(config))
        done = self.run_script("uninstall.sh", "--user", "--worker")
        self.assertIn("@@STEP 1 5", done.stdout)

    def test_bad_option_and_help(self):
        self.assertEqual(self.run_script("uninstall.sh", "--nope").returncode, 2)
        self.assertIn("--purge", self.run_script("uninstall.sh", "--help").stdout)

    def test_every_script_parses(self):
        for name in ("install.sh", "setup.sh", "uninstall.sh",
                     "packaging/build-deb.sh"):
            self.assertEqual(self.run_script("-n", name).returncode, 0, name)


if __name__ == "__main__":
    unittest.main()
