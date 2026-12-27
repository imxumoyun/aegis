"""Where Jarvis keeps its files, and the env file with the key and settings.

Linux:   ~/.config/jarvis/env, ~/.local/state/jarvis/ (log, state.json for the Omarchy bar and overlay)
Windows: %APPDATA%\\jarvis\\env, %LOCALAPPDATA%\\jarvis\\
"""
import os
import re
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
HOME = Path.home()


def _xdg(var, default):
    v = os.environ.get(var)
    return Path(v) if v else HOME / default


if IS_WINDOWS:
    CONFIG_DIR = Path(os.environ.get("APPDATA", HOME / "AppData/Roaming")) / "jarvis"
    STATE_DIR = Path(os.environ.get("LOCALAPPDATA", HOME / "AppData/Local")) / "jarvis"
elif IS_MAC:
    CONFIG_DIR = STATE_DIR = HOME / "Library/Application Support/jarvis"
else:
    CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "jarvis"
    STATE_DIR = _xdg("XDG_STATE_HOME", ".local/state") / "jarvis"

ENV_FILE = CONFIG_DIR / "env"
UI_FILE = CONFIG_DIR / "ui.json"
LOG_FILE = STATE_DIR / "jarvis.log"
STATE_FILE = STATE_DIR / "state.json"
KEY_STATUS_FILE = STATE_DIR / "key-status.json"
CONTROL_FILE = STATE_DIR / "control.json"

ENV_TEMPLATE = """# Jarvis sozlamalari. Google AI Studio kaliti: https://aistudio.google.com/apikey
GEMINI_API_KEY=

# Ixtiyoriy (oldidagi # ni olib tashlang):
# JARVIS_LOCATION=Toshkent          # ob-havo kabi savollarda joy aytilmasa shu joy olinadi
# JARVIS_VOICE=Charon               # ovoz (Jarvisdan "ovozingni almashtir" deb so'rash ham mumkin)
# JARVIS_LANG=uz-UZ
# JARVIS_WAKE=1                     # 0 = "Hey Jarvis" o'chiq, faqat tugma/yorliq bilan gaplashish
# JARVIS_WAKE_THRESHOLD=0.6         # "Hey Jarvis" sezgirligi: kattaroq = o'zidan yonishi kamroq
# JARVIS_WAKE_FRAMES=2              # ketma-ket nechta bo'lakda eshitilishi kerak
# JARVIS_IDLE_SECONDS=25            # jim tursangiz necha soniyadan keyin suhbat yopiladi
# JARVIS_BARGE_IN=0                 # 1 = Jarvis gapirayotganda bo'lib qo'yish (quloqchin bilan)
# JARVIS_HOTKEY=<ctrl>+<alt>+j      # Windows: gaplashish tugmasi
"""


def ensure_dirs():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    STATE_DIR.mkdir(parents=True, exist_ok=True)


def read_env() -> dict:
    out = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.split(" #", 1)[0].strip().strip('"').strip("'")
                out[k.strip()] = v
    return out


def load_env():
    """Settings from the env file into os.environ (real environment variables win)."""
    for k, v in read_env().items():
        if v:
            os.environ.setdefault(k, v)


def set_env_value(key: str, value: str):
    """Write KEY=value into the env file, replacing an old (or commented-out) line."""
    ensure_dirs()
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else ENV_TEMPLATE.splitlines()
    live = re.compile(rf"^\s*{re.escape(key)}\s*=")
    commented = re.compile(rf"^\s*#\s*{re.escape(key)}\s*=")
    target = live if any(live.match(l) for l in lines) else commented
    out, done = [], False
    for line in lines:
        if target.match(line) and not done:
            out.append(f"{key}={value}")
            done = True
        elif live.match(line):
            continue  # a duplicate of the line just replaced
        else:
            out.append(line)
    if not done:
        out.append(f"{key}={value}")
    tmp = ENV_FILE.with_suffix(".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    if not IS_WINDOWS:
        tmp.chmod(0o600)
    os.replace(tmp, ENV_FILE)
