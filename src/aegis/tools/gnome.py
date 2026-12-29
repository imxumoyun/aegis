"""GNOME Shell on Wayland, through Aegis' own GNOME extension (integrations/gnome).

GNOME lets no ordinary program list windows, press keys or move the mouse on Wayland. The extension runs inside
GNOME Shell and offers that over D-Bus to whoever can read its token file (Aegis). install() puts it in place;
GNOME loads a newly installed extension only at the next login.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from ..paths import HOME, STATE_DIR

UUID = "aegis@imxumoyun.github.io"
SRC = Path(__file__).resolve().parent.parent / "integrations" / "gnome" / UUID
DEST = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share")) / "gnome-shell/extensions" / UUID
TOKEN_FILE = STATE_DIR / "gnome-token"  # the extension writes it to $XDG_STATE_HOME/aegis, the same folder
PATH, IFACE = "/io/github/imxumoyun/Aegis", "io.github.imxumoyun.Aegis"

# X keysym names Aegis uses (wtype/xdotool style) -> keyval
KEYSYMS = {
    "Return": 0xff0d, "Escape": 0xff1b, "Tab": 0xff09, "BackSpace": 0xff08, "Delete": 0xffff, "space": 0x20,
    "Up": 0xff52, "Down": 0xff54, "Left": 0xff51, "Right": 0xff53, "Home": 0xff50, "End": 0xff57,
    "Prior": 0xff55, "Next": 0xff56, "Insert": 0xff63, "Print": 0xff61, "Menu": 0xff67,
    "ctrl": 0xffe3, "shift": 0xffe1, "alt": 0xffe9, "logo": 0xffeb, "altgr": 0xfe03,
    "XF86AudioPlay": 0x1008ff14, "XF86AudioNext": 0x1008ff17, "XF86AudioPrev": 0x1008ff16,
    "XF86AudioRaiseVolume": 0x1008ff13, "XF86AudioLowerVolume": 0x1008ff11, "XF86AudioMute": 0x1008ff12,
}
KEYSYMS.update({f"F{i}": 0xffbe + i - 1 for i in range(1, 13)})


def keyval(name):
    if name in KEYSYMS:
        return KEYSYMS[name]
    if len(name) == 1:
        cp = ord(name)
        return cp if cp < 0x100 else 0x01000000 + cp
    return None


def is_gnome():
    return "gnome" in (os.environ.get("XDG_CURRENT_DESKTOP") or "").lower()


class GnomeShell:
    """Calls into the extension. Every call raises on failure (not installed, not loaded yet, old token...)."""

    def __init__(self):
        self._conn = None

    def _call(self, method, sig="", *args, timeout=10):
        from jeepney import DBusAddress, MessageType, new_method_call
        from jeepney.io.blocking import open_dbus_connection
        token = TOKEN_FILE.read_text().strip()
        if self._conn is None:
            self._conn = open_dbus_connection(bus="SESSION")
        addr = DBusAddress(PATH, bus_name="org.gnome.Shell", interface=IFACE)
        try:
            reply = self._conn.send_and_get_reply(new_method_call(addr, method, "s" + sig, (token, *args)),
                                                  timeout=timeout)
        except Exception:
            self._conn = None
            raise
        if reply.header.message_type == MessageType.error:
            raise RuntimeError(f"{method}: {reply.body[0] if reply.body else reply.header}")
        return reply.body[0] if reply.body else None

    def available(self):
        try:
            return self._call("Version", timeout=3) >= 1
        except Exception:
            return False

    def windows(self):
        return json.loads(self._call("ListWindows"))

    def window_action(self, wid, action):
        return self._call("WindowAction", "ts", int(wid), action)

    def activate_app(self, desktop_id):
        return self._call("ActivateApp", "s", desktop_id)

    def press(self, keyvals):
        self._call("PressKeys", "au", list(keyvals))

    def type_text(self, text):
        self._call("TypeText", "s", text, timeout=120)

    def click(self, x, y, button=1, count=1):
        self._call("Click", "dduu", float(x), float(y), button, count)

    def scroll(self, x, y, steps):
        self._call("Scroll", "ddi", float(x), float(y), int(steps))

    def screen_size(self):
        return tuple(self._call("ScreenSize"))

    def screenshot(self, path):
        return self._call("Screenshot", "s", str(path), timeout=20)


def installed():
    return (DEST / "metadata.json").is_file()


def install():
    """Copy the extension into the user's extensions and turn it on. Returns True if a new login is needed."""
    fresh = not installed() or (SRC / "extension.js").read_bytes() != (DEST / "extension.js").read_bytes()
    if fresh:
        if DEST.exists():
            shutil.rmtree(DEST)
        shutil.copytree(SRC, DEST)
    subprocess.run(["gsettings", "set", "org.gnome.shell", "disable-user-extensions", "false"], capture_output=True)
    r = subprocess.run(["gnome-extensions", "enable", UUID], capture_output=True, text=True)
    if r.returncode != 0:  # GNOME has not seen the extension yet (it scans at login): add it to the list directly
        cur = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                             capture_output=True, text=True).stdout.strip()
        try:
            lst = json.loads(cur.removeprefix("@as ").replace("'", '"'))
        except ValueError:
            lst = []
        if UUID not in lst:
            lst.append(UUID)
            subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", json.dumps(lst)],
                           capture_output=True)
    return fresh or not GnomeShell().available()


def uninstall():
    subprocess.run(["gnome-extensions", "disable", UUID], capture_output=True)
    if DEST.exists():
        shutil.rmtree(DEST)
    TOKEN_FILE.unlink(missing_ok=True)
