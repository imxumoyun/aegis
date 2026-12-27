"""Hyprland (and Omarchy on top of it): windows, workspaces and the whole desktop through hyprctl.

Hyprland 0.57+ with a Lua config takes Lua dispatchers (`hl.dsp.focus{...}`); older ones the classic
`focuswindow address:...` form. Both are handled: the kind is probed once at start.
On Omarchy the tools go through Omarchy's own scripts, so the OSD, notifications and focus behave like the keys.
"""
import json
import re
from pathlib import Path

from .base import bg, norm, run, which
from .linux import LinuxDesktop, find_entry, launch_entry


def _lua_str(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


class HyprlandDesktop(LinuxDesktop):
    name = "hyprland"

    def __init__(self):
        super().__init__()
        self.wlroots = True
        self.omarchy = bool(which("omarchy-theme-current")) or Path("/usr/share/omarchy").is_dir()
        probe = run(["hyprctl", "dispatch", "hl.dsp.jarvis_probe()"])
        self.lua = "nil value" in probe or "hl.dispatch" in probe
        self.os_desc = ("Omarchy (Arch Linux, Hyprland)" if self.omarchy else f"{self.os_desc.split(',')[0]}, Hyprland")
        self.missing -= {"list_windows", "focus_window", "window", "close_app", "look_at_screen", "screenshot"}
        if not which("grim"):
            self.missing |= {"look_at_screen"}
        if self.omarchy:
            self.missing -= {"media", "volume", "brightness"}
        if not self.omarchy:
            self.missing |= {"toggle", "theme", "open_menu", "power_profile", "screen_record"}

    def prompt_hints(self):
        h = [f"- Bu kompyuter: {self.os_desc}.",
             "- \"Oynani kichraytir\" = window smaller, \"asl holiga qaytar\" = window tile. minimize faqat \"yashir\" "
             "deyilsa.",
             "- Wayland: xdotool ishlamaydi. Tugmalar: press_keys (\"super+t\", \"ctrl+t\"), matn: type_text."]
        return "\n".join(h)

    # ------------------------------------------------------------ hyprctl
    def _d(self, lua, legacy):
        """Run a dispatcher in whichever syntax this Hyprland takes."""
        if self.lua:
            return run(["hyprctl", "dispatch", lua])
        return run(["hyprctl", "dispatch", *legacy.split(" ", 1)])

    def _j(self, what):
        try:
            return json.loads(run(["hyprctl", what, "-j"]))
        except Exception:
            return [] if what in ("clients", "monitors") else {}

    def _focus(self, addr):
        return self._d(f'hl.dsp.focus({{ window = "address:{addr}" }})', f"focuswindow address:{addr}")

    def _bg(self, cmd):
        if which("uwsm"):  # own systemd scope, so the app outlives Jarvis, like Omarchy's keybindings do it
            bg(["uwsm", "app", "--", *cmd])
        else:
            bg(cmd)

    def _browser(self, url):
        if which("omarchy-launch-browser"):
            self._bg(["omarchy-launch-browser", url])
        else:
            super()._browser(url)

    GENERIC = {
        "terminal": r"foot|alacritty|kitty|ghostty|org\.omarchy\.terminal|com\.mitchellh\.ghostty|wezterm|konsole",
        "browser": r"google-chrome|chromium|firefox|brave|helium|vivaldi|zen",
        "chrome": r"google-chrome|chromium",
        "files": r"nautilus|thunar|dolphin|nemo", "file manager": r"nautilus|thunar|dolphin|nemo",
        "telegram": r"telegram", "editor": r"code|zed|neovide|nvim",
        "calculator": r"omacalc|calculator|qalculate", "claude": r"anthropic\.claude",
    }

    def _match(self, query):
        q = norm(query)
        if not q:
            return []
        clients = self._j("clients")
        if q in self.GENERIC:
            pat = re.compile(self.GENERIC[q], re.I)
            hits = [c for c in clients if pat.search(c.get("class") or "") or pat.search(c.get("initialClass") or "")]
            if hits:
                return sorted(hits, key=lambda c: c.get("focusHistoryID", 99))
        scored = []
        for c in clients:
            ws = c.get("workspace", {})
            if ws.get("id", 0) < 0 and "minimized" not in str(ws.get("name", "")):
                continue
            cls, title, icls = norm(c.get("class")), norm(c.get("title")), norm(c.get("initialClass"))
            s = 5 if q in (cls, icls) else 4 if cls.startswith(q) or icls.startswith(q) or q in cls.split() else \
                3 if q in cls or q in icls else 2 if re.search(r"\b" + re.escape(q) + r"\b", title) else 1 if q in title else 0
            if s:
                scored.append((s, -c.get("focusHistoryID", 99), c))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        return [c for *_, c in scored]

    @staticmethod
    def _describe(c):
        return {"app": c.get("class"), "title": (c.get("title") or "")[:80], "workspace": c.get("workspace", {}).get("name")}

    # ------------------------------------------------------------ apps and windows
    OMARCHY_APPS = {
        "browser": (r"google-chrome|chromium|brave|firefox", ["omarchy-launch-browser"]),
        "chrome": (r"google-chrome|chromium", ["omarchy-launch-browser"]),
        "terminal": (None, ["xdg-terminal-exec"]),
        "files": (r"nautilus|org\.gnome\.Nautilus", ["omarchy-launch-files"]),
        "file manager": (r"nautilus|org\.gnome\.Nautilus", ["omarchy-launch-files"]),
        "editor": (None, ["omarchy-launch-editor"]),
        "calculator": ("omacalc", ["omacalc"]),
        "spotify": ("spotify", ["omarchy-launch-spotify"]),
        "signal": ("signal", ["omarchy-launch-signal"]),
        "1password": ("1password", ["omarchy-launch-1password"]),
        "passwords": ("1password", ["omarchy-launch-1password"]),
        "docker": (None, ["omarchy-launch-docker-tui"]),
    }

    def open_app(self, name: str):
        key = name.lower().strip()
        if self.omarchy and key in self.OMARCHY_APPS and which(self.OMARCHY_APPS[key][1][0]):
            pattern, cmd = self.OMARCHY_APPS[key]
            self._bg(["omarchy-launch-or-focus", pattern, "--", *cmd] if pattern else cmd)
            return {"result": f"{name} ochildi"}
        existing = self._match(key)
        if existing:
            self._focus(existing[0]["address"])
            return {"result": f"{existing[0].get('class')} allaqachon ochiq edi, unga o'tildi"}
        if key in ("browser", "web browser"):
            self._browser("https://www.google.com")
            return {"result": "brauzer ochildi"}
        for exe in self.ALIASES.get(key, []):
            if which(exe):
                self._bg([exe])
                return {"result": f"{name} ochildi"}
        e = find_entry(key)
        if not e:
            return {"error": f"'{name}' nomli dastur topilmadi"}
        if which("uwsm"):
            self._bg([e["id"]])
        else:
            launch_entry(e)
        return {"result": f"{e['name']} ochildi"}

    def close_app(self, name: str = "active", all_windows: bool = False):
        if name in ("", "active", "this", "current"):
            addr = self._j("activewindow").get("address", "")
            if not addr:
                return {"error": "faol oyna yo'q"}
            self._d(f'hl.dsp.window.close({{ window = "address:{addr}" }})', f"closewindow address:{addr}")
            return {"result": "faol oyna yopildi"}
        wins = self._match(name)
        if not wins:
            return {"error": f"'{name}' oynasi topilmadi"}
        targets = wins if all_windows else wins[:1]
        for c in targets:
            a = c["address"]
            self._d(f'hl.dsp.window.close({{ window = "address:{a}" }})', f"closewindow address:{a}")
        return {"result": f"{len(targets)} ta oyna yopildi", "closed": [self._describe(c) for c in targets]}

    def close_all_windows(self):
        if which("omarchy-hyprland-window-close-all"):
            run(["omarchy-hyprland-window-close-all"])
        else:
            for c in self._j("clients"):
                if c.get("workspace", {}).get("id", 0) > 0:
                    a = c["address"]
                    self._d(f'hl.dsp.window.close({{ window = "address:{a}" }})', f"closewindow address:{a}")
        return {"result": "barcha oynalar yopildi"}

    def list_windows(self):
        active = self._j("activewindow").get("address", "")
        wins = [dict(self._describe(c), focused=c.get("address") == active) for c in self._j("clients")
                if c.get("workspace", {}).get("id", 0) > 0 or "minimized" in str(c.get("workspace", {}).get("name"))]
        return {"windows": wins, "count": len(wins)}

    def focus_window(self, query: str):
        wins = self._match(query)
        if not wins:
            return {"error": f"'{query}' oynasi topilmadi",
                    "open_windows": [self._describe(c) for c in self._j("clients")][:15]}
        c = wins[0]
        a = c["address"]
        if "minimized" in str(c.get("workspace", {}).get("name")):
            ws = self._j("activeworkspace").get("id", 1)
            self._d(f'hl.dsp.window.move({{ workspace = "{ws}", follow = false, window = "address:{a}" }})',
                    f"movetoworkspacesilent {ws},address:{a}")
        self._focus(a)
        return {"result": "o'tildi", "window": self._describe(c)}

    ACTIONS = {  # action: (lua, legacy)
        "fullscreen": ('hl.dsp.window.fullscreen({ mode = "fullscreen" })', "fullscreen 0"),
        "maximize": ('hl.dsp.window.fullscreen({ mode = "maximized" })', "fullscreen 1"),
        "float": ('hl.dsp.window.float({ action = "toggle" })', "togglefloating"),
        "center": ("hl.dsp.window.center()", "centerwindow"),
        "split": ('hl.dsp.layout("togglesplit")', "layoutmsg togglesplit"),
        "group": ("hl.dsp.group.toggle()", "togglegroup"),
        "next": ("hl.dsp.window.cycle_next()", "cyclenext"),
        "previous": ("hl.dsp.window.cycle_next({ next = false })", "cyclenext prev"),
        **{f"focus_{n}": (f'hl.dsp.focus({{ direction = "{d}" }})', f"movefocus {d}")
           for n, d in (("left", "l"), ("right", "r"), ("up", "u"), ("down", "d"))},
        **{f"move_{n}": (f'hl.dsp.window.swap({{ direction = "{d}" }})', f"swapwindow {d}")
           for n, d in (("left", "l"), ("right", "r"), ("up", "u"), ("down", "d"))},
        "wider": ("hl.dsp.window.resize({ x = 300, y = 0, relative = true })", "resizeactive 300 0"),
        "narrower": ("hl.dsp.window.resize({ x = -300, y = 0, relative = true })", "resizeactive -300 0"),
    }
    window_actions = [*ACTIONS, "smaller", "bigger", "tile", "minimize", "pop", "close"]

    def window(self, action: str, app: str = ""):
        if app:
            r = self.focus_window(app)
            if "error" in r:
                return r
        if action in ("smaller", "bigger"):
            win = self._j("activewindow")
            mon = next((m for m in self._j("monitors") if m.get("focused")), None)
            if not win or not mon:
                return {"error": "faol oyna yo'q"}
            mw, mh = mon["width"] / mon["scale"], mon["height"] / mon["scale"]
            if not win.get("floating"):
                self._d('hl.dsp.window.float({ action = "on" })', "setfloating")
                w, h = (mw * 0.6, mh * 0.6) if action == "smaller" else (mw * 0.85, mh * 0.85)
            else:
                f = 0.8 if action == "smaller" else 1.25
                w, h = min(mw * 0.95, win["size"][0] * f), min(mh * 0.95, win["size"][1] * f)
            self._d(f"hl.dsp.window.resize({{ x = {int(w)}, y = {int(h)} }})", f"resizeactive exact {int(w)} {int(h)}")
            self._d("hl.dsp.window.center()", "centerwindow")
            return {"result": "oyna o'lchami o'zgardi (tile qilib asl holiga qaytariladi)"}
        if action == "tile":
            self._d('hl.dsp.window.float({ action = "off" })', "settiled")
            return {"result": "oyna joyiga qaytdi"}
        if action == "minimize":
            if not which("omarchy-hyprland-window-minimize"):
                self._d('hl.dsp.window.move({ workspace = "special:minimized", follow = false })',
                        "movetoworkspacesilent special:minimized")
            else:
                run(["omarchy-hyprland-window-minimize"])
        elif action == "pop":
            if not which("omarchy-hyprland-window-pop"):
                return {"error": "pop faqat Omarchy'da"}
            run(["omarchy-hyprland-window-pop"])
        elif action == "close":
            return self.close_app("active")
        elif action in self.ACTIONS:
            out = self._d(*self.ACTIONS[action])
            if out and out != "ok":
                return {"error": out}
        else:
            return {"error": f"noma'lum amal: {action}"}
        return {"result": "bajarildi"}

    def workspace(self, action: str = "go", number: int = 0):
        n = int(number or 0)
        if action == "go" and n:
            self._d(f'hl.dsp.focus({{ workspace = "{n}" }})', f"workspace {n}")
        elif action == "move_window" and n:
            self._d(f'hl.dsp.window.move({{ workspace = "{n}" }})', f"movetoworkspace {n}")
        elif action == "next":
            self._d('hl.dsp.focus({ workspace = "r+1" })', "workspace r+1")
        elif action == "previous":
            self._d('hl.dsp.focus({ workspace = "r-1" })', "workspace r-1")
        elif action == "back":
            self._d('hl.dsp.focus({ workspace = "previous_per_monitor" })', "workspace previous")
        elif action == "scratchpad":
            self._d('hl.dsp.workspace.toggle_special("scratchpad")', "togglespecialworkspace scratchpad")
        else:
            return {"error": "raqam kerak"}
        ws = self._j("activeworkspace")
        return {"result": f"{ws.get('id')}-ish stoli", "windows": ws.get("windows")} if ws else {"result": "bajarildi"}

    # ------------------------------------------------------------ media, sound, light (Omarchy scripts show the OSD)
    def media(self, action: str):
        if which("playerctl") and not self.omarchy:
            return super().media(action)
        fn = {"play_pause": "playPause", "play": "play", "pause": "pause", "next": "next",
              "previous": "previous", "status": "status"}.get(action)
        if not fn:
            return {"error": "noma'lum amal"}
        out = run(["omarchy-shell", "media", fn])
        try:
            return {"result": json.loads(out)} if fn == "status" else {"result": out or "bajarildi"}
        except json.JSONDecodeError:
            return {"result": out}

    def volume(self, action: str, percent: int = 10):
        if not which("omarchy-audio-output-volume"):
            return super().volume(action, percent)
        p = abs(int(percent))
        if action == "set":
            m = re.search(r"([\d.]+)", run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]))
            cur = round(float(m.group(1)) * 100) if m else 0
            delta = max(0, min(100, p)) - cur
            if delta:
                run(["omarchy-audio-output-volume", f"{'+' if delta > 0 else '-'}{abs(delta)}"])
        elif action in ("up", "down"):
            run(["omarchy-audio-output-volume", f"{'+' if action == 'up' else '-'}{p}"])
        elif action == "mute_toggle":
            run(["omarchy-audio-output-volume", "mute-toggle"])
        elif action == "switch_output":
            run(["omarchy-audio-output-switch"])
        elif action == "mic_mute_toggle":
            run(["omarchy-audio-input-mute"])
        else:
            return {"error": "noma'lum amal"}
        return {"result": run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])}

    def brightness(self, action: str, percent: int = 10):
        if not which("omarchy-brightness-display"):
            return super().brightness(action, percent)
        p = max(1, min(100, int(percent)))
        arg = {"set": f"{p}%", "up": f"+{p}%", "down": f"{p}%-"}.get(action)
        if not arg:
            return {"error": "noma'lum amal"}
        run(["omarchy-brightness-display", arg])
        return {"result": "bajarildi"}

    # ------------------------------------------------------------ Omarchy only
    TOGGLES = {
        "nightlight": ["omarchy-toggle-nightlight"],
        "do_not_disturb": ["omarchy-toggle-notification-silencing"],
        "stay_awake": ["omarchy-toggle-idle"],
        "bar": ["omarchy-toggle-bar"],
        "animations": ["omarchy-toggle-animations"],
        "touchpad": ["omarchy-device-touchpad"],
        "bluetooth": ["omarchy-bluetooth-power", "toggle"],
    }

    def toggle(self, feature: str):
        cmd = self.TOGGLES.get(feature)
        if not cmd:
            return {"error": f"mavjud: {', '.join(self.TOGGLES)}"}
        return {"result": run(cmd)[-200:] or "o'zgartirildi"}

    def theme(self, action: str, name: str = ""):
        if action == "list":
            return {"themes": run(["omarchy-theme-list"]).splitlines(), "current": run(["omarchy-theme-current"])}
        if action == "current":
            return {"current": run(["omarchy-theme-current"])}
        if action == "next_background":
            self._bg(["omarchy-theme-bg-next"])
            return {"result": "fon rasmi almashtirildi"}
        if action == "set" and name:
            themes = run(["omarchy-theme-list"]).splitlines()
            pick = next((t for t in themes if norm(t) == norm(name)), None) or \
                next((t for t in themes if norm(name) in norm(t)), None)
            if not pick:
                return {"error": "bunday mavzu yo'q", "themes": themes}
            self._bg(["omarchy-theme-set", pick])
            return {"result": f"{pick} mavzusi qo'yildi"}
        return {"error": "noma'lum amal"}

    def power_profile(self, profile: str):
        return {"result": run(["omarchy-powerprofiles-set", "autodetect", profile]) or f"{profile} rejimi"}

    def screen_record(self, action: str = "start"):
        if action == "stop":
            self._bg(["omarchy-capture-screenrecording", "--stop-recording"])
            return {"result": "yozish to'xtatildi"}
        self._bg(["omarchy-capture-screenrecording", "--fullscreen", "--with-desktop-audio"])
        return {"result": "ekran yozilmoqda"}

    def open_menu(self, route: str = ""):
        run(["omarchy-menu", "summon", *([route] if route else [])])
        return {"result": "menyu ochildi"}

    def reminder(self, minutes: int, text: str = ""):
        if not which("omarchy-reminder"):
            return super().reminder(minutes, text)
        run(["omarchy-reminder", str(int(minutes)), *([text] if text else [])])
        return {"result": f"{int(minutes)} daqiqadan keyin eslatiladi"}

    def lock_screen(self):
        if which("omarchy-system-lock"):
            self._bg(["omarchy-system-lock"])
            return {"result": "ekran qulflandi"}
        return super().lock_screen()

    def screenshot(self, mode: str = "fullscreen"):
        if not which("omarchy-capture-screenshot"):
            return super().screenshot(mode)
        mode = mode if mode in ("fullscreen", "region", "windows") else "fullscreen"
        self._bg(["omarchy-capture-screenshot", mode, "save"])
        return {"result": "skrinshot olindi" if mode == "fullscreen" else "hududni tanlang"}

    # ------------------------------------------------------------ screen and mouse
    def capture_screen(self):
        import subprocess
        mon = next((m for m in self._j("monitors") if m.get("focused")), None) or self._j("monitors")[0]
        w, h = round(mon["width"] / mon["scale"]), round(mon["height"] / mon["scale"])
        jpg = subprocess.run(["grim", "-s", "1", "-o", mon["name"], "-t", "jpeg", "-q", "75", "-"],
                             capture_output=True, timeout=10).stdout
        self._last_shot = {"x": mon["x"], "y": mon["y"], "w": w, "h": h}
        return jpg, (w, h)

    def layout_box(self, fallback=None):
        xs, ys, xe, ye = [], [], [], []
        for m in self._j("monitors"):
            w, h = m["width"] / m["scale"], m["height"] / m["scale"]
            if m.get("transform", 0) % 2:
                w, h = h, w
            xs.append(m["x"]); ys.append(m["y"]); xe.append(m["x"] + w); ye.append(m["y"] + h)
        return (min(xs), min(ys), max(xe), max(ye)) if xs else super().layout_box(fallback)
