"""Aegis' Linux desktop against a real (headless) GNOME Shell with the Aegis extension. Run by run.sh."""
import time

from aegis.tools import gnome
from aegis.tools.linux import LinuxDesktop


def wait_for(cond, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        v = cond()
        if v:
            return v
        time.sleep(0.3)
    raise AssertionError("timed out")


def wins(d):
    return d.list_windows()["windows"]


wait_for(lambda: gnome.GnomeShell().available(), 30)  # the shell enables extensions a moment after it starts
d = LinuxDesktop()
print("desktop:", d.os_desc, "| missing:", sorted(d.missing))
for t in ("list_windows", "focus_window", "close_app", "window", "press_keys", "type_text", "click", "scroll",
          "screenshot"):
    assert d.supports(t), t

r = d.open_app("text editor")
print("open_app:", r)
assert "error" not in r
wait_for(lambda: any(w["app"] == "Text Editor" and w["focused"] for w in wins(d)))

d.type_text("Salom Aegis! Oʻzbekcha.")
d.press_keys("Return")
d.type_text("ikkinchi qator")
try:
    wait_for(lambda: any("Salom Aegis Oʻzbekcha" in w["title"] for w in wins(d)))  # ʻ is pasted, the rest typed
except AssertionError:
    print("titles:", [w["title"] for w in wins(d)])
    import os
    if os.path.isdir("/out"):
        open("/out/fail.jpg", "wb").write(d.capture_screen()[0])
    raise
print("typed:", [w["title"] for w in wins(d)])

assert "error" not in d.open_app("calculator")
wait_for(lambda: len(wins(d)) == 2)
assert "error" not in d.focus_window("text editor")
wait_for(lambda: any(w["app"] == "Text Editor" and w["focused"] for w in wins(d)))
assert d.window("maximize") == {"result": "bajarildi"}

jpg, size = d.capture_screen()
print("screenshot:", size, len(jpg), "bytes")
assert size[0] > 100 and jpg[:2] == b"\xff\xd8"
assert d.click(500, 500) == {"result": "bosildi"}
assert d.scroll("down", 2) == {"result": "aylantirildi"}

assert "error" not in d.close_app("calculator")
wait_for(lambda: [w["app"] for w in wins(d)] == ["Text Editor"])

real = gnome.TOKEN_FILE.read_text()
try:
    gnome.TOKEN_FILE.write_text("wrong")
    assert not gnome.GnomeShell().available(), "a wrong token must be refused"
finally:
    gnome.TOKEN_FILE.write_text(real)
print("all GNOME checks passed")
