#!/usr/bin/env bash
#
# Remove Camaloop.
#
#   ./uninstall.sh                 the copy installed for everyone
#   ./uninstall.sh --user          the copy installed just for you
#   ./uninstall.sh --deb           the .deb package
#
#   --purge       remove your settings and saved looks too
#   --no-window   stay in the terminal
#
# With a desktop session a window shows each step and a progress bar; the
# terminal shows the same lines. Virtual cameras and the v4l2loopback driver
# are left alone.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KIND=system
WORKER=0
WINDOW=1
PURGE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --user)      KIND=user ;;
    --system)    KIND=system ;;
    --deb)       KIND=deb ;;
    --worker)    WORKER=1 ;;
    --no-window) WINDOW=0 ;;
    --purge)     PURGE=1 ;;
    -h|--help)   awk 'NR>1 && /^#/ {sub(/^# ?/,""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
    *)           echo "Unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

# CAMALOOP_PREFIX is for trying the script against a scratch directory.
case "$KIND" in
  user)   PREFIX="${CAMALOOP_PREFIX:-$HOME/.local}" ;;
  *)      PREFIX="${CAMALOOP_PREFIX:-/usr/local}" ;;
esac
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/camaloop"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/camaloop.desktop"

notify() {
  [ "$WORKER" -eq 0 ] || return 0      # the window sends its own
  command -v notify-send >/dev/null 2>&1 &&
    notify-send --app-name=Camaloop --icon=camaloop "$1" "$2" >/dev/null 2>&1 || true
}

TOTAL=5
[ "$KIND" = deb ] && TOTAL=2
step() {
  if [ "$WORKER" -eq 1 ]; then
    printf '@@STEP %d %d %s\n' "$1" "$TOTAL" "$2"
  else
    local filled=$(( ($1 - 1) * 30 / TOTAL )) bar="" i
    for ((i = 0; i < 30; i++)); do
      if [ "$i" -lt "$filled" ]; then bar+="#"; else bar+="-"; fi
    done
    printf '\n[%s] %d/%d  %s\n' "$bar" "$1" "$TOTAL" "$2"
  fi
}

# Hand over to the window when there is a desktop to show it on.
if [ "$WORKER" -eq 0 ] && [ "$WINDOW" -eq 1 ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
  for py in "${CAMALOOP_PYTHON:-python3}" /usr/bin/python3; do
    command -v "$py" >/dev/null 2>&1 || continue
    if PYTHONPATH="$HERE" "$py" -c 'import PyQt5.QtWidgets, camaloop.uninstaller' >/dev/null 2>&1; then
      # Ask for the password here, where it can be typed, before the window opens.
      if [ "$KIND" != user ] && [ "$(id -u)" -ne 0 ] && [ -t 0 ] && command -v sudo >/dev/null 2>&1; then
        sudo -v || true
      fi
      args=(--kind "$KIND" --script "$HERE/uninstall.sh")
      [ "$PURGE" -eq 1 ] && args+=(--purge)
      PYTHONPATH="$HERE" exec "$py" -m camaloop.uninstaller "${args[@]}"
    fi
  done
  echo "No window here (PyQt5 is missing), so carrying on in the terminal."
fi

SUDO=""
if [ "$KIND" != user ] && [ "$(id -u)" -ne 0 ] && [ -z "${CAMALOOP_PREFIX:-}" ]; then
  command -v sudo >/dev/null 2>&1 || { echo "Run this with root rights." >&2; exit 1; }
  SUDO=sudo
fi

if [ "$WORKER" -eq 0 ]; then
  notify "Uninstalling Camaloop" "Removal has started."
  finished() {
    local code=$?
    if [ "$code" -eq 0 ]; then
      notify "Camaloop uninstalled" "Removal has finished."
    else
      notify "Camaloop uninstall failed" "See the terminal for details."
    fi
  }
  trap finished EXIT
fi

if [ "$KIND" = deb ]; then
  step 1 "Removing the camaloop package with apt"
  $SUDO env CAMALOOP_UI=1 apt-get remove -y camaloop
  step 2 "Checking nothing is left in /usr/share/camaloop"
  [ ! -e /usr/share/camaloop ] || ls -la /usr/share/camaloop
else
  step 1 "Removing the application files"
  $SUDO rm -rfv "$PREFIX/lib/camaloop"
  step 2 "Removing the camaloop command"
  $SUDO rm -fv "$PREFIX/bin/camaloop"
  step 3 "Removing the menu entry and icon"
  $SUDO rm -fv "$PREFIX/share/applications/camaloop.desktop" \
              "$PREFIX/share/icons/hicolor/scalable/apps/camaloop.svg"
  step 4 "Refreshing the desktop's caches"
  if command -v update-desktop-database >/dev/null 2>&1; then
    $SUDO update-desktop-database -v "$PREFIX/share/applications" 2>&1 || true
  fi
  if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    $SUDO gtk-update-icon-cache -tf "$PREFIX/share/icons/hicolor" 2>&1 || true
  fi
  step 5 "Removing your login entry"
  # As root there is no "you" to speak of; the entry belongs to a user.
  if [ "$(id -u)" -ne 0 ] || [ -n "${CAMALOOP_PREFIX:-}" ]; then
    rm -fv "$AUTOSTART"
  elif [ -n "${SUDO_USER:-${PKEXEC_UID:-}}" ]; then
    who="${SUDO_USER:-$(id -nu "$PKEXEC_UID")}"
    home="$(getent passwd "$who" | cut -d: -f6)"
    rm -fv "$home/.config/autostart/camaloop.desktop"
  fi
fi

# The window removes settings itself, as you and not as root.
if [ "$PURGE" -eq 1 ] && [ "$WORKER" -eq 0 ]; then
  echo "Removing your settings and saved looks"
  rm -rfv "$CONFIG"
fi

echo
echo "Camaloop has been uninstalled."
[ "$PURGE" -eq 1 ] || echo "Your saved looks are still in $CONFIG"
echo "Virtual cameras and the v4l2loopback driver were left alone."
