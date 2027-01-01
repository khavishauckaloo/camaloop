<p align="center">
  <img src="docs/icon.png" width="128" alt="Camaloop icon">
</p>

<h1 align="center">Camaloop</h1>

<p align="center"><i>One camera in, any camera out.</i></p>

<p align="center">
  <a href="https://github.com/khavishauckaloo/camaloop/actions/workflows/ci.yml"><img src="https://github.com/khavishauckaloo/camaloop/actions/workflows/ci.yml/badge.svg" alt="tests"></a>
  <a href="https://github.com/khavishauckaloo/camaloop/releases/latest"><img src="https://img.shields.io/github/v/release/khavishauckaloo/camaloop?color=8b2fd0" alt="latest release"></a>
  <a href="https://github.com/khavishauckaloo/camaloop/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b2fd0" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/platform-Linux-8b2fd0" alt="Linux">
  <img src="https://img.shields.io/badge/python-3.9%2B-8b2fd0" alt="Python 3.9 and newer">
  <img src="https://img.shields.io/badge/coverage-96%25-8b2fd0" alt="96% test coverage">
</p>

Camaloop edits your webcam live and publishes the result as a second camera. Video calls, browsers and
recorders can select it like any other. Hide or replace your background, hide faces, add text or a logo,
or fix the lighting, then pick the Camaloop camera in Zoom, Meet, Discord, OBS or a browser.

<p align="center">
  <img src="docs/screenshots/studio.png" alt="The Studio tab">
</p>

## Download

| | Link |
|---|---|
| Package for Debian, Ubuntu and Mint | [camaloop_all.deb](https://github.com/khavishauckaloo/camaloop/releases/latest/download/camaloop_all.deb) |
| Source, for other distributions | [latest release](https://github.com/khavishauckaloo/camaloop/releases/latest) |

Linux only, and mostly tried on Ubuntu. Other apps can only see the picture if the `v4l2loopback` kernel
module is installed. Without it you can still preview effects, take photos and record.

## Install

**From source.** This works on apt, dnf, pacman, zypper, apk, xbps and eopkg systems:

```bash
git clone https://github.com/khavishauckaloo/camaloop.git
cd camaloop
bash setup.sh
```

`setup.sh` asks before each change. It installs the libraries and the camera driver, adds you to the
`video` group, installs Camaloop with a menu entry and then checks that it works. Every step is printed
with a progress bar, saved to `~/.cache/camaloop/setup.log`, and announced by a desktop notification when
it starts and finishes. **Log out and back in afterwards** so the group change takes effect.

**The package:**

```bash
sudo apt install ./camaloop_all.deb
sudo apt install v4l2loopback-dkms v4l2loopback-utils
sudo usermod -aG video $USER      # then log out and back in
```

| Flag for `setup.sh` | What it does |
|---|---|
| `--yes` | never ask |
| `--user` | install into `~/.local`, no root for the app itself |
| `--venv`, `--venv=PATH`, `--no-venv` | control the private Python environment |
| `--extras` | also install `mediapipe`, for background replacement without a green screen |
| `--skip-tests`, `--no-launch` | install only |

To look around without installing anything: `python3 run.py` (needs PyQt5, OpenCV 4 and NumPy).

## Remove

Use **Settings → Uninstall Camaloop**, or run:

```bash
camaloop --uninstall        # or: sudo apt remove camaloop
```

A window shows every file as it goes, with a progress bar, and the terminal prints the same. You get a
notification at the start and the end. Without a desktop it all happens in the terminal. To remove your
settings too, tick the box in Settings or run `./uninstall.sh --user --purge` (or `--system`). Virtual
cameras and the camera driver are left alone.

<p align="center">
  <img src="docs/screenshots/uninstall.png" alt="The uninstall window">
</p>

## Five minutes to being live

1. On **Virtual cameras**, press **New camera** and name it. You will be asked for your password.
2. On **Studio**, pick your real camera under **Source** and press **Start camera**.
3. Switch on effects in the list on the right.
4. Press **Share with other apps**. The light turns red while the picture is going out.
5. In the other app, choose your virtual camera by name. Restart the app if it was already open.

A short [demo video](docs/demo.mp4) shows the interface.

## What it does

- **32 effects:** framing, crop, zoom, green screen, background replacement, face hiding and warping,
  colour, film looks, weather, text, picture or video overlays and more. Saved looks bring a set back.
- **Sources:** a webcam, a network camera (RTSP or HTTP), a video file, a still image, the screen
  (X11 and Wayland) or a test pattern.
- **Capture:** photos, video recording, freeze and before/after compare.
- **Virtual cameras:** create, rename, remove and keep them after a reboot, without typing commands.

<p align="center">
  <img src="docs/screenshots/effects.png" alt="Effects switched on">
</p>
<p align="center">
  <img src="docs/screenshots/virtual-cameras.png" alt="Virtual cameras">
</p>
<p align="center">
  <img src="docs/screenshots/documentation.png" alt="Built-in manual">
</p>
<p align="center">
  <img src="docs/screenshots/settings.png" alt="Settings">
</p>
<p align="center">
  <img src="docs/screenshots/activity.png" alt="Activity log">
</p>

The screenshots use a drawn picture and stand-in cameras.

| Keys | Action |
|---|---|
| Space | take a photo |
| Ctrl+R | start or stop recording |
| Ctrl+L | start or stop sharing |
| Ctrl+K | start or stop the camera |
| Ctrl with `+`, `-`, `0` | zoom in, out, reset |

## When something goes wrong

Start with `camaloop --check`. It tests each part and says what is missing.

| Symptom | What to do |
|---|---|
| No cameras listed | `sudo usermod -aG video $USER`, then log out and back in |
| Cannot create a virtual camera | install `v4l2loopback-dkms`. With Secure Boot the module must be signed |
| The other app does not show the camera | restart that app. Chrome and Zoom need the "capture-only device" box ticked |
| Faces come out blue in the other app | on **Settings**, set what the camera is fed to `YU12` |
| Face effects are greyed out | install `opencv-data`, and use OpenCV 4 (version 5 removed the face finder) |
| Screen capture is black on Wayland | install `xdg-desktop-portal` and the portal for your desktop |
| The window does not open after a pip install | use `opencv-python-headless`, not `opencv-python` |

## Development

```bash
python3 tools/selftest.py                 # every effect over a test frame
python3 -m unittest discover -s tests     # the test suite
python3 tools/smoketest.py                # builds and draws the interface
python3 tools/verify_pipeline.py          # end to end, needs v4l2loopback
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for how it fits together and [CONTRIBUTING.md](CONTRIBUTING.md) to
change it. The tests use stand-ins for the camera driver, the desktop portal and root commands. Real
hardware still needs `verify_pipeline.py` on your own machine.

## License

[MIT](LICENSE). PyQt5, which Camaloop uses, has its own GPL or commercial licence: see [NOTICE](NOTICE).
