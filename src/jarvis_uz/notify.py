"""Desktop notifications: notify-send on Linux, the tray icon's balloon on Windows."""
import logging
import shutil
import subprocess

from .paths import IS_LINUX, IS_MAC

log = logging.getLogger("jarvis")
_tray = None  # set by tray.py on Windows


def set_tray(icon):
    global _tray
    _tray = icon


def notify(text: str, title: str = "Jarvis"):
    log.info("notify: %s", text)
    try:
        if IS_LINUX and shutil.which("notify-send"):
            subprocess.Popen(["notify-send", "-a", "Jarvis", "-t", "4000", title, text],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif IS_MAC:
            subprocess.Popen(["osascript", "-e", f'display notification {text!r} with title {title!r}'])
        elif _tray is not None:
            _tray.notify(text, title)
    except Exception as e:  # a notification must never break Jarvis
        log.debug("notify failed: %r", e)
