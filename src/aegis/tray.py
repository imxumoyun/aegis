"""Windows: an icon by the clock. Its color shows the state; its menu talks, ends, sets the key, turns Aegis off."""
import os
import subprocess
import sys

from PIL import Image, ImageDraw

from . import keys
from .notify import set_tray
from .paths import ENV_FILE, LOG_FILE

COLORS = {"idle": (120, 130, 140), "connecting": (230, 170, 30), "listening": (34, 200, 110),
          "speaking": (60, 140, 240), "working": (170, 90, 230), "off": (80, 80, 80)}
LABELS = {"idle": "kutyapti (\"Hey Aegis\")", "connecting": "ulanmoqda", "listening": "eshityapti",
          "speaking": "gapiryapti", "working": "bajaryapti", "off": "o'chiq"}


def icon_image(phase):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((4, 4, 60, 60), fill=COLORS.get(phase, COLORS["idle"]))
    d.rounded_rectangle((25, 14, 39, 38), radius=7, fill="white")  # a microphone
    d.arc((19, 24, 45, 46), 0, 180, fill="white", width=3)
    d.line((32, 46, 32, 52), fill="white", width=3)
    return img


def update(icon, phase):
    icon.icon = icon_image(phase)
    icon.title = f"Aegis: {LABELS.get(phase, phase)}"


def start_tray(loop, aegis):
    import pystray

    def call(fn):
        return lambda icon, item: loop.call_soon_threadsafe(fn)

    def set_key(icon, item):
        # A separate process: tkinter wants its own main thread.
        subprocess.Popen([sys.executable, "-m", "aegis", "setup", "--key-only"], creationflags=0x08000000)

    def turn_off(icon, item):
        from . import service
        service.disable_autostart()
        loop.call_soon_threadsafe(aegis.cmd_quit)

    menu = pystray.Menu(
        pystray.MenuItem("Gaplashish", call(aegis.cmd_talk), default=True),
        pystray.MenuItem("Suhbatni tugatish", call(aegis.cmd_end)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Google API kalitini qo'yish…", set_key),
        pystray.MenuItem("Kalit olish sahifasi", lambda i, it: keys.open_key_page()),
        pystray.MenuItem("Sozlamalar fayli", lambda i, it: os.startfile(str(ENV_FILE))),
        pystray.MenuItem("Log", lambda i, it: os.startfile(str(LOG_FILE))),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Aegisni o'chirish", turn_off),
    )
    icon = pystray.Icon("aegis", icon_image("idle"), "Aegis", menu)
    icon.run_detached()
    set_tray(icon)
    return icon
