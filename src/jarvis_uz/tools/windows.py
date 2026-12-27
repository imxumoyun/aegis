"""Windows 10 and 11: apps from the Start menu, windows through the Win32 API (ctypes), keyboard and mouse
through pynput, sound and media through the media keys, commands in PowerShell."""
import ctypes
import json
import os
import platform
import subprocess
import time
import webbrowser

from .base import NO_WINDOW, Desktop, norm, run, score_name, which

if hasattr(ctypes, "windll"):  # keeps the module importable (and testable) on other systems
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

VK = {"mute": 0xAD, "vol_down": 0xAE, "vol_up": 0xAF, "next": 0xB0, "previous": 0xB1, "play_pause": 0xB3,
      "alt": 0x12, "f11": 0x7A}


def dpi_aware():
    """Screenshots and the mouse in real pixels, the same on scaled (125 %, 150 %) screens."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def tap(vk, times=1):
    for _ in range(times):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP
        time.sleep(0.01)


class WindowsDesktop(Desktop):
    name = "windows"
    shell_name = "PowerShell"
    window_actions = ["minimize", "maximize", "restore", "fullscreen", "close"]

    def __init__(self):
        dpi_aware()
        self.os_desc = f"Windows {platform.release()}"
        self.missing = set()
        self._apps, self._apps_t = [], 0.0

    def prompt_hints(self):
        return (f"- Bu kompyuter: {self.os_desc}. run_command PowerShell'da bajariladi.\n"
                "- Ovoz balandligini aniq bilib bo'lmaydi: volume taxminiy ishlaydi.")

    # ------------------------------------------------------------ apps
    def _start_apps(self):
        """Everything in the Start menu, classic and Store apps (Get-StartApps), cached for five minutes."""
        if time.monotonic() - self._apps_t > 300 or not self._apps:
            out = run(["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"], timeout=20)
            try:
                apps = json.loads(out)
                self._apps = [apps] if isinstance(apps, dict) else apps
                self._apps_t = time.monotonic()
            except Exception:
                self._apps = []
        return self._apps

    ALIASES = {"calculator": "calc", "notepad": "notepad", "files": "explorer", "file manager": "explorer",
               "explorer": "explorer", "task manager": "taskmgr", "paint": "mspaint", "settings": "ms-settings:",
               "control panel": "control", "terminal": "wt" if which("wt") else "powershell", "cmd": "cmd",
               "powershell": "powershell"}

    def open_app(self, name: str):
        key = name.lower().strip()
        r = self.focus_window(key)
        if "error" not in r:
            return {"result": f"{r['window']['app']} allaqachon ochiq edi, unga o'tildi"}
        if key in ("browser", "web browser", "internet"):
            webbrowser.open("https://www.google.com")
            return {"result": "brauzer ochildi"}
        best = None
        q = norm(key)
        for a in self._start_apps():
            s = score_name(q, a.get("Name", ""))
            if s and (best is None or s > best[0]):
                best = (s, a)
        if best and (best[0] >= 2 or key not in self.ALIASES):
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{best[1]['AppID']}"], creationflags=NO_WINDOW)
            return {"result": f"{best[1]['Name']} ochildi"}
        if key in self.ALIASES:
            os.startfile(self.ALIASES[key])
            return {"result": f"{name} ochildi"}
        return {"error": f"'{name}' nomli dastur topilmadi"}

    # ------------------------------------------------------------ windows
    def _windows(self):
        import psutil
        out = []

        def cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER: dialogs and popups
                return True
            if user32.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
                return True
            cloaked = ctypes.c_int(0)
            dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))  # DWMWA_CLOAKED
            if cloaked.value:
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if not n:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == "Program Manager":
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                exe = psutil.Process(pid.value).name().removesuffix(".exe")
            except Exception:
                exe = ""
            out.append({"hwnd": hwnd, "app": exe, "title": buf.value})
            return True

        user32.EnumWindows(EnumWindowsProc(cb), 0)
        return out

    BROWSERS = ("chrome", "msedge", "firefox", "brave", "opera", "vivaldi")

    def _match(self, query):
        q = norm(query)
        wins = self._windows()
        if q in ("browser", "web browser"):
            return [w for w in wins if w["app"].lower() in self.BROWSERS]
        alias = {"files": "explorer", "file manager": "explorer", "calculator": "calculator",
                 "terminal": "windowsterminal"}.get(q)
        scored = []
        for w in wins:
            s = score_name(alias or q, w["app"]) * 2 or (1 if q and q in norm(w["title"]) else 0)
            if s:
                scored.append((s, w))
        return [w for _, w in sorted(scored, key=lambda x: -x[0])]

    def list_windows(self):
        fg = user32.GetForegroundWindow()
        wins = [{"app": w["app"], "title": w["title"][:80], "focused": w["hwnd"] == fg} for w in self._windows()]
        return {"windows": wins, "count": len(wins)}

    def _focus(self, hwnd):
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.keybd_event(VK["alt"], 0, 0, 0)  # Windows only lets a program take focus right after a key press
        user32.SetForegroundWindow(hwnd)
        user32.keybd_event(VK["alt"], 0, 2, 0)

    def focus_window(self, query: str):
        wins = self._match(query)
        if not wins:
            return {"error": f"'{query}' oynasi topilmadi"}
        self._focus(wins[0]["hwnd"])
        return {"result": "o'tildi", "window": {"app": wins[0]["app"], "title": wins[0]["title"][:80]}}

    def close_app(self, name: str = "active", all_windows: bool = False):
        if name in ("", "active", "this", "current"):
            user32.PostMessageW(user32.GetForegroundWindow(), 0x0010, 0, 0)  # WM_CLOSE
            return {"result": "faol oyna yopildi"}
        wins = self._match(name)
        if not wins:
            return {"error": f"'{name}' oynasi topilmadi"}
        targets = wins if all_windows else wins[:1]
        for w in targets:
            user32.PostMessageW(w["hwnd"], 0x0010, 0, 0)
        return {"result": f"{len(targets)} ta oyna yopildi"}

    def window(self, action: str, app: str = ""):
        if app:
            r = self.focus_window(app)
            if "error" in r:
                return r
            time.sleep(0.2)
        hwnd = user32.GetForegroundWindow()
        if action == "close":
            return self.close_app("active")
        if action == "fullscreen":
            tap(VK["f11"])
        elif action in ("minimize", "maximize", "restore"):
            user32.ShowWindow(hwnd, {"minimize": 6, "maximize": 3, "restore": 9}[action])
        else:
            return {"error": f"noma'lum amal: {action}"}
        return {"result": "bajarildi"}

    # ------------------------------------------------------------ media, sound, light, lock
    def media(self, action: str):
        if action == "status":
            return {"error": "Windows'da hozir nima o'ynayotganini bilib bo'lmaydi"}
        if action in ("play", "pause"):
            action = "play_pause"
        if action not in VK:
            return {"error": "noma'lum amal"}
        tap(VK[action])
        return {"result": "bajarildi"}

    def volume(self, action: str, percent: int = 10):
        steps = max(1, round(abs(int(percent)) / 2))  # one volume key press is 2 %
        if action == "set":
            tap(VK["vol_down"], 50)
            tap(VK["vol_up"], round(max(0, min(100, abs(int(percent)))) / 2))
        elif action == "up":
            tap(VK["vol_up"], steps)
        elif action == "down":
            tap(VK["vol_down"], steps)
        elif action == "mute_toggle":
            tap(VK["mute"])
        else:
            return {"error": "bu amal Windows'da yo'q"}
        return {"result": "bajarildi"}

    def brightness(self, action: str, percent: int = 10):
        p = max(1, min(100, int(percent)))
        get = "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness"
        try:
            cur = int(run(["powershell", "-NoProfile", "-Command", get]).split()[0])
        except Exception:
            return {"error": "bu ekranning yorug'ligini boshqarib bo'lmaydi (tashqi monitor)"}
        new = p if action == "set" else max(0, min(100, cur + (p if action == "up" else -p)))
        run(["powershell", "-NoProfile", "-Command",
             f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods)"
             f" | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1;Brightness={new}}}"])
        return {"result": f"yorug'lik {new}%"}

    def lock_screen(self):
        user32.LockWorkStation()
        return {"result": "ekran qulflandi"}

    # ------------------------------------------------------------ keyboard and mouse (pynput)
    def click(self, x: float, y: float, button: str = "left", double: bool = False):
        from pynput.mouse import Button, Controller
        m = Controller()
        m.position = tuple(int(v) for v in self._to_screen(x, y))
        time.sleep(0.05)
        m.click(getattr(Button, button if button in ("left", "right", "middle") else "left"), 2 if double else 1)
        return {"result": "bosildi"}

    def scroll(self, direction: str = "down", amount: int = 5, x: float = 500, y: float = 500):
        from pynput.mouse import Controller
        m = Controller()
        m.position = tuple(int(v) for v in self._to_screen(x, y))
        m.scroll(0, abs(int(amount)) * (1 if direction == "up" else -1))
        return {"result": "aylantirildi"}

    def press_keys(self, keys: str):
        from pynput.keyboard import Controller, Key
        kb = Controller()
        names = {"return": Key.enter, "enter": Key.enter, "escape": Key.esc, "esc": Key.esc, "tab": Key.tab,
                 "space": Key.space, "backspace": Key.backspace, "delete": Key.delete, "up": Key.up, "down": Key.down,
                 "left": Key.left, "right": Key.right, "home": Key.home, "end": Key.end, "prior": Key.page_up,
                 "pageup": Key.page_up, "next": Key.page_down, "pagedown": Key.page_down}
        mods = {"ctrl": Key.ctrl, "control": Key.ctrl, "shift": Key.shift, "alt": Key.alt, "altgr": Key.alt_gr,
                "win": Key.cmd, "super": Key.cmd, "windows": Key.cmd, "meta": Key.cmd, "cmd": Key.cmd, "logo": Key.cmd}
        for combo in keys.split():
            parts = [p for p in combo.split("+") if p]
            if not parts:
                continue
            held = [mods[p.lower()] for p in parts[:-1] if p.lower() in mods]
            k = parts[-1]
            kl = k.lower()
            if kl in names:
                key = names[kl]
            elif len(kl) > 1 and kl[0] == "f" and kl[1:].isdigit():
                key = getattr(Key, kl)
            elif len(k) == 1:
                key = kl
            else:
                return {"error": f"noma'lum tugma: {k}"}
            for m in held:
                kb.press(m)
            kb.press(key)
            kb.release(key)
            for m in reversed(held):
                kb.release(m)
            time.sleep(0.15)
        return {"result": "bosildi"}

    def type_text(self, text: str):
        from pynput.keyboard import Controller
        Controller().type(text)
        return {"result": "yozildi"}
