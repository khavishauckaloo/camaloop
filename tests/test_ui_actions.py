# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""Every button in the window, with dialogs answered for the user."""

import os
import unittest
from unittest import mock

import _support

import numpy as np
from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QColor, QMouseEvent
from PyQt5.QtWidgets import (
    QCheckBox, QColorDialog, QDialog, QFileDialog, QInputDialog, QMessageBox,
    QPushButton, QSystemTrayIcon, QWidget,
)

from camaloop import uninstaller
from camaloop.core import loopback, presets, screen, v4l2
from camaloop.core.effects import EFFECTS, Pipeline
from camaloop.core.settings import Settings
from camaloop.ui import (
    devices_tab, main_window, settings_tab, studio_tab, theme, widgets,
)


def patch(case, target, name, **kwargs):
    patcher = mock.patch.object(target, name, **kwargs)
    case.addCleanup(patcher.stop)
    return patcher.start()


def picker(label):
    """Make QMessageBox.exec_ press the button with this text."""
    def run(box):
        for button in box.buttons():
            if button.text().replace("&", "") == label:
                box.clickedButton = lambda b=button: b
        if box.checkBox():
            box.checkBox().setChecked(True)
        return 0
    return run


class Base(unittest.TestCase):
    def setUp(self):
        self.qt = _support.qapp()
        self.info = patch(self, QMessageBox, "information")
        self.warn = patch(self, QMessageBox, "warning")
        self.ask = patch(self, QMessageBox, "question", return_value=QMessageBox.Yes)
        patch(self, QMessageBox, "exec_", return_value=0)


class Studio(Base):
    def setUp(self):
        super().setUp()
        real = v4l2.VideoDevice(path="/dev/video0", index=0, card="Real", driver="uvc",
                                capabilities=v4l2.V4L2_CAP_VIDEO_CAPTURE)
        virtual = v4l2.VideoDevice(path="/dev/video10", index=10, card="V",
                                   driver="v4l2loopback")
        patch(self, v4l2, "list_capture_devices", return_value=[real])
        patch(self, v4l2, "list_loopback_devices", return_value=[virtual])
        self.cameras = patch(self, loopback, "list_cameras", return_value=[
            loopback.VirtualCamera("/dev/video10", 10, "V", True)])
        self.settings = Settings()
        self.tab = studio_tab.StudioTab(Pipeline(), self.settings)
        self.logs = []
        self.tab.log.connect(self.logs.append)
        self.engine = mock.Mock()
        self.engine.isRunning.return_value = True
        self.engine.is_recording.return_value = False

    def pick(self, kind, device=None):
        combo = self.tab.source_combo
        for i in range(combo.count()):
            data = combo.itemData(i)
            if data[0] == kind and (device is None or data[1] == device):
                combo.setCurrentIndex(i)
                return
        self.fail(kind)

    def test_choosing_every_kind_of_source(self):
        self.pick("camera", "/dev/video0")
        self.assertEqual(self.tab._chosen_source().kind, "camera")
        for kind in ("file", "image"):
            self.pick(kind, "")
            for chosen in ("", "/a/file"):
                with mock.patch.object(QFileDialog, "getOpenFileName",
                                       return_value=(chosen, "")):
                    source = self.tab._chosen_source()
                self.assertEqual(source is None, not chosen)
        self.pick("network", "")
        for answer in (("", False), (" rtsp://cam ", True)):
            with mock.patch.object(QInputDialog, "getText", return_value=answer):
                source = self.tab._chosen_source()
        self.assertEqual(source.device, "rtsp://cam")
        self.tab.refresh_sources()
        self.pick("screen", "")
        with mock.patch.object(screen, "backends", return_value=["x11"]), \
                mock.patch.object(screen.ScreenGrabber, "screen_size",
                                  return_value=(800, 600)):
            for answer in (("", False), ("800x600+0+0", True)):
                with mock.patch.object(QInputDialog, "getText", return_value=answer):
                    source = self.tab._chosen_source()
        self.assertEqual(source.device, "800x600+0+0")
        for label, device in (("Cancel", None), ("Whole screen", "monitor"),
                              ("A single window", "window")):
            self.tab.refresh_sources()
            self.pick("screen", "")
            with mock.patch.object(screen, "backends", return_value=["portal"]), \
                    mock.patch.object(QMessageBox, "exec_", picker(label)):
                source = self.tab._chosen_source()
            self.assertEqual(getattr(source, "device", None), device)
        self.tab.source_combo.clear()
        self.assertIsNone(self.tab._chosen_source())
        self.tab.start_capture()

    def test_starting_and_stopping_the_test_pattern(self):
        self.pick("pattern")
        self.tab.compare_button.setChecked(True)
        self.tab.toggle_capture()
        self.assertTrue(self.tab.is_running)
        self.tab.freeze_button.setChecked(True)
        self.assertEqual(self.tab.freeze_button.text(), "Frozen")
        self.tab.apply_output_format("")
        self.tab.compare_button.setChecked(False)
        self.tab.toggle_capture()
        self.qt.processEvents()
        self.assertFalse(self.tab.is_running)

    def test_a_loop_is_refused(self):
        self.pick("camera", "/dev/video10")
        self.tab.start_capture()
        self.warn.assert_called_once()

    def test_nothing_works_before_the_camera_starts(self):
        for action in (self.tab.toggle_live, self.tab.save_snapshot,
                       self.tab.toggle_recording):
            action()
        self.assertEqual(self.info.call_count, 3)

    def test_sharing_photos_and_recording(self):
        self.tab.engine = self.engine
        self.tab.toggle_live()
        self.engine.set_output.assert_called_with("/dev/video10", True, "auto")
        self.tab._on_output_changed(True, "/dev/video10")
        self.tab.toggle_live()
        self.engine.set_output.assert_called_with("/dev/video10", False, "auto")
        self.tab.output_combo.clear()
        self.tab.toggle_live()
        self.info.assert_called_once()
        self.tab.capture_folder = lambda: _support.SCRATCH
        self.tab.save_snapshot()
        self.assertTrue(self.engine.take_snapshot.call_args[0][0].endswith(".png"))
        self.tab.toggle_recording()
        self.assertTrue(self.engine.start_recording.called)
        self.engine.is_recording.return_value = True
        self.tab.toggle_recording()
        self.tab.stop_capture()
        self.assertEqual(self.engine.stop_recording.call_count, 2)
        self.tab._on_snapshot("/p.png")
        self.tab._on_recording(True, "/v.mp4")
        self.tab._on_recording_tick(61, 30)
        self.assertIn("01:01", self.tab.record_time.text())
        self.tab._on_recording(False, "/v.mp4")
        self.tab.capture_folder = lambda: ""
        self.assertTrue(os.path.isdir(self.tab._default_folder()))

    def test_messages_from_the_engine(self):
        self.tab._on_failure("broken")
        self.tab._on_stats({"width": 2, "height": 2, "fps": 3, "format": "YU12"})
        self.tab._on_frame(np.zeros((4, 4, 3), dtype=np.uint8))
        self.tab._on_finished()
        self.assertIn("Problem: broken", self.logs)
        self.assertEqual(studio_tab.StudioTab(Pipeline()).chosen_format(), "auto")

    def test_zoom(self):
        self.tab.reset_zoom()
        self.tab.nudge_zoom(0.5)
        self.assertTrue(self.tab.pipeline.is_enabled("zoom"))
        self.tab.nudge_zoom(-0.5)
        self.assertFalse(self.tab.pipeline.is_enabled("zoom"))
        self.tab.reset_zoom()
        self.assertEqual(self.tab.zoom_readout.text(), "1.00x")

    def test_saved_looks(self):
        for answer in (("", False), ("Mine", True)):
            with mock.patch.object(QInputDialog, "getText", return_value=answer):
                self.tab._save_preset()
        index = self.tab.preset_combo.findText("Mine")
        self.assertGreater(index, 0)
        self.tab._load_preset(index)
        self.tab._load_preset(0)
        with mock.patch.object(presets, "load", side_effect=ValueError("bad")):
            self.tab._load_preset(index)
        self.tab._delete_preset()
        self.tab.preset_combo.setCurrentIndex(0)
        self.tab._delete_preset()
        self.tab._reset()
        self.assertIn("Effects reset.", self.logs)


class Devices(Base):
    def setUp(self):
        super().setUp()
        self.camera = loopback.VirtualCamera("/dev/video10", 10, "Cam")
        self.cameras = patch(self, loopback, "list_cameras", return_value=[self.camera])
        for name, value in (("module_loaded", True), ("module_installed", True),
                            ("module_version", "0.13"),
                            ("supports_dynamic_devices", True),
                            ("next_free_index", 11)):
            setattr(self, name, patch(self, loopback, name, return_value=value))
        patch(self, v4l2, "list_devices", return_value=[
            v4l2.VideoDevice(path="/dev/video10", index=10, card="Cam")])
        self.tab = devices_tab.DevicesTab()
        self.work = []

    def capture_work(self):
        patch(self, self.tab, "_run", side_effect=lambda w, s: self.work.append(w))

    def test_the_status_line_follows_the_driver(self):
        self.supports_dynamic_devices.return_value = False
        self.tab.refresh()
        self.assertIn("reloads the driver", self.tab.status_label.text())
        self.module_loaded.return_value = False
        self.tab.refresh()
        self.assertIn("not loaded", self.tab.status_label.text())
        self.module_installed.return_value = False
        self.cameras.return_value = []
        self.tab.refresh()
        self.assertIn("not installed", self.tab.empty_title.text())

    def test_buttons_run_the_right_work(self):
        self.capture_work()
        self.tab._edit()
        self.tab._delete()
        self.tab.table.selectRow(0)
        for name in ("load_module", "create_camera", "delete_camera",
                     "make_persistent"):
            patch(self, loopback, name)
        self.tab._load_module()
        with mock.patch.object(devices_tab.CreateDialog, "exec_",
                               return_value=QDialog.Accepted):
            self.tab._create()
        self.tab._delete()
        self.tab._persist()
        for work in self.work:
            work()
        loopback.create_camera.assert_called_once()
        loopback.delete_camera.assert_called_once_with(self.camera)
        loopback.make_persistent.assert_called_once()

    def test_backing_out_does_nothing(self):
        self.capture_work()
        self.tab.table.selectRow(0)
        self.ask.return_value = QMessageBox.Cancel
        self.tab._delete()
        self.tab._persist()
        for dialog in (devices_tab.CreateDialog, devices_tab.EditDialog):
            patch(self, dialog, "exec_", return_value=QDialog.Rejected)
        self.tab._create()
        self.tab._edit()
        with mock.patch.object(devices_tab.CreateDialog, "exec_",
                               return_value=QDialog.Accepted), \
                mock.patch.object(devices_tab.CreateDialog, "values",
                                  return_value={"label": ""}):
            self.tab._create()
        with mock.patch.object(devices_tab.EditDialog, "exec_",
                               return_value=QDialog.Accepted), \
                mock.patch.object(devices_tab.EditDialog, "plan", return_value=[]):
            self.tab._edit()
        self.assertEqual(self.work, [])

    def test_editing(self):
        for name in ("rename_camera", "set_fps", "set_caps", "set_placeholder_image"):
            patch(self, loopback, name, return_value="ok")
        dialog = devices_tab.EditDialog(self.camera)
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=("/i.png", "")):
            dialog._browse()
        dialog.name.setText("Other")
        dialog.format.setCurrentIndex(2)
        for step in dialog.plan():
            step()
        loopback.set_caps.assert_called_once_with(self.camera, 1280, 720)
        self.assertEqual(devices_tab._current(
            loopback.VirtualCamera("/dev/video3", 3, "x")).index, 3)

    def test_a_missing_tool_does_not_stop_the_other_changes(self):
        self.capture_work()
        self.tab.table.selectRow(0)
        steps = [mock.Mock(side_effect=loopback.LoopbackError("x is not installed")),
                 mock.Mock(return_value="done")]
        with mock.patch.object(devices_tab.EditDialog, "exec_",
                               return_value=QDialog.Accepted), \
                mock.patch.object(devices_tab.EditDialog, "plan", return_value=steps):
            self.tab._edit()
        self.assertEqual(self.work[0](), ["x is not installed", "done"])
        steps[0].side_effect = loopback.LoopbackError("denied")
        with self.assertRaises(loopback.LoopbackError):
            self.work[0]()

    def test_the_worker_thread(self):
        errors = (loopback.LoopbackError("m", "cmd"), ValueError("v"), None)
        for error in errors:
            logs = []
            self.tab.log.connect(logs.append)
            self.tab._run(mock.Mock(side_effect=error), "Fine.")
            self.tab._run(mock.Mock(), "ignored while busy")
            self.tab._task.wait(3000)
            self.qt.processEvents()
            self.tab.log.disconnect()
            self.assertTrue(any("Fine." in m or "Problem" in m for m in logs), logs)


class SettingsPage(Base):
    def setUp(self):
        super().setUp()
        self.settings = Settings()
        self.settings.reset()
        self.tab = settings_tab.SettingsTab(self.settings)
        self.logs = []
        self.tab.log.connect(self.logs.append)

    def test_every_control_and_reset(self):
        for box in self.tab.findChildren(QCheckBox):
            box.click()
            box.click()
        for group in (self.tab.format_group, self.tab.close_group):
            for button in group.buttons():
                button.click()
        with mock.patch.object(QFileDialog, "getExistingDirectory",
                               return_value=_support.SCRATCH):
            self.tab._choose_folder()
        self.assertEqual(self.settings["capture_folder"], _support.SCRATCH)
        self.tab._on_autostart(True)
        self.tab._refresh_autostart()
        self.tab._reset()
        self.assertFalse(Settings.autostart_active())
        self.tab.refresh_tray_note(False)
        self.assertIn("tray", self.tab.tray_note.text())
        self.tab.refresh_tray_note(True)
        self.tab.tray_box.setChecked(False)
        self.tab.refresh_tray_note(False)
        self.assertEqual(self.tab.tray_note.text(), "")

    def test_uninstall_button(self):
        asked = []
        self.tab.uninstall_requested.connect(lambda: asked.append(True))
        with mock.patch.object(uninstaller, "install_kind", return_value="source"):
            self.tab.uninstall_button.click()
        self.info.assert_called_once()
        with mock.patch.object(uninstaller, "install_kind", return_value="user"), \
                mock.patch.object(uninstaller, "launch_detached",
                                  side_effect=[False, True]) as launch:
            self.ask.return_value = QMessageBox.Cancel
            self.tab.uninstall_button.click()
            self.ask.return_value = QMessageBox.Yes
            self.tab.uninstall_button.click()
            self.tab.uninstall_button.click()
        self.assertEqual((launch.call_count, asked), (2, [True]))


class Window(Base):
    def setUp(self):
        super().setUp()
        patch(self, QSystemTrayIcon, "isSystemTrayAvailable", return_value=True)
        self.window = main_window.MainWindow()
        self.window.settings["tray_icon"] = True
        self.window.apply_tray(True)
        self.window.apply_tray(True)
        self.addCleanup(self.window.quit_properly)

    def test_tray_and_status(self):
        self.window._on_live(True)
        self.assertEqual(self.window.windowTitle(), "Camaloop - live")
        self.window._on_live(False)
        self.window.hide_to_tray()
        self.window._restore()
        for action in self.window._tray.contextMenu().actions():
            if action.text() == "Show Camaloop":
                action.trigger()
        self.window._tray.activated.emit(QSystemTrayIcon.Trigger)
        self.window.apply_tray(False)
        self.assertIsNone(self.window._tray)

    def test_window_lock(self):
        for locked in (True, False):
            self.window.apply_window_lock(locked)
        self.window.show()
        self.window._locked = True
        self.window.showMaximized()
        self.window.showNormal()
        self.qt.processEvents()
        self.window._restore_maximised()
        self.window.setGeometry(0, 0, 5000, 5000)
        self.window.fit_to_screen()
        with mock.patch.object(main_window.QApplication, "primaryScreen",
                               return_value=None):
            self.assertTrue(self.window._smallest_size())
        self.window.write_log("hello\nworld")
        self.assertEqual(self.window.status_text.text(), "hello")

    def test_device_changes_are_noticed(self):
        with mock.patch.object(self.window, "_device_set", return_value={"new"}):
            self.window._check_devices()
            self.window._check_devices()
        self.assertIn("devices changed", self.window.log_view.toPlainText())

    def close_with(self, action, label=None):
        self.window.settings["close_action"] = action
        self.window.show()
        with mock.patch.object(QMessageBox, "exec_", picker(label)):
            return self.window.close()

    def test_every_way_of_closing(self):
        self.assertFalse(self.close_with("tray"))
        self.assertFalse(self.close_with("ask", "Cancel"))
        self.assertFalse(self.close_with("ask", "Keep running"))
        self.assertEqual(self.window.settings["close_action"], "tray")
        self.assertTrue(self.close_with("ask", "Quit"))
        self.assertTrue(self.close_with("quit"))


class Widgets(Base):
    def test_no_effect_card_is_wider_than_its_column(self):
        from camaloop.ui.effects_panel import EffectsPanel

        theme.apply(self.qt)
        panel = EffectsPanel(Pipeline())
        panel.resize(320, 600)
        panel.show()
        for card in panel.cards:
            card.set_expanded(True)
        self.qt.processEvents()
        widest = max(panel.cards, key=lambda c: c.minimumSizeHint().width())
        self.assertLessEqual(panel.widget().minimumSizeHint().width(), 320,
                             widest.effect.name)

    def test_rows_answer_their_dialogs(self):
        colour = widgets.ColourRow("c", "")
        seen = []
        colour.changed.connect(seen.append)
        with mock.patch.object(QColorDialog, "getColor", return_value=QColor("#ff0000")):
            colour._pick()
        colour.set_value("")
        files = widgets.FileRow("f", "", "All (*)")
        files.changed.connect(seen.append)
        with mock.patch.object(QFileDialog, "getOpenFileName",
                               return_value=("/a", "")):
            files._browse()
        files._clear()
        self.assertEqual(seen, ["#ff0000", "/a", ""])

    def test_every_effect_card_syncs_and_edits(self):
        from camaloop.ui.effects_panel import EffectsPanel

        pipeline = Pipeline()
        panel = EffectsPanel(pipeline)
        for card in panel.cards:
            card.toggle.click()
            card._flip()
            card._flip()
            for row in card.rows.values():
                signal = getattr(row, "changed", None)
                if isinstance(row, QCheckBox):
                    row.click()
                elif signal is not None and hasattr(row, "slider"):
                    row.slider.setValue(row.slider.maximum())
            card.sync()
        panel.collapse_all()
        panel.sync()
        self.assertEqual(len(panel.cards), len(EFFECTS))

    def test_painting(self):
        preview = widgets.PreviewWidget("idle")
        preview.resize(400, 300)
        preview.grab()
        preview.set_frame(np.zeros((30, 40, 3), dtype=np.uint8))
        preview.set_badge("badge")
        preview.set_recording(True)
        preview.flash()
        preview.grab()
        for _ in range(10):
            preview._fade_flash()
        preview.clear_frame()
        tally = widgets.TallyLight()
        for live in (True, True, False):
            tally.set_live(live)
            tally._tick()
            tally.grab()
        self.assertFalse(theme.app_icon().isNull())


if __name__ == "__main__":
    unittest.main()
