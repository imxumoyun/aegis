"""The `jarvis` command.

  jarvis setup            first setup: Google API key, wake word model, start at login, start now
  jarvis start | stop     turn on / off (both now and at login; off stays off)
  jarvis restart | status
  jarvis talk | end       start talking without "Hey Jarvis" / end the conversation
  jarvis toggle           talk, or end if already talking (for a keyboard shortcut)
  jarvis set-key          new key from the clipboard (--stdin: from standard input), checked, saved, restarted
  jarvis key-page         open the page where you get a key
  jarvis check-key        check the saved key
  jarvis config | log     open the settings file / follow the log
  jarvis doctor           what works on this computer
  jarvis uninstall        stop Jarvis and remove its autostart (settings stay)
  jarvis run              run in the foreground (what autostart runs)
"""
import os
import shutil
import subprocess
import sys
import time

from . import __version__, control, keys, service
from .paths import ENV_FILE, ENV_TEMPLATE, HOME, IS_LINUX, IS_WINDOWS, LOG_FILE, UI_FILE, ensure_dirs, load_env


def out(msg):
    if sys.stdout is not None:
        print(msg, flush=True)


def ensure_env():
    ensure_dirs()
    if not ENV_FILE.exists():
        ENV_FILE.write_text(ENV_TEMPLATE, encoding="utf-8")
        if not IS_WINDOWS:
            ENV_FILE.chmod(0o600)


def download_wake_model():
    from . import wakeword
    if not wakeword.models_present():
        out("\"Hey Jarvis\" modeli yuklanmoqda (bir marta, ~5 MB)…")
        wakeword.download()


def install_omarchy_plugins():
    """On Omarchy: the bar widget (on/off, talk, key) and the on-screen card."""
    if not shutil.which("omarchy"):
        return
    src = os.path.join(os.path.dirname(__file__), "integrations", "omarchy")
    dst = HOME / ".config/omarchy/plugins"
    added = []
    for name in sorted(os.listdir(src)):
        target = dst / name
        if not target.exists():
            shutil.copytree(os.path.join(src, name), target)
            added.append(name)
    for name in added:
        subprocess.run(["omarchy", "plugin", "enable", name], capture_output=True)
    if added:
        out("Omarchy paneliga Jarvis tugmasi qo'shildi.")


def cmd_setup(args):
    ensure_env()
    load_env()
    key_only = "--key-only" in args
    gui = "--no-gui" not in args
    if not key_only:
        download_wake_model()
    if key_only or not keys.current_key() or "--new-key" in args:
        if not keys.ask(prefer_gui=gui):
            out(f"Kalit saqlanmadi. Keyinroq: jarvis setup  (yoki {ENV_FILE} fayliga GEMINI_API_KEY=... yozing)")
            return 1
        if key_only:
            if service.is_running():
                service.restart()
            return 0
    else:
        k = keys.current_key()
        out(f"Google API kaliti bor (…{k[-4:]}). Yangisini qo'yish: jarvis set-key")
    if IS_LINUX:
        install_omarchy_plugins()
    if "--no-start" in args:
        return 0
    ok = service.start()
    out("\nJarvis ishga tushdi. \"Hey Jarvis\" deng." if ok else
        f"\nJarvis ishga tushmadi. Sababini ko'rish: jarvis log  ({LOG_FILE})")
    if IS_WINDOWS:
        out("Soat yonidagi mikrofon belgisi — Jarvis menyusi. Ctrl+Alt+J — gaplashish.")
    elif not shutil.which("omarchy"):
        out("Klaviatura yorlig'i qo'ying (Sozlamalar → Klaviatura → Maxsus yorliq):  jarvis toggle")
    return 0 if ok else 1


def cmd_set_key(args):
    ensure_env()
    from_clipboard = "--stdin" not in args
    raw = keys.read_clipboard() if from_clipboard else sys.stdin.readline()
    ok, status, msg = keys.accept(raw)
    from .notify import notify
    if not ok:
        if from_clipboard and not keys.KEY_RE.match(keys.clean(raw)):
            msg = "Avval AI Studio'da kalitni nusxalang (Copy), keyin qayta bosing."
        notify(msg, "Jarvis: kalit saqlanmadi")
        out(msg)
        return 1
    if from_clipboard:
        keys.clear_clipboard()  # don't leave the key in the clipboard
    if service.is_running() or service.autostart_enabled():
        service.restart()
    k = keys.current_key()
    notify(msg + (" Jarvis qayta ishga tushdi." if status == "ok" else ""), f"Jarvis: yangi kalit (…{k[-4:]})")
    out(msg)
    return 0


def cmd_check_key():
    load_env()
    k = keys.current_key()
    if not k:
        keys.write_status("missing")
        out("Kalit yo'q. jarvis setup")
        return 1
    status = keys.check(k)
    try:  # a model list can't see a spent quota: keep "quota" that Jarvis set until a session works again
        import json
        from .paths import KEY_STATUS_FILE
        if status == "ok" and json.loads(KEY_STATUS_FILE.read_text()).get("status") == "quota":
            status = "quota"
    except Exception:
        pass
    keys.write_status(status, k)
    out({"ok": "Kalit ishlayapti.", "quota": "Kalit limiti tugagan.", "invalid": "Kalit noto'g'ri.",
         "network": "Internet yo'q, tekshirib bo'lmadi."}[status] + f" (…{k[-4:]})")
    return 0 if status == "ok" else 1


def cmd_talk(what):
    r = control.send(what)
    if r is None and IS_LINUX and service.uses_systemd():
        sig = {"talk": "SIGUSR1", "end": "SIGUSR2"}.get(what)
        if sig and service.is_running():  # an older Jarvis that has no control socket yet
            subprocess.run(["systemctl", "--user", "kill", "-s", sig, service.UNIT_NAME])
            return 0
    if r is None:
        out("Jarvis o'chiq. Yoqish: jarvis start")
        return 1
    return 0


def cmd_overlay(args):
    mode = args[0] if args else "toggle"
    ensure_dirs()
    if mode == "toggle":
        mode = "show" if "false" in (UI_FILE.read_text() if UI_FILE.exists() else "") else "hide"
    UI_FILE.write_text('{"overlay":%s}\n' % ("true" if mode == "show" else "false"))
    return 0


def cmd_log():
    if not LOG_FILE.exists():
        out("Log hali yo'q.")
        return 1
    with open(LOG_FILE, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()[-40:]
        sys.stdout.write("".join(lines))
        try:
            while True:
                line = f.readline()
                if line:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                else:
                    time.sleep(0.5)
        except KeyboardInterrupt:
            return 0


def cmd_config():
    ensure_env()
    if IS_WINDOWS:
        os.startfile(str(ENV_FILE))
        return 0
    editor = os.environ.get("EDITOR")
    if editor and sys.stdin.isatty():
        return subprocess.call([editor, str(ENV_FILE)])
    return subprocess.call(["xdg-open", str(ENV_FILE)])


def cmd_doctor():
    load_env()
    import platform
    out(f"jarvis-uz {__version__}, Python {platform.python_version()}, {platform.platform()}")
    k = keys.current_key()
    out("Kalit: " + (f"bor (…{k[-4:]})" if k else "yo'q — jarvis setup"))
    try:
        import sounddevice as sd
        d = sd.query_devices(kind="input")
        out(f"Mikrofon: {d['name']}")
    except Exception as e:
        out(f"Mikrofon: topilmadi ({str(e)[:80]})")
    try:
        from . import wakeword
        if wakeword.models_present():
            wakeword.WakeWord(0.5).predict(__import__("numpy").zeros(wakeword.FRAME, dtype="int16"))
            out("\"Hey Jarvis\" sezgichi: ishlayapti")
        else:
            out("\"Hey Jarvis\" sezgichi: modeli yuklanmagan (jarvis setup)")
    except Exception as e:
        out(f"\"Hey Jarvis\" sezgichi: xato ({e})")
    from .tools import build
    d, tools = build()
    out(f"Tizim: {d.os_desc}")
    out(f"Ishlaydigan amallar ({len(tools)}): {', '.join(tools)}")
    if d.missing:
        out(f"Bu tizimda yo'q: {', '.join(sorted(d.missing))}")
    out(service.status_text())
    return 0


def cmd_uninstall():
    service.remove()
    out("Jarvis to'xtatildi va avtomatik ishga tushishi o'chirildi.")
    out("Dasturni o'chirish:  uv tool uninstall jarvis-uz")
    out(f"Sozlamalar (kalit) saqlanib qoldi: {ENV_FILE}")
    return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which has no "…" or "ʻ"
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = list(sys.argv[1:] if argv is None else argv)
    cmd = args.pop(0) if args else ("run" if sys.stdout is None else "help")
    if cmd == "run":
        from .app import main as run_main
        return run_main()
    if cmd == "setup":
        return cmd_setup(args)
    if cmd == "start":
        load_env()
        if not keys.current_key():
            return cmd_setup(args)
        ok = service.start()
        out("Jarvis yoqildi." if ok else "Jarvis ishga tushmadi: jarvis log")
        return 0 if ok else 1
    if cmd == "stop":
        service.stop()
        out("Jarvis o'chirildi (qayta yoqmaguningizcha o'zi yonmaydi).")
        return 0
    if cmd == "restart":
        return 0 if service.restart() else 1
    if cmd == "status":
        out(service.status_text())
        return 0
    if cmd in ("talk", "end", "toggle"):
        return cmd_talk(cmd)
    if cmd == "set-key":
        return cmd_set_key(args)
    if cmd == "check-key":
        return cmd_check_key()
    if cmd == "key-page":
        keys.open_key_page()
        return 0
    if cmd == "overlay":
        return cmd_overlay(args)
    if cmd == "log":
        return cmd_log()
    if cmd == "config":
        return cmd_config()
    if cmd == "doctor":
        return cmd_doctor()
    if cmd == "mark-off":
        from .app import mark_off
        mark_off()
        return 0
    if cmd == "uninstall":
        return cmd_uninstall()
    if cmd in ("version", "--version", "-V"):
        out(__version__)
        return 0
    out(__doc__)
    return 0 if cmd in ("help", "--help", "-h") else 2
