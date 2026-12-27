# Jarvis — o'zbekcha ovozli yordamchi

"**Hey Jarvis**" deysiz — Jarvis o'zbek tilida javob beradi va kompyuteringizni boshqaradi: dastur ochadi,
musiqa qo'yadi, ob-havoni aytadi, oynalarni boshqaradi, ekranga qarab tugma bosadi.

- Linux (Ubuntu, Fedora, Debian, Mint, Arch, Omarchy) va Windows 10/11 da ishlaydi.
- Suhbat Google **Gemini Live** orqali. Har kim **o'zining bepul Google API kalitini** ulaydi.
- "Hey Jarvis" so'zi kompyuterning o'zida, internetsiz aniqlanadi. Ovozingiz Google'ga faqat shu so'zdan
  keyin, suhbat davomida yuboriladi.

## O'rnatish

Bitta buyruq. U kerakli hamma narsani o'zi o'rnatadi, keyin Google API kalitini so'raydi.

**Linux** (terminalda):

```bash
curl -fsSL https://raw.githubusercontent.com/imxumoyun/jarvis-uz/main/install.sh | sh
```

`curl` bo'lmasa:

```bash
wget -qO- https://raw.githubusercontent.com/imxumoyun/jarvis-uz/main/install.sh | sh
```

**Windows** (Pusk → "PowerShell" ni oching va yozing):

```powershell
irm https://raw.githubusercontent.com/imxumoyun/jarvis-uz/main/install.ps1 | iex
```

Administrator huquqi kerak emas. Birinchi o'rnatish 1–3 daqiqa davom etadi.

### Google API kaliti (bepul)

O'rnatish oxirida kichik oyna ochiladi:

1. **"Kalit olish sahifasini ochish"** tugmasini bosing ([aistudio.google.com/apikey](https://aistudio.google.com/apikey)).
2. Google hisobingiz bilan kiring va **Create API key** ni bosing.
3. Kalitni nusxalang (**Copy**), oynadagi **Joylash** va **Saqlash** tugmalarini bosing.

Jarvis kalitni tekshiradi va saqlaydi. Shu bilan tamom: Jarvis ishga tushadi va har safar kompyuter yonganda o'zi
yonadi.

Keyinchalik kalitni almashtirish: yangi kalitni nusxalang va `jarvis set-key` buyrug'ini bering (yoki
`jarvis setup --key-only`). Windows'da soat yonidagi Jarvis belgisi menyusidan ham qo'yish mumkin.

## Foydalanish

"Hey Jarvis" deng, qisqa signal eshitiladi, keyin gapiring:

- "Telegramni och", "brauzerni yop", "terminalga o't"
- "Ertaga Toshkentda havo qanday bo'ladi?", "Dollar kursi qancha?"
- "Shoxrux Mirzoning qo'shig'ini qo'y", "keyingisi", "ovozni 40 foizga qo'y"
- "Ekranga qara, nima ko'ryapsan?", "shu tugmani bos"
- "Ovozingni almashtir", "5 daqiqadan keyin eslat"
- "Rahmat" yoki "bo'ldi" — suhbat tugaydi.

"Hey Jarvis" demasdan gaplashish:

| Tizim | Qanday |
| --- | --- |
| Windows | **Ctrl+Alt+J**, yoki soat yonidagi mikrofon belgisini bosing |
| Omarchy | paneldagi Jarvis tugmasi (o'ng tugma = gaplashish) |
| Ubuntu, Fedora va boshqalar | o'zingiz klaviatura yorlig'i qo'ying: Sozlamalar → Klaviatura → Maxsus yorliqlar → buyruq `jarvis toggle` |

## Yoqish va o'chirish

```bash
jarvis stop
```

Jarvis o'chadi va **o'zingiz yoqmaguningizcha** qayta yonmaydi (kompyuter qayta yonganda ham).

```bash
jarvis start
```

Yana yoqadi (kompyuter yonganda ham o'zi yonadigan bo'ladi). `jarvis status` — hozirgi holat.

Windows'da: soat yonidagi belgi → **Jarvisni o'chirish**. Qayta yoqish: Pusk → PowerShell → `jarvis start`.

## Sozlamalar

`jarvis config` sozlamalar faylini ochadi (Linux: `~/.config/jarvis/env`, Windows: `%APPDATA%\jarvis\env`).
Muhimlari:

| Sozlama | Nima qiladi |
| --- | --- |
| `JARVIS_LOCATION=Toshkent` | ob-havo kabi savollarda joy aytilmasa shu joy olinadi |
| `JARVIS_WAKE_THRESHOLD=0.6` | "Hey Jarvis" sezgirligi. O'zidan yonib ketaversa oshiring (0.7), eshitmasa kamaytiring (0.5) |
| `JARVIS_WAKE_FRAMES=2` | so'z ketma-ket nechta 80 ms bo'lakda eshitilishi kerak. Ko'proq = o'zidan yonishi kamroq |
| `JARVIS_WAKE=0` | "Hey Jarvis" butunlay o'chadi, faqat tugma/yorliq bilan gaplashasiz |
| `JARVIS_VOICE=Charon` | ovoz (30 ta ovoz bor, Jarvisdan "ovozingni almashtir" deb so'rasangiz ham bo'ladi) |
| `JARVIS_IDLE_SECONDS=25` | jim tursangiz necha soniyadan keyin suhbat yopiladi |
| `JARVIS_BARGE_IN=1` | Jarvis gapirayotganda uning gapini bo'lish (faqat quloqchin bilan) |
| `JARVIS_HOTKEY=<ctrl>+<alt>+j` | Windows'dagi gaplashish tugmasi |

O'zgartirgandan keyin: `jarvis restart`.

## Nimalar ishlaydi

| | Windows | Linux X11 | GNOME / KDE Wayland | Hyprland, Sway |
| --- | :-: | :-: | :-: | :-: |
| Savollarga javob (Google qidiruv) | ✓ | ✓ | ✓ | ✓ |
| Dastur ochish, sayt, YouTube | ✓ | ✓ | ✓ | ✓ |
| Ovoz, musiqa, yorug'lik, qulflash | ✓ | ✓ | ✓ | ✓ |
| Oynalarni ko'rish, o'tish, yopish | ✓ | ✓ | KDE: `kdotool` bilan | ✓ |
| Tugma bosish, matn yozish | ✓ | ✓ | — | ✓ |
| Ekranga qarash va sichqoncha | ✓ | ✓ | faqat qarash | ✓ |
| Ish stollari, mavzular, panel | — | — | — | Hyprland / Omarchy |

GNOME va KDE Wayland xavfsizlik uchun dasturlarga sichqoncha va klaviaturani boshqarishga ruxsat bermaydi. Hamma
imkoniyat kerak bo'lsa, kirish oynasida "Ubuntu on Xorg" sessiyasini tanlang.

`jarvis doctor` shu kompyuterda nimalar ishlashini ko'rsatadi.

## Muammolar

- **O'zidan yonib ketyapti.** Sozlamalarda `JARVIS_WAKE_THRESHOLD=0.7` qiling, keyin `jarvis restart`. `jarvis log` da
  `wake word ignored (peak …)` qatorlari qaysi ball bilan rad etilganini ko'rsatadi.
- **"Hey Jarvis"ni eshitmayapti.** Mikrofonni tekshiring (`jarvis doctor`), aniqroq va bir oz balandroq ayting yoki
  `JARVIS_WAKE_THRESHOLD=0.5` qiling. Windows: Sozlamalar → Maxfiylik → Mikrofon → "Ilovalarga ruxsat" yoqilgan bo'lsin.
- **"Kalit limiti tugagan".** Bepul kalitning kunlik chegarasi bor. Ertaga ishlaydi yoki boshqa Google hisobidan yangi
  kalit oling va `jarvis set-key` qiling.
- **Boshqa xato.** `jarvis log` (Windows: soat yonidagi belgi → Log).

## Yangilash va o'chirib tashlash

Yangilash: o'rnatish buyrug'ini qayta bering (kalit va sozlamalar saqlanib qoladi).

O'chirib tashlash:

```bash
jarvis uninstall
```

```bash
uv tool uninstall jarvis-uz
```

## Barcha buyruqlar

```
jarvis setup            birinchi sozlash (kalit, model, avtomatik ishga tushish)
jarvis start | stop     yoqish / o'chirish (o'chiq qolsa, qayta yonmaydi)
jarvis restart | status
jarvis talk | end       "Hey Jarvis"siz gaplashish / suhbatni tugatish
jarvis toggle           gaplashish yoki tugatish (klaviatura yorlig'i uchun)
jarvis set-key          nusxalangan yangi kalitni qo'yish
jarvis key-page         kalit olish sahifasini ochish
jarvis check-key        kalitni tekshirish
jarvis config | log     sozlamalar fayli / log
jarvis doctor           bu kompyuterda nimalar ishlaydi
jarvis uninstall        o'chirish va avtomatik ishga tushishni olib tashlash
```

## Mualliflar va litsenziyalar

- Jarvis kodi: MIT litsenziyasi (`LICENSE`).
- "Hey Jarvis"ni aniqlash [openWakeWord](https://github.com/dscripka/openWakeWord) (Apache 2.0) usulida ishlaydi
  (`src/jarvis_uz/wakeword.py`). Uning `hey_jarvis` modeli muallif tomonidan CC BY-NC-SA 4.0 (notijorat) litsenziyasida
  tarqatiladi; Jarvis uni o'zi bilan olib yurmaydi, `jarvis setup` openWakeWord sahifasidan yuklab oladi.
- Ovozni aniqlash: [Silero VAD](https://github.com/snakers4/silero-vad) (MIT).

---

## English

Jarvis is an Uzbek-speaking voice assistant: a local "Hey Jarvis" wake word (openWakeWord) followed by a Gemini Live
voice conversation that can control the computer (apps, windows, media, volume, keyboard, mouse, screen). It runs on
Linux (X11, GNOME/KDE Wayland, Hyprland, Sway) and Windows 10/11. Each user brings their own free Google AI Studio
API key.

Install: Linux `curl -fsSL https://raw.githubusercontent.com/imxumoyun/jarvis-uz/main/install.sh | sh`;
Windows PowerShell `irm https://raw.githubusercontent.com/imxumoyun/jarvis-uz/main/install.ps1 | iex`.
The installer gets [uv](https://docs.astral.sh/uv/), which installs Python 3.11 and the dependencies in their own
environment, then `jarvis setup` asks for the key in a small window and enables start at login.

The system prompt is Uzbek; `JARVIS_LANG` and `JARVIS_PROMPT_EXTRA` let you adapt it.

License: MIT.
