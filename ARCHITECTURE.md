# Architecture

Camaloop takes frames from one source, runs them through a list of effects and writes them to a
`v4l2loopback` device that other programs open as a webcam.

## The parts

```mermaid
flowchart LR
  S[Camera, file, network,<br>screen, image] --> E[Engine thread]
  E --> P[Effect pipeline]
  P --> V[v4l2 output] --> A[Zoom, Meet, OBS, browser]
  P --> R[Preview, recording, photos]
  U[Qt interface] -- settings --> E
  U -- parameters --> P
  U -- create and remove --> L[loopback manager] -- pkexec or sudo --> K[v4l2loopback]
```

## Modules

| Module | What it does |
|---|---|
| `core/v4l2.py` | Talks to `/dev/video*` with plain `ioctl` calls and converts pixel formats |
| `core/loopback.py` | Creates, edits, removes and persists virtual cameras |
| `core/engine.py` | The capture thread: read, process, send, record |
| `core/effects.py` | Every effect and the pipeline that runs them |
| `core/faces.py` | Finds faces (OpenCV cascades, or mediapipe if present) and steadies them |
| `core/screen.py` | Screen capture through X11, the desktop portal or grim |
| `core/settings.py`, `core/presets.py` | Settings, autostart and saved looks |
| `ui/` | One file per tab, plus the theme and shared widgets |
| `uninstaller.py`, `notify.py` | The uninstall window and desktop notifications |

## The life of a frame

1. The engine reads a frame from the source. While frozen it reuses the last one and drains the camera.
2. The pipeline runs each enabled effect in the fixed order of the list.
3. The frame goes to the virtual camera in the format the driver agreed to (`YU12` by default).
4. If recording, the frame is written as many times as the clock says are due, so the file keeps real time.
5. The preview is updated at most about 32 times a second.

## Decisions

| Decision | Why |
|---|---|
| No V4L2 binding library | A few `ioctl` calls are enough and add no dependency |
| Capture on its own thread | A slow effect must not freeze the window |
| One effect failing is skipped and logged | The picture must not stop in the middle of a call |
| Effects declare their parameters | The interface builds its controls from them |
| OpenCV below 5 | Version 5 removed the face finder the face effects use |
| Headless OpenCV wheel | The full wheel ships a second Qt that breaks the window |

## Installing and removing

`setup.sh` installs dependencies and then calls `install.sh`, which copies the app and `uninstall.sh`.
The `.deb` is built by `packaging/build-deb.sh`.

`uninstall.sh` is the single removal path for all three kinds of install. With a desktop it opens
`uninstaller.py`, which runs the script again with `--worker` and reads `@@STEP n total text` lines to drive
the progress bar. When the removal starts with `apt remove`, the package scripts write the same lines to a
log in a root-owned folder under `/run`, and the window follows it.

## Safety rules

- Only single commands run as root, through `pkexec` or `sudo -n`. The app itself never does.
- Camera names are cleaned before they reach a module option or a config file.
- A camera that another program has open is never removed or renamed.
- The window does not close half way through an uninstall it is running.

## Release

Change the version in `camaloop/__init__.py`, `pyproject.toml` and `VERSION`, add a `CHANGELOG.md` entry,
then push a tag such as `v1.0.0`. The release workflow runs the tests, builds the `.deb` and publishes it.
