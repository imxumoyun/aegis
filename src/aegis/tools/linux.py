"""Linux in general: GNOME, KDE, XFCE, Cinnamon... on X11 or Wayland (Ubuntu, Fedora, Mint, Arch, ...).

What works depends on the session:
- X11: everything, through xdotool and wmctrl.
- GNOME Wayland: GNOME lets no ordinary program list windows, press keys or move the mouse, so Aegis brings a small
  GNOME Shell extension that does (gnome.py); it starts working after the next login.
- KDE Wayland: windows through kdotool if it is installed; no mouse or keyboard.
- wlroots compositors (Sway, Hyprland, river, ...): keyboard through wtype, mouse through a virtual pointer.
"""
import glob
import importlib.util
import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path

from .base import HOME, Desktop, bg, norm, run, score_name, scoped, session_kind, which
from . import gnome

KEYNAMES = {"enter": "Return", "return": "Return", "esc": "Escape", "escape": "Escape", "tab": "Tab", "space": "space",
            "backspace": "BackSpace", "delete": "Delete", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
            "home": "Home", "end": "End", "pageup": "Prior", "pagedown": "Next"}
MODS = {"ctrl": "ctrl", "control": "ctrl", "shift": "shift", "alt": "alt", "altgr": "altgr", "super": "logo",
        "win": "logo", "windows": "logo", "meta": "logo", "logo": "logo", "mod4": "logo", "cmd": "logo"}
WLROOTS = ("sway", "hyprland", "river", "wayfire", "labwc", "dwl", "hikari", "qtile", "niri")


def parse_combo(combo):
    """'ctrl+shift+t' -> (['ctrl', 'shift'], 't') with modifier names as wtype uses them."""
    parts = [p for p in combo.split("+") if p]
    mods = []
    for p in parts[:-1]:
        n = p.lower()
        for suffix in ("_l", "_r", "left", "right"):
            if n.endswith(suffix) and n[: -len(suffix)] in MODS:
                n = n[: -len(suffix)]
        if n in MODS:
            mods.append(MODS[n])
    key = parts[-1] if parts else ""
    key = KEYNAMES.get(key.lower(), key if len(key) > 1 else key.lower())
    return mods, key


def os_release():
    try:
        d = dict(l.split("=", 1) for l in Path("/etc/os-release").read_text().splitlines() if "=" in l)
        return d.get("PRETTY_NAME", "Linux").strip('"')
    except Exception:
        return "Linux"


def desktop_name():
    return (os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or "").split(":")[0]


# ---------------------------------------------------------------- .desktop entries
def data_dirs():
    dirs = [Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share"))]
    dirs += [Path(d) for d in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if d]
    dirs += [Path("/var/lib/flatpak/exports/share"), HOME / ".local/share/flatpak/exports/share",
             Path("/var/lib/snapd/desktop")]
    seen, out = set(), []
    for d in dirs:
        a = d / "applications"
        if a not in seen and a.is_dir():
            seen.add(a)
            out.append(a)
    return out


def desktop_entries():
    out, ids = [], set()
    for d in data_dirs():
        for f in sorted(glob.glob(f"{d}/**/*.desktop", recursive=True)):
            did = os.path.relpath(f, d).replace("/", "-")
            if did in ids:
                continue  # an earlier directory overrides it
            ids.add(did)
            e = {"id": did, "path": f, "name": None, "generic": "", "keywords": "", "wmclass": "", "exec": "",
                 "hidden": False, "names": []}
            try:
                section = None
                for line in open(f, errors="ignore"):
                    line = line.strip()
                    if line.startswith("["):
                        section = line
                        continue
                    if section != "[Desktop Entry]":
                        continue
                    k, _, v = line.partition("=")
                    if k == "Name" and not e["name"]:
                        e["name"] = v
                    elif k.startswith("Name[") and k[5:7] in LANGS:
                        e["names"].append(v)  # the app's name in the user's language ("Fayllar", "Файлы")
                    elif k == "GenericName":
                        e["generic"] = v
                    elif k == "Keywords":
                        e["keywords"] = v
                    elif k == "StartupWMClass":
                        e["wmclass"] = v
                    elif k == "Exec":
                        e["exec"] = v
                    elif line in ("NoDisplay=true", "Hidden=true", "Type=Link"):
                        e["hidden"] = True
            except OSError:
                continue
            if e["name"] and not e["hidden"]:
                out.append(e)
    return out


def find_entry(name):
    q = norm(name)
    best = None
    for e in desktop_entries():
        s = score_name(q, e["name"], e["id"].removesuffix(".desktop").split(".")[-1], e["id"].removesuffix(".desktop"),
                       *e["names"])
        if not s and q in norm(e["generic"] + " " + e["keywords"]).split():
            s = 1  # "calculator" finds GNOME Calculator through its GenericName
        if s and (best is None or s > best[0]):
            best = (s, e)
    return best[1] if best else None


LANGS = {(os.environ.get(v) or "")[:2] for v in ("LANG", "LANGUAGE", "LC_MESSAGES")} | {"uz", "ru"}


def launch_entry(e):
    """Start a .desktop entry by its file (gtk-launch by id fails when the service's XDG_DATA_DIRS lacks the
    Flatpak folders). Returns an error text or ''."""
    if which("gio"):
        out = run(scoped(["gio", "launch", e["path"]]), timeout=15)
        if not out or "error" not in out.lower():
            return ""
    cmd = re.sub(r"%[a-zA-Z]", "", e["exec"]).strip()
    try:
        bg(shlex.split(cmd))
        return ""
    except (OSError, ValueError) as ex:
        return str(ex)


class LinuxDesktop(Desktop):
    name = "linux"

    def __init__(self):
        self.session = session_kind()
        self.desktop = desktop_name()
        self.os_desc = f"{os_release()}, {self.desktop or 'Linux'} ({self.session})"
        self.wlroots = self.session == "wayland" and self.desktop.lower() in WLROOTS
        self.x11 = self.session == "x11"
        self.missing = set()
        self.gnome = None
        self.gnome_pending = False  # GNOME without the extension running yet
        if self.session == "wayland" and gnome.is_gnome():
            g = gnome.GnomeShell()
            if g.available():
                self.gnome = g
            else:
                self.gnome_pending = True
        self.wintool = ("gnome" if self.gnome else "wmctrl" if self.x11 and which("wmctrl")
                        else "kdotool" if which("kdotool") else None)
        if not self.wintool:
            self.missing |= {"list_windows", "focus_window", "window"}
        if self.gnome:
            pass  # the extension does keys, mouse and screenshots
        elif self.x11:
            if not which("xdotool"):
                self.missing |= {"press_keys", "type_text", "click", "scroll", "telegram_open_chat"}
        elif self.wlroots:
            if not which("wtype"):
                self.missing |= {"press_keys", "type_text", "telegram_open_chat"}
            if importlib.util.find_spec("pywayland") is None:
                self.missing |= {"click", "scroll"}
        else:  # GNOME / KDE Wayland: no input injection for normal programs
            self.missing |= {"press_keys", "type_text", "click", "scroll", "telegram_open_chat"}
        if not self._can_capture():
            self.missing |= {"look_at_screen", "screenshot"}
        if not which("playerctl"):
            self.missing.add("media")
        if not (which("wpctl") or which("pactl")):
            self.missing.add("volume")
        if not which("brightnessctl"):
            self.missing.add("brightness")
        if self.wintool is None and not self.x11 and not self.wlroots:
            self.missing.add("close_app")

    def prompt_hints(self):
        h = [f"- Bu kompyuter: {self.os_desc}."]
        if self.gnome_pending:
            h.append("- Oynalarni ko'rish/yopish, tugma bosish va sichqoncha uchun Aegis'ning GNOME kengaytmasi kerak: "
                     "foydalanuvchi 'aegis setup' qilib, keyin tizimdan bir marta chiqib-kirsin. So'ralsa, shuni ayt.")
        elif "press_keys" in self.missing:
            h.append("- Bu sessiyada tugma bosish, matn yozish va sichqoncha ishlamaydi; so'ralsa, buni qisqa ayt.")
        return "\n".join(h)

    # ------------------------------------------------------------ apps
    ALIASES = {
        "terminal": ["x-terminal-emulator", "xdg-terminal-exec", "gnome-terminal", "kgx", "ptyxis", "konsole",
                     "xfce4-terminal", "alacritty", "kitty", "foot", "xterm"],
        "files": ["nautilus", "dolphin", "nemo", "thunar", "pcmanfm"],
        "file manager": ["nautilus", "dolphin", "nemo", "thunar", "pcmanfm"],
        "settings": ["gnome-control-center", "systemsettings", "xfce4-settings-manager", "cinnamon-settings"],
        "calculator": ["gnome-calculator", "kcalc", "galculator", "qalculate-gtk"],
    }

    def open_app(self, name: str):
        key = name.lower().strip()
        if key in ("browser", "web browser", "internet"):
            r = self.focus_window("browser") if self.wintool else {"error": ""}
            if "error" not in r:
                return {"result": "brauzerga o'tildi"}
            self._browser("https://www.google.com")
            return {"result": "brauzer ochildi"}
        if self.wintool:
            r = self.focus_window(key)
            if "error" not in r:
                return {"result": f"{r['window']['app']} allaqachon ochiq edi, unga o'tildi"}
        for exe in self.ALIASES.get(key, []):
            if which(exe):
                e = find_entry(exe)
                if self.gnome and e:
                    try:
                        if self.gnome.activate_app(e["id"]):
                            return {"result": f"{e['name']} ochildi"}
                    except Exception:
                        pass
                bg([exe])
                return {"result": f"{name} ochildi"}
        e = find_entry(key)
        if not e:
            return {"error": f"'{name}' nomli dastur topilmadi"}
        if self.gnome:
            try:
                if self.gnome.activate_app(e["id"]):  # GNOME opens it, or brings its window forward
                    self._focus_new(e["id"])
                    return {"result": f"{e['name']} ochildi"}
            except Exception:
                pass
        err = launch_entry(e)
        return {"error": f"{e['name']} ochilmadi: {err[:150]}"} if err else {"result": f"{e['name']} ochildi"}

    def _focus_new(self, desktop_id, wait=4.0):
        """GNOME: once the app's window is there, make sure it has the focus, so what is said next (type, press)
        goes to it."""
        end = time.time() + wait
        while time.time() < end:
            for w in self.gnome.windows():
                if w["app_id"] == desktop_id:
                    if not w["focused"]:
                        self.gnome.window_action(w["id"], "activate")
                    time.sleep(1.0)  # a window that has just appeared is not ready for a paste yet
                    return
            time.sleep(0.25)

    def _browser(self, url):
        if which("xdg-open"):
            bg(["xdg-open", url])
        else:
            super()._browser(url)

    # ------------------------------------------------------------ windows: wmctrl (X11) or kdotool (KDE)
    def _windows(self):
        out = []
        if self.wintool == "gnome":
            for w in self.gnome.windows():
                out.append({"id": str(w["id"]), "app": w["app"] or w["wm_class"], "focused": w["focused"],
                            "cls": f"{w['wm_class']} {w['app_id'].removesuffix('.desktop')} {w['app']}",
                            "title": w["title"]})
        elif self.wintool == "wmctrl":
            for line in run(["wmctrl", "-lx"]).splitlines():
                p = line.split(None, 4)
                if len(p) >= 4 and p[1] != "-1":
                    out.append({"id": p[0], "app": p[2].split(".")[-1], "cls": p[2], "title": p[4] if len(p) > 4 else ""})
        elif self.wintool == "kdotool":
            for wid in run(["kdotool", "search", "--class", "."]).split():
                out.append({"id": wid, "app": run(["kdotool", "getwindowclassname", wid]),
                            "cls": run(["kdotool", "getwindowclassname", wid]), "title": run(["kdotool", "getwindowname", wid])})
        return out

    def _active_id(self):
        if self.wintool == "gnome":
            return next((w["id"] for w in self._windows() if w["focused"]), "")
        if self.wintool == "wmctrl" and which("xdotool"):
            try:
                return hex(int(run(["xdotool", "getactivewindow"])))
            except ValueError:
                return ""
        if self.wintool == "kdotool":
            return run(["kdotool", "getactivewindow"])
        return ""

    BROWSERS = r"chrome|chromium|firefox|brave|vivaldi|opera|edge|epiphany|librewolf|zen"

    def _match(self, query):
        q = norm(query)
        wins = self._windows()
        if q in ("browser", "web browser"):
            return [w for w in wins if re.search(self.BROWSERS, w["cls"], re.I)]
        scored = []
        for w in wins:
            s = score_name(q, w["app"], w["cls"]) * 2 or (1 if q and q in norm(w["title"]) else 0)
            if s:
                scored.append((s, w))
        return [w for _, w in sorted(scored, key=lambda x: -x[0])]

    def list_windows(self):
        if self.wintool == "gnome":
            wins = [{"app": w["app"], "title": w["title"][:80], "focused": w["focused"]} for w in self._windows()]
            return {"windows": wins, "count": len(wins)}
        act = self._active_id()
        wins = [{"app": w["app"], "title": w["title"][:80], "focused": int(w["id"], 16) == int(act, 16)
                 if act.startswith("0x") and w["id"].startswith("0x") else w["id"] == act} for w in self._windows()]
        return {"windows": wins, "count": len(wins)}

    def focus_window(self, query: str):
        if not self.wintool:
            return {"error": "oynalarga o'tish bu sessiyada ishlamaydi"}
        wins = self._match(query)
        if not wins:
            return {"error": f"'{query}' oynasi topilmadi"}
        w = wins[0]
        if self.wintool == "gnome":
            self.gnome.window_action(w["id"], "activate")
        elif self.wintool == "wmctrl":
            run(["wmctrl", "-i", "-a", w["id"]])
        else:
            run(["kdotool", "windowactivate", w["id"]])
        return {"result": "o'tildi", "window": {"app": w["app"], "title": w["title"][:80]}}

    def close_app(self, name: str = "active", all_windows: bool = False):
        if name in ("", "active", "this", "current"):
            wid = self._active_id()
            if wid and self.wintool == "gnome":
                self.gnome.window_action(wid, "close")
            elif wid and self.wintool == "wmctrl":
                run(["wmctrl", "-i", "-c", wid])
            elif wid and self.wintool == "kdotool":
                run(["kdotool", "windowclose", wid])
            elif self.x11 or self.wlroots:
                self.press_keys("alt+F4")
            else:
                return {"error": "faol oynani yopib bo'lmadi"}
            return {"result": "faol oyna yopildi"}
        if not self.wintool:
            return {"error": "nom bo'yicha oyna yopish bu sessiyada ishlamaydi"}
        wins = self._match(name)
        if not wins:
            return {"error": f"'{name}' oynasi topilmadi"}
        targets = wins if all_windows else wins[:1]
        for w in targets:
            if self.wintool == "gnome":
                self.gnome.window_action(w["id"], "close")
            else:
                run(["wmctrl", "-i", "-c", w["id"]] if self.wintool == "wmctrl" else ["kdotool", "windowclose", w["id"]])
        return {"result": f"{len(targets)} ta oyna yopildi"}

    window_actions = ["minimize", "maximize", "restore", "fullscreen", "close"]

    def window(self, action: str, app: str = ""):
        if app:
            r = self.focus_window(app)
            if "error" in r:
                return r
            time.sleep(0.2)
        if action == "close":
            return self.close_app("active")
        wid = self._active_id()
        if not wid:
            return {"error": "faol oyna yo'q"}
        if self.wintool == "gnome":
            if action not in self.window_actions:
                return {"error": f"noma'lum amal: {action}"}
            self.gnome.window_action(wid, action)
            return {"result": "bajarildi"}
        if self.wintool == "kdotool":
            if action == "minimize":
                run(["kdotool", "windowminimize", wid])
                return {"result": "bajarildi"}
            return {"error": "bu sessiyada faqat minimize va close ishlaydi"}
        b = {"maximize": "add,maximized_vert,maximized_horz", "restore": "remove,maximized_vert,maximized_horz",
             "fullscreen": "toggle,fullscreen"}.get(action)
        if action == "minimize":
            out = run(["xdotool", "windowminimize", wid]) if which("xdotool") else "xdotool yo'q"
        elif b:
            if action == "restore":
                run(["wmctrl", "-i", "-r", wid, "-b", "remove,fullscreen"])
            out = run(["wmctrl", "-i", "-r", wid, "-b", b])
        else:
            return {"error": f"noma'lum amal: {action}"}
        return {"error": out} if out else {"result": "bajarildi"}

    # ------------------------------------------------------------ media, sound, light, lock
    def media(self, action: str):
        a = {"play_pause": "play-pause", "play": "play", "pause": "pause", "next": "next", "previous": "previous"}
        if action == "status":
            return {"result": run(["playerctl", "metadata", "--format", "{{status}}: {{artist}} - {{title}}"]) or
                    "hech narsa o'ynamayapti"}
        if action not in a:
            return {"error": "noma'lum amal"}
        out = run(["playerctl", a[action]])
        return {"result": out or "bajarildi"}

    def _volume_now(self):
        if which("wpctl"):
            return run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
        return run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"]).split("/")[1].strip() if "/" in run(
            ["pactl", "get-sink-volume", "@DEFAULT_SINK@"]) else ""

    def volume(self, action: str, percent: int = 10):
        p = max(0, min(100, abs(int(percent))))
        wp = bool(which("wpctl"))
        if action == "set":
            cmd = ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{p}%"] if wp else \
                ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{p}%"]
        elif action in ("up", "down"):
            sign = "+" if action == "up" else "-"
            cmd = ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{p}%{sign}"] if wp else \
                ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{sign}{p}%"]
        elif action == "mute_toggle":
            cmd = ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"] if wp else \
                ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"]
        elif action == "mic_mute_toggle":
            cmd = ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"] if wp else \
                ["pactl", "set-source-mute", "@DEFAULT_SOURCE@", "toggle"]
        else:
            return {"error": "noma'lum amal"}
        out = run(cmd)
        return {"error": out} if out else {"result": self._volume_now() or "bajarildi"}

    def brightness(self, action: str, percent: int = 10):
        p = max(1, min(100, int(percent)))
        arg = {"set": f"{p}%", "up": f"+{p}%", "down": f"{p}%-"}.get(action)
        if not arg:
            return {"error": "noma'lum amal"}
        run(["brightnessctl", "set", arg])
        return {"result": "bajarildi"}

    def lock_screen(self):
        if which("loginctl"):
            run(["loginctl", "lock-session"])
        elif which("xdg-screensaver"):
            run(["xdg-screensaver", "lock"])
        else:
            return {"error": "qulflash buyrug'i topilmadi"}
        return {"result": "ekran qulflandi"}

    # ------------------------------------------------------------ screen
    def _can_capture(self):
        if self.x11 or self.gnome:
            return True
        return bool(which("grim") and self.wlroots) or bool(which("gnome-screenshot")) or bool(which("spectacle"))

    def capture_screen(self):
        if self.x11:
            return super().capture_screen()
        from PIL import Image
        import io
        import tempfile
        if self.gnome:
            from ..paths import STATE_DIR
            path = STATE_DIR / "screen.png"
            try:
                self.gnome.screenshot(path)
                img = Image.open(path)
                img.load()
            finally:
                path.unlink(missing_ok=True)
            w, h = self.gnome.screen_size()  # clicks go in the shell's (logical) coordinates
            self._last_shot = {"x": 0, "y": 0, "w": w, "h": h}
            return self._jpeg(img)
        if self.wlroots and which("grim"):
            data = subprocess.run(["grim", "-s", "1", "-t", "png", "-"], capture_output=True, timeout=10).stdout
            img = Image.open(io.BytesIO(data))
            x0, y0, x1, y1 = self.layout_box(fallback=(0, 0, img.width, img.height))
            self._last_shot = {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0}
            return self._jpeg(img)
        else:
            with tempfile.TemporaryDirectory() as td:
                path = os.path.join(td, "s.png")
                if which("gnome-screenshot"):
                    run(["gnome-screenshot", "-f", path], timeout=15)
                else:
                    run(["spectacle", "-b", "-n", "-f", "-o", path], timeout=15)
                img = Image.open(path)
                img.load()
        self._last_shot = {"x": 0, "y": 0, "w": img.width, "h": img.height}
        return self._jpeg(img)

    # ------------------------------------------------------------ keyboard and mouse
    def press_keys(self, keys: str):
        """One or more shortcuts separated by spaces, e.g. 'ctrl+t', 'Return', 'Escape ctrl+f'."""
        for combo in keys.split():
            mods, key = parse_combo(combo)
            if self.gnome:
                kv = [gnome.keyval(m) for m in mods] + [gnome.keyval(key)]
                if None in kv:
                    return {"error": f"noma'lum tugma: {combo}"}
                self.gnome.press(kv)
                time.sleep(0.15)
                continue
            if self.x11:
                xmods = ["super" if m == "logo" else "ISO_Level3_Shift" if m == "altgr" else m for m in mods]
                out = run(["xdotool", "key", "--clearmodifiers", "+".join(xmods + [key])])
            else:
                args = ["wtype"]
                for m in mods:
                    args += ["-M", m]
                args += ["-k", key]
                for m in reversed(mods):
                    args += ["-m", m]
                out = run(args)
            if out:
                return {"error": out}
            time.sleep(0.15)
        return {"result": "bosildi"}

    def type_text(self, text: str):
        if self.gnome:
            self.gnome.type_text(text)
        elif self.x11:
            run(["xdotool", "type", "--delay", "12", "--", text], timeout=60)
        else:
            run(["wtype", "--", text], timeout=60)
        return {"result": "yozildi"}

    def click(self, x: float, y: float, button: str = "left", double: bool = False):
        lx, ly = self._to_screen(x, y)
        if self.gnome:
            self.gnome.click(lx, ly, {"left": 1, "middle": 2, "right": 3}.get(button, 1), 2 if double else 1)
            return {"result": "bosildi"}
        if self.x11:
            b = {"left": "1", "middle": "2", "right": "3"}.get(button, "1")
            run(["xdotool", "mousemove", str(int(lx)), str(int(ly)), "click", "--repeat", "2" if double else "1", b])
            return {"result": "bosildi"}
        from .wl_pointer import Pointer
        p = Pointer(self.layout_box())
        try:
            p.click(lx, ly, button if button in ("left", "right", "middle") else "left", bool(double))
        finally:
            p.close()
        return {"result": "bosildi"}

    def scroll(self, direction: str = "down", amount: int = 5, x: float = 500, y: float = 500):
        lx, ly = self._to_screen(x, y)
        n = max(1, abs(int(amount)))
        if self.gnome:
            self.gnome.scroll(lx, ly, -n if direction == "up" else n)
            return {"result": "aylantirildi"}
        if self.x11:
            run(["xdotool", "mousemove", str(int(lx)), str(int(ly)), "click", "--repeat", str(n),
                 "4" if direction == "up" else "5"])
            return {"result": "aylantirildi"}
        from .wl_pointer import Pointer
        p = Pointer(self.layout_box())
        try:
            p.scroll(lx, ly, n * (-1 if direction == "up" else 1))
        finally:
            p.close()
        return {"result": "aylantirildi"}

    def layout_box(self, fallback=None):
        """(x0, y0, x1, y1) of all outputs in compositor layout coordinates (wlroots)."""
        if which("swaymsg"):
            try:
                outs = [o["rect"] for o in json.loads(run(["swaymsg", "-t", "get_outputs"])) if o.get("active")]
                return (min(o["x"] for o in outs), min(o["y"] for o in outs),
                        max(o["x"] + o["width"] for o in outs), max(o["y"] + o["height"] for o in outs))
            except Exception:
                pass
        if fallback:
            return fallback
        s = self._last_shot
        return (s["x"], s["y"], s["x"] + s["w"], s["y"] + s["h"])
