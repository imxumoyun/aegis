#!/bin/bash
# Aegis on a real GNOME Shell, headless, in a Fedora container (used by CI):
#   podman run --rm -v "$PWD":/src:ro fedora:43 bash -c \
#     "dnf install -y gnome-shell gnome-text-editor gnome-calculator python3-dbusmock python3-jeepney \
#        python3-pillow mesa-dri-drivers xorg-x11-server-Xwayland dbus-daemon && dbus-run-session -- bash /src/tests/gnome/run.sh"
# GNOME Shell needs a system bus with logind, accounts and UPower: python-dbusmock provides them, as in GNOME's CI.
set -e
export XDG_RUNTIME_DIR=/tmp/xdg XDG_CURRENT_DESKTOP=GNOME XDG_SESSION_TYPE=wayland WAYLAND_DISPLAY=wayland-0
export PYTHONPATH=/src/src
mkdir -p -m 700 "$XDG_RUNTIME_DIR" /run/dbus
dbus-daemon --system --fork
python3 -m dbusmock --template logind --system >/tmp/mock-logind.log 2>&1 &
python3 -m dbusmock --template accounts_service --system >/tmp/mock-accounts.log 2>&1 &
# and UPower: else GNOME Shell starts the real upowerd, which crashes without hardware (and leaves core dumps)
python3 -m dbusmock --template upower --system >/tmp/mock-upower.log 2>&1 &
sleep 2
gnome-shell --version

start_shell() {
    gnome-shell --headless --virtual-monitor 1280x800 >>/tmp/shell.log 2>&1 &
    SHELL_PID=$!
    for _ in $(seq 60); do
        gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.freedesktop.DBus.Peer.Ping >/dev/null 2>&1 && break
        sleep 1
    done
    sleep 3
}

# 1. GNOME is running without the extension: `aegis setup` installs and enables it; it loads at the next login.
start_shell
python3 -c "
from aegis.tools import gnome
need = gnome.install()
print('install() says a new login is needed:', need)
assert need and gnome.installed()
"
gsettings get org.gnome.shell enabled-extensions | grep -q 'aegis@imxumoyun.github.io'

# 2. "Log in again": restart the shell, the extension is loaded.
kill $SHELL_PID; wait $SHELL_PID 2>/dev/null || true
start_shell
python3 /src/tests/gnome/test_gnome.py || { echo '--- shell log'; tail -40 /tmp/shell.log; exit 1; }
if grep -E 'JS (ERROR|WARNING).*aegis' /tmp/shell.log; then echo 'extension logged errors'; exit 1; fi
echo "GNOME OK"
