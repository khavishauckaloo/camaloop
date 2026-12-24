# Changelog

## 1.0.0

Initial release.

### Features

- 32 live effects: framing, green screen, background replacement, face hiding and
  warping, colour, film looks, weather, text, overlays and saved looks.
- Sources: a webcam, a network camera, a video file, a still image, the screen
  (X11 and Wayland) or a test pattern.
- Virtual cameras that can be created, renamed, removed and kept after a reboot.
- Photos, video recording, freeze and before/after compare.
- A built-in manual, an activity log and a system tray icon.

### Installing and removing

- `setup.sh` for the common package managers, and a `.deb` for Debian, Ubuntu and Mint.
- `uninstall.sh`, `camaloop --uninstall` and an Uninstall button, with a window that
  shows every step and a progress bar.
- Progress output, logs and desktop notifications.

### Requirements

- Linux, Python 3.9 or newer, PyQt5 (not 5.15.12), OpenCV 4 and NumPy.
- `v4l2loopback` to publish a virtual camera.
