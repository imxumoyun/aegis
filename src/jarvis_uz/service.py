"""Starting Jarvis at login, and turning it on and off.

"Off" means off until you turn it on again: `jarvis stop` (the bar's switch, the tray's "o'chirish") also removes
the autostart, so Jarvis does not come back by itself after the next login. `jarvis start` turns both on.

- Linux with a systemd graphical session (GNOME, KDE, Omarchy/Hyprland via uwsm, ...): a systemd user unit.
- Other Linux desktops: ~/.config/autostart/jarvis.desktop and a background process.
- Windows: the HKCU\\...\\Run registry value "Jarvis" and a background process without a console.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import control
from .paths import CONFIG_DIR, HOME, IS_LINUX, IS_MAC, IS_WINDOWS, LOG_FILE

UNIT_NAME = "jarvis.service"
UNIT_FILE = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "systemd/user" / UNIT_NAME
XDG_AUTOSTART = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "autostart/jarvis.desktop"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def python_cmd(gui=False):
    """How to run Jarvis with this very installation's Python."""
    exe = sys.executable
    if IS_WINDOWS and gui:
        w = Path(exe).with_name("pythonw.exe")
        if w.exists():
            exe = str(w)
    return [exe, "-m", "jarvis_uz"]


def _sysctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def uses_systemd() -> bool:
    if not IS_LINUX or not shutil.which("systemctl"):
        return False
    if os.environ.get("JARVIS_NO_SYSTEMD") == "1":
        return False
    if UNIT_FILE.exists():
        return True
    return _sysctl("is-active", "graphical-session.target").stdout.strip() == "active"


def _write_unit():
    cmd = " ".join(f'"{c}"' if " " in c else c for c in python_cmd())
    UNIT_FILE.parent.mkdir(parents=True, exist_ok=True)
    UNIT_FILE.write_text(f"""[Unit]
Description=Jarvis voice assistant (Hey Jarvis + Gemini Live)
After=graphical-session.target pipewire.service
PartOf=graphical-session.target

[Service]
ExecStart={cmd} run
ExecStopPost={cmd} mark-off
Restart=on-failure
RestartSec=5

[Install]
WantedBy=graphical-session.target
""")
    _sysctl("daemon-reload")


def enable_autostart():
    if uses_systemd():
        _write_unit()
        _sysctl("enable", UNIT_NAME)
    elif IS_WINDOWS:
        import winreg
        cmd = subprocess.list2cmdline(python_cmd(gui=True) + ["run"])
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "Jarvis", 0, winreg.REG_SZ, cmd)
    elif IS_LINUX:
        XDG_AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
        cmd = " ".join(python_cmd())
        XDG_AUTOSTART.write_text(f"""[Desktop Entry]
Type=Application
Name=Jarvis
Comment=Jarvis voice assistant
Exec={cmd} run
X-GNOME-Autostart-enabled=true
NoDisplay=true
""")


def disable_autostart():
    if IS_LINUX and UNIT_FILE.exists():
        _sysctl("disable", UNIT_NAME)
    if IS_WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, "Jarvis")
        except FileNotFoundError:
            pass
    if XDG_AUTOSTART.exists():
        XDG_AUTOSTART.unlink()


def autostart_enabled() -> bool:
    if uses_systemd():
        return _sysctl("is-enabled", UNIT_NAME).stdout.strip() == "enabled"
    if IS_WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.QueryValueEx(k, "Jarvis")
                return True
        except FileNotFoundError:
            return False
    return XDG_AUTOSTART.exists()


def _spawn():
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if IS_WINDOWS:
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # detached, own group, no console
    else:
        kw["start_new_session"] = True
    subprocess.Popen(python_cmd(gui=True) + ["run"], cwd=str(HOME), **kw)


def is_running() -> bool:
    if uses_systemd():
        return _sysctl("is-active", UNIT_NAME).stdout.strip() in ("active", "activating")
    return control.running()


def start():
    """Turn Jarvis on, now and at every login."""
    if uses_systemd():
        _write_unit()
        r = _sysctl("enable", "--now", UNIT_NAME)
        return r.returncode == 0
    enable_autostart()
    if not control.running():
        _spawn()
        for _ in range(40):
            time.sleep(0.5)
            if control.running():
                break
    return control.running()


def stop():
    """Turn Jarvis off, now and at login, until `jarvis start`."""
    if uses_systemd():
        _sysctl("disable", "--now", UNIT_NAME)
    else:
        disable_autostart()
        control.send("quit")
        for _ in range(20):
            if not control.running():
                break
            time.sleep(0.3)
    return True


def restart():
    if uses_systemd():
        if _sysctl("is-enabled", UNIT_NAME).stdout.strip() != "enabled":
            return start()
        _write_unit()
        return _sysctl("restart", UNIT_NAME).returncode == 0
    control.send("quit")
    for _ in range(20):
        if not control.running():
            break
        time.sleep(0.3)
    return start()


def status_text() -> str:
    on = is_running()
    auto = autostart_enabled()
    how = "systemd (jarvis.service)" if uses_systemd() else "Windows Run" if IS_WINDOWS else "autostart" \
        if not IS_MAC else "qo'lda"
    state = "yoniq" if on else "o'chiq"
    boot = "o'zi ishga tushadi" if auto else "ishga tushmaydi"
    return f"Jarvis: {state}\nKompyuter yonganda: {boot} ({how})\nSozlamalar: {CONFIG_DIR}\nLog: {LOG_FILE}"


def remove():
    stop()
    disable_autostart()
    if UNIT_FILE.exists():
        UNIT_FILE.unlink()
        _sysctl("daemon-reload")
