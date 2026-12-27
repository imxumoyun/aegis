"""The user's own Gemini API key (Google AI Studio): get it, check it, save it.

The key lives only in the env file (mode 600 on Linux). It is never logged, printed, or put on a command line;
the status file the bar reads holds just its last four characters.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import urllib.error
import urllib.request
import webbrowser

from .paths import ENV_FILE, IS_LINUX, IS_WINDOWS, KEY_STATUS_FILE, ensure_dirs, read_env, set_env_value

KEY_PAGE = "https://aistudio.google.com/apikey"
KEY_RE = re.compile(r"^[A-Za-z0-9._\-]{20,200}$")


def prefer_ipv4():
    """Some networks reach Google over IPv6 very slowly (seconds per connect); use IPv4 whenever there is one."""
    if os.environ.get("JARVIS_PREFER_IPV4", "1") != "1" or getattr(socket, "_jarvis_v4", False):
        return
    gai = socket.getaddrinfo

    def v4_first(host, *a, **k):
        res = gai(host, *a, **k)
        return [r for r in res if r[0] == socket.AF_INET] or res

    socket.getaddrinfo = v4_first
    socket._jarvis_v4 = True


def current_key() -> str:
    return os.environ.get("GEMINI_API_KEY") or read_env().get("GEMINI_API_KEY", "") or os.environ.get("GOOGLE_API_KEY", "")


def clean(key: str) -> str:
    key = (key or "").strip().strip("'\"")
    if key.startswith("GEMINI_API_KEY="):
        key = key.split("=", 1)[1].strip()
    return key


def check(key: str) -> str:
    """ok | invalid | quota | network. A model list call: it does not spend any quota."""
    prefer_ipv4()
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
                                 headers={"x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return "ok" if r.status == 200 else "invalid"
    except urllib.error.HTTPError as e:
        return "quota" if e.code == 429 else "invalid"
    except Exception:
        return "network"


def write_status(status: str, key: str = ""):
    ensure_dirs()
    tmp = KEY_STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"status": status, "hint": ("…" + key[-4:]) if key else ""}))
    os.replace(tmp, KEY_STATUS_FILE)


def save(key: str):
    set_env_value("GEMINI_API_KEY", key)
    os.environ["GEMINI_API_KEY"] = key


def accept(key: str):
    """Check and save a key. Returns (ok, status, message in Uzbek)."""
    key = clean(key)
    if not KEY_RE.match(key):
        return False, "invalid", "Bu kalitga o'xshamaydi. AI Studio'da kalitni nusxalab (Copy), qayta qo'ying."
    status = check(key)
    if status == "invalid":
        write_status("invalid", key)
        return False, status, "Google bu kalitni qabul qilmadi. Saqlanmadi."
    save(key)
    write_status(status, key)
    return True, status, {"ok": "Kalit ishlayapti va saqlandi.",
                          "quota": "Kalit saqlandi, lekin uning bugungi limiti tugagan.",
                          "network": "Kalit saqlandi; internet yo'qligi uchun tekshirilmadi."}[status]


def open_key_page():
    if IS_LINUX and shutil.which("omarchy-launch-browser"):
        subprocess.Popen(["omarchy-launch-browser", KEY_PAGE], start_new_session=True)
    else:
        webbrowser.open(KEY_PAGE)


def read_clipboard() -> str:
    cmds = []
    if IS_LINUX:
        if os.environ.get("WAYLAND_DISPLAY"):
            cmds.append(["wl-paste", "--no-newline"])
        cmds += [["xclip", "-selection", "clipboard", "-o"], ["xsel", "-b", "-o"]]
    elif IS_WINDOWS:
        cmds.append(["powershell", "-NoProfile", "-Command", "Get-Clipboard"])
    else:
        cmds.append(["pbpaste"])
    for c in cmds:
        if shutil.which(c[0]):
            try:
                out = subprocess.run(c, capture_output=True, text=True, timeout=5,
                                     creationflags=0x08000000 if IS_WINDOWS else 0).stdout
                if out.strip():
                    return out.strip()
            except Exception:
                pass
    try:
        import tkinter
        r = tkinter.Tk()
        r.withdraw()
        out = r.clipboard_get()
        r.destroy()
        return out
    except Exception:
        return ""


def clear_clipboard():
    try:
        if IS_LINUX and os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
            subprocess.run(["wl-copy", "--clear"], capture_output=True, timeout=5)
        elif IS_WINDOWS:
            subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $null"],
                           capture_output=True, timeout=10, creationflags=0x08000000)
    except Exception:
        pass


# ---------------------------------------------------------------- asking for a key
def ask_gui() -> bool | None:
    """A small window: open the key page, paste, save. True = saved, False = closed, None = no GUI here."""
    try:
        import threading
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
    except Exception:
        return None
    root.title("Jarvis — Google API kaliti")
    root.resizable(False, False)
    saved = {"ok": False}
    frm = ttk.Frame(root, padding=18)
    frm.grid()
    ttk.Label(frm, text="Jarvis Google Gemini orqali gaplashadi. Buning uchun o'zingizning bepul kalitingiz kerak.",
              wraplength=420).grid(column=0, row=0, columnspan=2, sticky="w")
    ttk.Label(frm, text="1. Pastdagi tugmani bosing, Google hisobingiz bilan kiring va \"Create API key\" ni bosing.\n"
                        "2. Kalitni nusxalang (Copy) va shu yerga qo'ying.",
              wraplength=420, justify="left").grid(column=0, row=1, columnspan=2, sticky="w", pady=(8, 8))
    ttk.Button(frm, text="Kalit olish sahifasini ochish", command=open_key_page).grid(column=0, row=2, columnspan=2,
                                                                                       sticky="we")
    var = tk.StringVar()
    ent = ttk.Entry(frm, textvariable=var, show="•", width=48)
    ent.grid(column=0, row=3, sticky="we", pady=(12, 0))
    ttk.Button(frm, text="Joylash", command=lambda: var.set(clean(read_clipboard()))).grid(column=1, row=3,
                                                                                           padx=(6, 0), pady=(12, 0))
    msg = ttk.Label(frm, text="", wraplength=420)
    msg.grid(column=0, row=4, columnspan=2, sticky="w", pady=(8, 0))
    btn = ttk.Button(frm, text="Saqlash")
    btn.grid(column=0, row=5, columnspan=2, sticky="we", pady=(8, 0))

    def done(ok, text):
        msg.config(text=text)
        btn.state(["!disabled"])
        if ok:
            saved["ok"] = True
            clear_clipboard()
            root.after(1200, root.destroy)

    def on_save(*_):
        btn.state(["disabled"])
        msg.config(text="Tekshirilmoqda…")
        key = var.get()
        threading.Thread(target=lambda: (lambda r: root.after(0, done, r[0], r[2]))(accept(key)), daemon=True).start()

    btn.config(command=on_save)
    ent.bind("<Return>", on_save)
    ent.focus_set()
    root.attributes("-topmost", True)
    root.after(500, lambda: root.attributes("-topmost", False))
    root.mainloop()
    return saved["ok"]


def ask_terminal() -> bool:
    import getpass  # reads from /dev/tty on Linux, so it works under `curl ... | sh` too
    print("\nJarvis Google Gemini orqali gaplashadi: o'zingizning bepul API kalitingiz kerak.")
    print(f"1) Shu sahifani oching va \"Create API key\" ni bosing: {KEY_PAGE}")
    print("2) Kalitni nusxalab shu yerga qo'ying (yozganingiz ko'rinmaydi) va Enter bosing.\n")
    try:
        open_key_page()
    except Exception:
        pass
    for _ in range(3):
        try:
            key = getpass.getpass("Kalit: ")
        except (EOFError, KeyboardInterrupt):
            return False
        ok, _, text = accept(key)
        print(text)
        if ok:
            return True
    return False


def ask(prefer_gui=True) -> bool:
    if prefer_gui and (IS_WINDOWS or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        r = ask_gui()
        if r is not None:
            return r
    return ask_terminal()


def env_file_hint():
    return str(ENV_FILE)
