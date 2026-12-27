"""The tools Gemini may call, built for the system Jarvis runs on.

`build()` picks the platform class and returns (desktop, TOOLS) where TOOLS maps a tool name to
(function or None, description, parameters, required). None means app.py handles it itself
(look_at_screen, set_voice, end_conversation).
"""
import os

from ..paths import IS_WINDOWS

# Gemini's prebuilt voices (all speak Uzbek; the name only changes timbre and manner).
VOICES = {
    "Charon": "erkak, xotirjam, ma'lumot beruvchi (standart)", "Puck": "erkak, quvnoq",
    "Fenrir": "erkak, hayajonli", "Orus": "erkak, qat'iy", "Iapetus": "erkak, aniq",
    "Enceladus": "erkak, mayin nafasli", "Umbriel": "erkak, bosiq", "Algieba": "erkak, silliq",
    "Algenib": "erkak, xirildoq, qalin", "Rasalgethi": "erkak, ma'lumot beruvchi", "Alnilam": "erkak, qat'iy",
    "Schedar": "erkak, bir tekis", "Achird": "erkak, do'stona", "Zubenelgenubi": "erkak, erkin",
    "Sadachbia": "erkak, jonli", "Sadaltager": "erkak, bilimdon",
    "Zephyr": "ayol, yorqin", "Kore": "ayol, qat'iy", "Leda": "ayol, yosh", "Aoede": "ayol, yengil",
    "Callirrhoe": "ayol, bosiq", "Autonoe": "ayol, yorqin", "Despina": "ayol, silliq", "Erinome": "ayol, aniq",
    "Laomedeia": "ayol, quvnoq", "Achernar": "ayol, yumshoq", "Gacrux": "ayol, yetuk", "Pulcherrima": "ayol, dadil",
    "Vindemiatrix": "ayol, muloyim", "Sulafat": "ayol, iliq",
}

S, I, B, N = {"type": "STRING"}, {"type": "INTEGER"}, {"type": "BOOLEAN"}, {"type": "NUMBER"}


def enum(*v):
    return {"type": "STRING", "enum": list(v)}


def make_desktop():
    if IS_WINDOWS:
        from .windows import WindowsDesktop
        return WindowsDesktop()
    from .base import which
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and which("hyprctl"):
        from .hyprland import HyprlandDesktop
        return HyprlandDesktop()
    from .linux import LinuxDesktop
    return LinuxDesktop()


def build():
    d = make_desktop()
    wa = d.window_actions
    spec = {
        "open_app": ("Dasturni ochadi; agar allaqachon ochiq bo'lsa, uning oynasiga o'tadi. name inglizcha: browser, "
                     "terminal, files, editor, calculator, settings, spotify, telegram, word, excel va h.k.",
                     {"name": S}, ["name"]),
        "close_app": ("Oynani yopadi: name='active' faol oyna, yoki dastur nomi (masalan telegram). all_windows=true "
                      "o'sha dasturning hamma oynalarini yopadi.", {"name": S, "all_windows": B}, []),
        "close_all_windows": ("BARCHA ochiq oynalarni yopadi. Faqat foydalanuvchi aniq tasdiqlasa.", {}, []),
        "list_windows": ("Ochiq oynalar: dastur, sarlavha, qaysi biri faol.", {}, []),
        "focus_window": ("Ochiq oynaga o'tadi (dastur nomi yoki sarlavhadagi so'z bo'yicha).", {"query": S}, ["query"]),
        "window": ("Faol oynani (yoki app berilsa o'sha dastur oynasini) boshqaradi. minimize faqat 'yashir' deyilsa."
                   + (" smaller = kichraytirish (suzuvchi qilib markazga), bigger = kattalashtirish, tile = asl joyiga "
                      "qaytarish." if "smaller" in wa else ""),
                   {"action": enum(*wa), "app": S}, ["action"]),
        "workspace": ("Ish stollari: go (raqamga o'tish), move_window (faol oynani raqamli ish stoliga ko'chirish), "
                      "next, previous, back, scratchpad.",
                      {"action": enum("go", "move_window", "next", "previous", "back", "scratchpad"), "number": I},
                      ["action"]),
        "open_url": ("Saytni brauzerda ochadi (foydalanuvchi saytni ochishni so'raganda).", {"url": S}, ["url"]),
        "open_in_browser": ("Qidiruvni BRAUZERDA ochadi. FAQAT foydalanuvchi aniq 'brauzerda och/ko'rsat' desa. "
                            "Savollarga javob uchun ishlatma, google_search'dan foydalan.",
                            {"query": S, "site": enum("google", "youtube", "maps")}, ["query"]),
        "youtube_play": ("YouTube'da qidirib birinchi videoni darhol qo'yadi. music=true bo'lsa YouTube Music'da "
                         "ochadi. Qo'shiq/video qo'yish so'ralganda shu.", {"query": S, "music": B}, ["query"]),
        "media": ("Musiqa/video pleerni boshqaradi.",
                  {"action": enum("play_pause", "play", "pause", "next", "previous", "status")}, ["action"]),
        "volume": ("Ovoz: set (percent ga), up/down (percent qadar), mute_toggle, mic_mute_toggle"
                   + (", switch_output (karnay/quloqchin)." if d.name == "hyprland" else "."),
                   {"action": enum("set", "up", "down", "mute_toggle", "mic_mute_toggle",
                                   *(["switch_output"] if d.name == "hyprland" else [])), "percent": I}, ["action"]),
        "brightness": ("Ekran yorug'ligi.", {"action": enum("set", "up", "down"), "percent": I}, ["action"]),
        "toggle": ("Omarchy funksiyasini yoqib-o'chiradi: nightlight (tungi rejim), do_not_disturb, stay_awake "
                   "(uxlamaslik), bar (panel), animations, touchpad, bluetooth.",
                   {"feature": enum(*getattr(d, "TOGGLES", {}) or ["none"])}, ["feature"]),
        "theme": ("Omarchy mavzusi: list, current, set (name bilan), next_background (fon rasmini almashtirish).",
                  {"action": enum("list", "current", "set", "next_background"), "name": S}, ["action"]),
        "power_profile": ("Quvvat rejimi.", {"profile": enum("power-saver", "balanced", "performance")}, ["profile"]),
        "screenshot": ("Skrinshot olib saqlaydi" + (": fullscreen, region (hudud tanlash), windows (oyna tanlash)."
                                                    if d.name == "hyprland" else "."),
                       {"mode": enum("fullscreen", "region", "windows")} if d.name == "hyprland" else {}, []),
        "screen_record": ("Ekranni yozish: start yoki stop.", {"action": enum("start", "stop")}, ["action"]),
        "reminder": ("N daqiqadan keyin eslatma chiqaradi.", {"minutes": I, "text": S}, ["minutes"]),
        "lock_screen": ("Kompyuterni qulflaydi.", {}, []),
        "open_menu": ("Omarchy menyusini ochadi (route: system, appearance.theme va h.k., bo'sh = asosiy menyu).",
                      {"route": S}, []),
        "press_keys": ("Faol oynada tugma/yorliqlarni bosadi, bo'shliq bilan ajratib: 'Return', 'ctrl+t', "
                       "'ctrl+shift+n', 'Escape ctrl+f', 'alt+Left'.", {"keys": S}, ["keys"]),
        "type_text": ("Faol oynaga matnni klaviaturadan yozgandek kiritadi.", {"text": S}, ["text"]),
        "telegram_open_chat": ("Telegram'da chat/guruh/kanalni nomi bo'yicha ochadi. O'z saqlangan xabarlari uchun "
                               "chat='Saved Messages'. Keyin type_text, yuborish press_keys('Return') (yuborishdan "
                               "oldin matnni o'qib, tasdiq so'ra).", {"chat": S}, ["chat"]),
        "system_info": ("Vaqt, sana, batareya, xotira, protsessor, disk.", {}, []),
        "run_command": (f"{d.shell_name} buyrug'ini bajaradi va natijasini qaytaradi. Faqat boshqa funksiya "
                        "yetmaganda; fayl o'chirish yoki tizimni o'zgartirishdan oldin ovozda tasdiq so'ra.",
                        {"command": S}, ["command"]),
        "look_at_screen": ("Ekranning hozirgi skrinshotini oladi va senga ko'rsatadi. FAQAT kerak bo'lganda: "
                           "foydalanuvchi 'ekranga qara' desa, yoki tugma bosishdan oldin qayerdaligini bilish kerak "
                           "bo'lsa.", {}, []),
        "click": ("Oxirgi skrinshotdagi nuqtani sichqoncha bilan bosadi. x,y 0-1000 oralig'ida (0,0 chap-yuqori, "
                  "1000,1000 o'ng-past). Avval look_at_screen chaqirilgan bo'lishi shart. Yuborish, to'lash, "
                  "o'chirishni bosishdan oldin tasdiq so'ra.",
                  {"x": N, "y": N, "button": enum("left", "right", "middle"), "double": B}, ["x", "y"]),
        "scroll": ("Sichqoncha g'ildiragi bilan aylantiradi (x,y 0-1000, odatda 500,500).",
                   {"direction": enum("up", "down"), "amount": I, "x": N, "y": N}, ["direction"]),
        "list_voices": ("Jarvis ovozlari ro'yxati (nomi: tavsifi). Foydalanuvchiga 3-4 tasini taklif qil.", {}, []),
        "set_voice": ("Jarvis ovozini almashtiradi va saqlaydi. voice = list_voices'dagi aniq nom. Chaqirishdan "
                      "oldin 'bir soniya, ovozimni almashtiryapman' de; aloqa yangi ovoz bilan qayta ochiladi.",
                      {"voice": S}, ["voice"]),
        "end_conversation": ("Suhbatni tugatadi, Jarvis yana 'Hey Jarvis'ni kutadi.", {}, []),
    }
    builtin = {"look_at_screen", "set_voice", "end_conversation", "list_voices"}
    tools = {}
    for name, (desc, props, req) in spec.items():
        if name in builtin:
            if name == "look_at_screen" and "look_at_screen" in d.missing:
                continue
            fn = (lambda: {"voices": VOICES}) if name == "list_voices" else None
            tools[name] = (fn, desc, props, req)
        elif d.supports(name):
            tools[name] = (getattr(d, name), desc, props, req)
    return d, tools


def declarations(tools):
    decls = []
    for name, (_, desc, props, req) in tools.items():
        dcl = {"name": name, "description": desc}
        if props:
            dcl["parameters"] = {"type": "OBJECT", "properties": props, "required": req}
        decls.append(dcl)
    # Google Search runs on Google's side: Gemini searches and answers by voice itself.
    return [{"google_search": {}}, {"function_declarations": decls}]
