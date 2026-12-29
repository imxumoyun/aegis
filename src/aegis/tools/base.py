"""Aegis' hands, the parts that work the same everywhere. Platform classes (linux.py, hyprland.py, windows.py)
override what their system does differently.

Every tool returns a small dict that Gemini reads back. A method that a platform can't do returns
UNSUPPORTED and is left out of the tools Gemini sees (see `supports`).
"""
import datetime as dt
import io
import logging
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import webbrowser
from urllib.parse import quote_plus

from ..notify import notify
from ..paths import HOME, IS_WINDOWS

log = logging.getLogger("aegis")
NO_WINDOW = 0x08000000 if IS_WINDOWS else 0  # CREATE_NO_WINDOW: no console flashing up on Windows


class Unsupported(Exception):
    pass


def which(name):
    return shutil.which(name)


def run(cmd, timeout=10, **kw):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW, **kw)
        return (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return "timeout"
    except FileNotFoundError:
        return f"{cmd[0]}: topilmadi"


def scoped(cmd):
    """When Aegis runs as a systemd service, run cmd in its own scope: otherwise an app it starts lives in Aegis'
    cgroup and is killed whenever Aegis restarts."""
    if not IS_WINDOWS and os.environ.get("INVOCATION_ID") and shutil.which("systemd-run"):
        return ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--", *cmd]
    return cmd


def bg(cmd, **kw):
    """Start a program that should outlive Aegis."""
    if IS_WINDOWS:
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, **kw)
    else:
        subprocess.Popen(scoped(cmd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, **kw)


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def score_name(q, *names):
    """How well a spoken name matches an app name: 4 exact, 3 prefix, 2 whole word, 1 substring, 0 none."""
    best = 0
    for n in names:
        n = norm(n)
        if not n:
            continue
        s = 4 if q == n else 3 if n.startswith(q) else 2 if q in n.split() else 1 if q in n else 0
        best = max(best, s)
    return best


BLOCKED = re.compile(
    r"(\bsudo\b|\brm\s+-[a-z]*r|\bmkfs|\bdd\s+if=|\bshutdown\b|\breboot\b|\bpoweroff\b|:\(\)\s*\{|>\s*/dev/sd|"
    r"\bchmod\s+-R\s+777\s+/|omarchy-system-factory-reset|omarchy-reinstall|"
    r"remove-item\b.*-recurse|\brmdir\s+/s|\bdel\s+/[sq]|\bformat\s+[a-z]:|\bdiskpart\b|stop-computer|restart-computer|"
    r"\breg\s+delete\b|bcdedit|vssadmin)", re.I)

WINDOW_ACTIONS_DOC = {
    "minimize": "dockga/vazifalar paneliga yashirish (faqat 'yashir' deyilsa)",
    "maximize": "butun ekranga kattalashtirish", "restore": "asl o'lchamiga qaytarish",
    "fullscreen": "to'liq ekran", "close": "yopish",
}


class Desktop:
    name = "generic"
    os_desc = platform.system()
    window_actions = ["close"]
    shell_name = "bash"
    _last_shot = {"x": 0, "y": 0, "w": 1, "h": 1}  # the last screenshot's area, in click coordinates

    # ------------------------------------------------------------ what this platform can do
    missing: set = set()  # tools this machine can't do after all (a needed program is missing, say)

    def supports(self, tool: str) -> bool:
        """A tool is offered to Gemini when its method is not an unsupported stub and nothing it needs is missing."""
        fn = getattr(type(self), tool, None)
        return fn is not None and not getattr(fn, "_unsupported", False) and tool not in self.missing

    def prompt_hints(self) -> str:
        return ""

    # ------------------------------------------------------------ apps and windows (platform specific)
    def open_app(self, name: str):
        return {"error": "bu tizimda dastur ochib bo'lmaydi"}
    open_app._unsupported = True

    def close_app(self, name: str = "active", all_windows: bool = False):
        return {"error": "bu tizimda oynani yopib bo'lmaydi"}
    close_app._unsupported = True

    def list_windows(self):
        return {"error": "bu tizimda oynalar ro'yxatini olib bo'lmaydi"}
    list_windows._unsupported = True

    def focus_window(self, query: str):
        return {"error": "bu tizimda oynaga o'tib bo'lmaydi"}
    focus_window._unsupported = True

    def window(self, action: str, app: str = ""):
        return {"error": "bu tizimda oynani boshqarib bo'lmaydi"}
    window._unsupported = True

    # ------------------------------------------------------------ web
    def open_url(self, url: str):
        if not re.match(r"^[a-z]+://", url):
            url = "https://" + url
        self._browser(url)
        return {"result": f"{url} brauzerda ochildi"}

    def open_in_browser(self, query: str, site: str = "google"):
        q = quote_plus(query)
        url = {"youtube": f"https://www.youtube.com/results?search_query={q}",
               "maps": f"https://www.google.com/maps/search/{q}"}.get(site, f"https://www.google.com/search?q={q}")
        self._browser(url)
        return {"result": "brauzerda ochildi"}

    def _browser(self, url):
        webbrowser.open(url)

    def youtube_play(self, query: str, music: bool = False):
        """First YouTube result through yt-dlp (over IPv4, which is faster on many networks), opened in the browser."""
        try:
            import yt_dlp
            opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True,
                    "source_address": "0.0.0.0", "socket_timeout": 15}
            with yt_dlp.YoutubeDL(opts) as y:
                info = y.extract_info(f"ytsearch1:{query}", download=False)
            entry = (info.get("entries") or [None])[0]
        except Exception as e:
            return {"error": f"YouTube javob bermadi: {str(e)[:120]}"}
        if not entry or not entry.get("id"):
            return {"error": "video topilmadi"}
        host = "music.youtube.com" if music else "www.youtube.com"
        self._browser(f"https://{host}/watch?v={entry['id']}")
        return {"result": "qo'yildi", "title": entry.get("title", "")}

    # ------------------------------------------------------------ media, sound, screen (platform specific)
    def media(self, action: str):
        return {"error": "bu tizimda pleerni boshqarib bo'lmaydi"}
    media._unsupported = True

    def volume(self, action: str, percent: int = 10):
        return {"error": "bu tizimda ovozni boshqarib bo'lmaydi"}
    volume._unsupported = True

    def brightness(self, action: str, percent: int = 10):
        return {"error": "bu tizimda yorug'likni boshqarib bo'lmaydi"}
    brightness._unsupported = True

    def lock_screen(self):
        return {"error": "bu tizimda ekranni qulflab bo'lmaydi"}
    lock_screen._unsupported = True

    # ------------------------------------------------------------ screen, mouse, keyboard
    def capture_screen(self):
        """JPEG of the main screen. Returns (bytes, (width, height)); records the area for click()."""
        import mss
        from PIL import Image
        with mss.mss() as m:
            mon = m.monitors[1] if len(m.monitors) > 1 else m.monitors[0]
            shot = m.grab(mon)
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        self._last_shot = {"x": mon["left"], "y": mon["top"], "w": mon["width"], "h": mon["height"]}
        return self._jpeg(img)

    @staticmethod
    def _jpeg(img, max_w=1600):
        if img.width > max_w:
            img = img.resize((max_w, round(img.height * max_w / img.width)))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=75)
        return buf.getvalue(), (img.width, img.height)

    def screenshot(self, mode: str = "fullscreen"):
        """Saves a screenshot of the screen into Pictures."""
        jpg, _ = self.capture_screen()
        folder = HOME / "Pictures"
        folder.mkdir(exist_ok=True)
        path = folder / f"aegis-{dt.datetime.now():%Y%m%d-%H%M%S}.jpg"
        path.write_bytes(jpg)
        return {"result": f"skrinshot saqlandi: {path.name}"}

    def _to_screen(self, x, y):
        s = self._last_shot
        return (max(0, min(1000, float(x))) / 1000 * s["w"] + s["x"],
                max(0, min(1000, float(y))) / 1000 * s["h"] + s["y"])

    def click(self, x: float, y: float, button: str = "left", double: bool = False):
        return {"error": "bu tizimda sichqonchani boshqarib bo'lmaydi"}
    click._unsupported = True

    def scroll(self, direction: str = "down", amount: int = 5, x: float = 500, y: float = 500):
        return {"error": "bu tizimda aylantirib bo'lmaydi"}
    scroll._unsupported = True

    def press_keys(self, keys: str):
        return {"error": "bu tizimda tugma bosib bo'lmaydi"}
    press_keys._unsupported = True

    def type_text(self, text: str):
        return {"error": "bu tizimda matn yozib bo'lmaydi"}
    type_text._unsupported = True

    # ------------------------------------------------------------ apps that work the same everywhere
    def telegram_open_chat(self, chat: str):
        """Telegram Desktop: open a chat by name through its search (Ctrl+F, the name, Enter)."""
        r = self.focus_window("telegram")
        if "error" in r:
            r = self.open_app("telegram")
            if "error" in r:
                return {"error": "Telegram o'rnatilmagan yoki topilmadi"}
            for _ in range(30):
                time.sleep(0.3)
                if "error" not in self.focus_window("telegram"):
                    break
            time.sleep(1.5)
        time.sleep(0.4)
        r = self.press_keys("Escape ctrl+f ctrl+a")
        if "error" in r:
            return r
        self.type_text(chat)
        time.sleep(1.3)
        self.press_keys("Return")
        time.sleep(0.5)
        return {"result": f"'{chat}' qidirildi va birinchi natija ochildi"}

    def reminder(self, minutes: int, text: str = ""):
        minutes = max(1, int(minutes))
        msg = text or "Eslatma"
        t = threading.Timer(minutes * 60, notify, args=(msg, "Aegis eslatmasi"))
        t.daemon = True
        t.start()
        return {"result": f"{minutes} daqiqadan keyin eslatiladi (Aegis yoniq tursa)"}

    def system_info(self):
        import psutil
        info = {"time": dt.datetime.now().strftime("%Y-%m-%d %H:%M, %A"), "os": self.os_desc}
        try:
            b = psutil.sensors_battery()
            if b:
                info["battery"] = f"{round(b.percent)}%"
                info["charging"] = bool(b.power_plugged)
        except Exception:
            pass
        try:
            info["memory_used"] = f"{round(psutil.virtual_memory().percent)}%"
            info["cpu"] = f"{round(psutil.cpu_percent(interval=0.3))}%"
            info["disk_free_gb"] = round(psutil.disk_usage(str(HOME)).free / 1e9)
        except Exception:
            pass
        return info

    def run_command(self, command: str):
        if BLOCKED.search(command):
            return {"error": "bu buyruq xavfsizlik uchun bloklangan; foydalanuvchi o'zi terminalda bajarsin"}
        notify(command, "Aegis buyruq bajarmoqda")
        log.info("run_command: %s", command)
        try:
            if IS_WINDOWS:
                r = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True,
                                   timeout=20, cwd=HOME, creationflags=NO_WINDOW)
            else:
                r = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=20, cwd=HOME,
                                   executable=which("bash") or None)
            return {"exit_code": r.returncode, "output": (r.stdout + r.stderr).strip()[-2000:]}
        except subprocess.TimeoutExpired:
            return {"error": "20 soniyada tugamadi"}


def session_kind():
    """x11 | wayland | windows | mac"""
    if IS_WINDOWS:
        return "windows"
    if os.uname().sysname == "Darwin":
        return "mac"
    if os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland":
        return "wayland"
    return "x11"
