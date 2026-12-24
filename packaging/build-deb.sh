#!/usr/bin/env bash
#
# Build a .deb for Debian and Ubuntu:
#
#     ./packaging/build-deb.sh
#     sudo apt install ./camaloop_1.0.0_all.deb
#
# Only needs dpkg-deb, which is already on every Debian-based system.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/camaloop/__init__.py")"
[ -n "$VERSION" ] || { echo "Could not read the version number." >&2; exit 1; }

PKG="camaloop"
# Whoever builds the package owns it. Falls back to your git identity.
MAINTAINER="${MAINTAINER:-$(git config user.name 2>/dev/null || echo "Khavish Auckaloo") <$(git config user.email 2>/dev/null || echo a.khavish.personal@gmail.com)>}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

echo "Building $PKG $VERSION"

install -d "$STAGE/DEBIAN" \
           "$STAGE/usr/share/$PKG" \
           "$STAGE/usr/bin" \
           "$STAGE/usr/share/applications" \
           "$STAGE/usr/share/icons/hicolor/scalable/apps" \
           "$STAGE/usr/share/doc/$PKG"

cp -r "$ROOT/camaloop" "$STAGE/usr/share/$PKG/"
# The diagnostics travel with the app, so --check works after install.
install -d "$STAGE/usr/share/$PKG/tools"
install -m 644 "$ROOT/tools/verify_pipeline.py" "$STAGE/usr/share/$PKG/tools/"
install -m 644 "$ROOT/tools/selftest.py" "$STAGE/usr/share/$PKG/tools/"
find "$STAGE/usr/share/$PKG" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

cat > "$STAGE/usr/bin/$PKG" <<'EOF'
#!/usr/bin/env bash
# The distribution's packages live under /usr/bin/python3. If the python3
# first on PATH is a conda, pyenv or virtualenv one it will not see them,
# so the first interpreter that can import them is used.
RUN='import sys; sys.path.insert(0, "/usr/share/camaloop"); from camaloop.app import main; sys.exit(main())'
for py in /usr/bin/python3 python3; do
    command -v "$py" >/dev/null 2>&1 || continue
    if "$py" -c 'import PyQt5, cv2, numpy' >/dev/null 2>&1; then
        exec "$py" -c "$RUN" "$@"
    fi
done
exec /usr/bin/python3 -c "$RUN" "$@"
EOF
chmod 755 "$STAGE/usr/bin/$PKG"

install -m 755 "$ROOT/uninstall.sh" "$STAGE/usr/share/$PKG/uninstall.sh"
install -m 644 "$HERE/$PKG.desktop" "$STAGE/usr/share/applications/$PKG.desktop"
install -m 644 "$HERE/$PKG.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/$PKG.svg"
install -m 644 "$ROOT/README.md" "$STAGE/usr/share/doc/$PKG/README.md"
install -m 644 "$ROOT/CHANGELOG.md" "$STAGE/usr/share/doc/$PKG/CHANGELOG.md"
install -m 644 "$ROOT/NOTICE" "$STAGE/usr/share/doc/$PKG/NOTICE"

# Debian wants a machine-readable copyright file rather than a bare licence,
# and it wants the GPL itself referenced from /usr/share/common-licenses
# instead of copied into every package.
cat > "$STAGE/usr/share/doc/$PKG/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: camaloop
Upstream-Contact: Khavish Auckaloo <a.khavish.personal@gmail.com>
Source: https://github.com/khavishauckaloo/camaloop

Files: *
Copyright: 2026 Khavish Auckaloo
License: Expat

Files: camaloop/data/haarcascade_frontalface_default.xml
       camaloop/data/haarcascade_eye.xml
Copyright: 2000 Intel Corporation
License: Intel-OpenCV
Comment: OpenCV's face and eye detectors, copied unchanged from the OpenCV
 distribution. Each file carries the Intel License Agreement verbatim in its
 own header, which is where the full text of that licence lives.

License: Expat
 Permission is hereby granted, free of charge, to any person obtaining a copy
 of this software and associated documentation files (the "Software"), to deal
 in the Software without restriction, including without limitation the rights
 to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 copies of the Software, and to permit persons to whom the Software is
 furnished to do so, subject to the following conditions:
 .
 The above copyright notice and this permission notice shall be included in all
 copies or substantial portions of the Software.
 .
 THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 SOFTWARE.

License: Intel-OpenCV
 Redistribution and use in source and binary forms, with or without
 modification, are permitted provided that redistributions retain the
 copyright notice, the list of conditions and the disclaimer; that
 redistributions in binary form reproduce them in the accompanying
 materials; and that neither the name of Intel Corporation nor the names of
 its contributors are used to endorse or promote derived products without
 specific prior written permission.
 .
 This software is provided by the copyright holders and contributors "as is"
 and any express or implied warranties, including the implied warranties of
 merchantability and fitness for a particular purpose, are disclaimed. The
 full text accompanies each file in camaloop/data/.
EOF

cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: video
Priority: optional
Architecture: all
Maintainer: $MAINTAINER
Depends: python3 (>= 3.8), python3-pyqt5, python3-opencv, python3-numpy
Recommends: v4l2loopback-dkms, v4l2loopback-utils, polkitd | policykit-1,
 python3-pil, ffmpeg, qtwayland5, python3-gi, xdg-desktop-portal
Suggests: python3-mediapipe, gstreamer1.0-pipewire, grim,
 xdg-desktop-portal-gnome | xdg-desktop-portal-kde | xdg-desktop-portal-wlr
Homepage: https://github.com/khavishauckaloo/camaloop
Description: Live camera effects and virtual camera management
 Camaloop applies effects to a webcam as it runs and publishes the result
 as a virtual camera, so browsers, video calls and recorders see the edited
 picture as an ordinary device.
 .
 It includes framing and zoom, exposure and colour correction, green screen
 and background replacement, face hiding, stylising filters, and text and
 logo overlays. Virtual cameras can be created, renamed, resized and removed
 from the interface without touching a terminal.
EOF

# Shared by every maintainer script: notify whoever is at the desktop.
NOTIFY='notify() {
    command -v notify-send >/dev/null 2>&1 || return 0
    command -v runuser >/dev/null 2>&1 || return 0
    for bus in /run/user/*/bus; do
        [ -S "$bus" ] || continue
        uid="${bus#/run/user/}"; uid="${uid%/bus}"
        [ "$uid" -ge 1000 ] 2>/dev/null || continue
        who="$(id -nu "$uid" 2>/dev/null)" || continue
        runuser -u "$who" -- env DBUS_SESSION_BUS_ADDRESS="unix:path=$bus" \
            notify-send --app-name=Camaloop --icon=camaloop "$1" "$2" >/dev/null 2>&1 || true
    done
}'

write_script() {   # write_script NAME  (body on stdin)
    { printf '#!/bin/sh\nset -e\n%s\n' "$NOTIFY"; cat; } > "$STAGE/DEBIAN/$1"
    chmod 755 "$STAGE/DEBIAN/$1"
}

write_script preinst <<'EOF'
case "$1" in
    install) echo "Installing Camaloop..."; notify "Installing Camaloop" "Installation has started." ;;
    upgrade) echo "Updating Camaloop..."; notify "Updating Camaloop" "The update has started." ;;
esac
exit 0
EOF

write_script postinst <<'EOF'
if [ "$1" = "configure" ]; then
    echo "[##########----------] 1/2  Refreshing the application menu"
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -v /usr/share/applications || true
    fi
    echo "[####################] 2/2  Refreshing the icon cache"
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -tf /usr/share/icons/hicolor || true
    fi
    echo "Camaloop installed. Two things worth doing:"
    echo "  - add yourself to the video group:  sudo usermod -aG video \$USER"
    echo "  - install the virtual camera driver: sudo apt install v4l2loopback-dkms"
    notify "Camaloop installed" "Installation has finished."
fi
exit 0
EOF

# Removal from a terminal opens the progress window on the desktop of whoever
# ran sudo. When the window itself started the removal, CAMALOOP_UI is set.
# The log lives in a fresh root-owned directory: a fixed name in a shared
# place could be pointed somewhere else by another user.
write_script prerm <<'EOF'
if [ "$1" = "remove" ]; then
    echo "Uninstalling Camaloop. These files will be removed:"
    dpkg -L camaloop | while read -r f; do [ -f "$f" ] && echo "  $f"; done || true
    if [ -z "${CAMALOOP_UI:-}" ]; then
        notify "Uninstalling Camaloop" "Removal has started."
        if [ -n "${SUDO_USER:-}" ] && [ -n "${DISPLAY:-}" ] && command -v runuser >/dev/null 2>&1; then
            rm -rf /run/camaloop-uninstall
            mkdir -m 755 /run/camaloop-uninstall
            LOG=/run/camaloop-uninstall/log
            printf '@@STEP 1 2 Removing the package files\n' > "$LOG"
            chmod 644 "$LOG"
            home="$(getent passwd "$SUDO_USER" | cut -d: -f6)"
            (cd /usr/share/camaloop && setsid runuser -u "$SUDO_USER" -- env \
                HOME="$home" DISPLAY="$DISPLAY" XAUTHORITY="${XAUTHORITY:-$home/.Xauthority}" \
                PYTHONPATH=/usr/share/camaloop PYTHONDONTWRITEBYTECODE=1 \
                /usr/bin/python3 -m camaloop.uninstaller --follow "$LOG" \
                >/dev/null 2>&1 &) || true
            sleep 2      # let it load its code before the files go
        fi
    fi
fi
exit 0
EOF

write_script postrm <<'EOF'
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    rm -rf /usr/share/camaloop
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications || true
    fi
    echo "Camaloop has been uninstalled."
    if [ -z "${CAMALOOP_UI:-}" ] && [ "$1" = "remove" ]; then
        LOG=/run/camaloop-uninstall/log
        if [ -f "$LOG" ]; then
            {
                echo "Removed the package files, the menu entry and the icon."
                echo "@@STEP 2 2 Refreshing the desktop's caches"
                echo "@@END 0"
            } >> "$LOG"
        fi
        notify "Camaloop uninstalled" "Removal has finished."
    fi
fi
exit 0
EOF

OUT="$ROOT/${PKG}_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT" >/dev/null

echo
echo "Built $OUT"
dpkg-deb --info "$OUT" | sed -n '1,12p'
echo
echo "Install it with:"
echo "    sudo apt install $OUT"
