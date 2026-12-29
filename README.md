# Aegis — o'zbekcha ovozli yordamchi

"**Hey Aegis**" (o'qilishi: "Hey Eyjis") deysiz — Aegis o'zbek tilida javob beradi va kompyuteringizni boshqaradi: dastur ochadi,
musiqa qo'yadi, ob-havoni aytadi, oynalarni boshqaradi, ekranga qarab tugma bosadi.

- Linux (Ubuntu, Fedora, Debian, Mint, Arch, Omarchy) va Windows 10/11 da ishlaydi.
- Suhbat Google **Gemini Live** orqali. Har kim **o'zining bepul Google API kalitini** ulaydi.
- "Hey Aegis" so'zi kompyuterning o'zida, internetsiz aniqlanadi. Ovozingiz Google'ga faqat shu so'zdan
  keyin, suhbat davomida yuboriladi.

## O'rnatish

Bitta buyruq. U kerakli hamma narsani o'zi o'rnatadi, keyin Google API kalitini so'raydi.

**Linux** (terminalda):

```bash
curl -fsSL https://raw.githubusercontent.com/imxumoyun/aegis/main/install.sh | sh
```

`curl` bo'lmasa:

```bash
wget -qO- https://raw.githubusercontent.com/imxumoyun/aegis/main/install.sh | sh
```

**Windows** (Pusk → "PowerShell" ni oching va yozing):

```powershell
irm https://raw.githubusercontent.com/imxumoyun/aegis/main/install.ps1 | iex
```

Administrator huquqi kerak emas. Birinchi o'rnatish 1–3 daqiqa davom etadi.

### Google API kaliti (bepul)

O'rnatish oxirida kichik oyna ochiladi:

1. **"Kalit olish sahifasini ochish"** tugmasini bosing ([aistudio.google.com/apikey](https://aistudio.google.com/apikey)).
2. Google hisobingiz bilan kiring va **Create API key** ni bosing.
3. Kalitni nusxalang (**Copy**), oynadagi **Joylash** va **Saqlash** tugmalarini bosing.

Aegis kalitni tekshiradi va saqlaydi. Shu bilan tamom: Aegis ishga tushadi va har safar kompyuter yonganda o'zi
yonadi.

Keyinchalik kalitni almashtirish: yangi kalitni nusxalang va `aegis set-key` buyrug'ini bering (yoki
`aegis setup --key-only`). Windows'da soat yonidagi Aegis belgisi menyusidan ham qo'yish mumkin.

## Foydalanish

"Hey Aegis" deng, qisqa signal eshitiladi, keyin gapiring:

- "Telegramni och", "brauzerni yop", "terminalga o't"
- "Ertaga Toshkentda havo qanday bo'ladi?", "Dollar kursi qancha?"
- "Shoxrux Mirzoning qo'shig'ini qo'y", "keyingisi", "ovozni 40 foizga qo'y"
- "Ekranga qara, nima ko'ryapsan?", "shu tugmani bos"
- "Ovozingni almashtir", "5 daqiqadan keyin eslat"
- "Rahmat" yoki "bo'ldi" — suhbat tugaydi.

"Hey Aegis" demasdan gaplashish:

| Tizim | Qanday |
| --- | --- |
| Windows | **Ctrl+Alt+J**, yoki soat yonidagi mikrofon belgisini bosing |
| Omarchy | paneldagi Aegis tugmasi (o'ng tugma = gaplashish) |
| Ubuntu, Fedora va boshqalar | o'zingiz klaviatura yorlig'i qo'ying: Sozlamalar → Klaviatura → Maxsus yorliqlar → buyruq `aegis toggle` |

## Yoqish va o'chirish

```bash
aegis stop
```

Aegis o'chadi va **o'zingiz yoqmaguningizcha** qayta yonmaydi (kompyuter qayta yonganda ham).

```bash
aegis start
```

Yana yoqadi (kompyuter yonganda ham o'zi yonadigan bo'ladi). `aegis status` — hozirgi holat.

Windows'da: soat yonidagi belgi → **Aegisni o'chirish**. Qayta yoqish: Pusk → PowerShell → `aegis start`.

## Sozlamalar

`aegis config` sozlamalar faylini ochadi (Linux: `~/.config/aegis/env`, Windows: `%APPDATA%\aegis\env`).
Muhimlari:

| Sozlama | Nima qiladi |
| --- | --- |
| `AEGIS_LOCATION=Toshkent` | ob-havo kabi savollarda joy aytilmasa shu joy olinadi |
| `AEGIS_WAKE_THRESHOLD=0.6` | "Hey Aegis" sezgirligi. O'zidan yonib ketaversa oshiring (0.7), eshitmasa kamaytiring (0.5) |
| `AEGIS_WAKE_FRAMES=2` | so'z ketma-ket nechta 80 ms bo'lakda eshitilishi kerak. Ko'proq = o'zidan yonishi kamroq |
| `AEGIS_WAKE=0` | "Hey Aegis" butunlay o'chadi, faqat tugma/yorliq bilan gaplashasiz |
| `AEGIS_VOICE=Charon` | ovoz (30 ta ovoz bor, Aegisdan "ovozingni almashtir" deb so'rasangiz ham bo'ladi) |
| `AEGIS_IDLE_SECONDS=25` | jim tursangiz necha soniyadan keyin suhbat yopiladi |
| `AEGIS_BARGE_IN=1` | Aegis gapirayotganda uning gapini bo'lish (faqat quloqchin bilan) |
| `AEGIS_HOTKEY=<ctrl>+<alt>+j` | Windows'dagi gaplashish tugmasi |

O'zgartirgandan keyin: `aegis restart`.

## Nimalar ishlaydi

| | Windows | Linux X11 | GNOME Wayland (Fedora, Ubuntu) | KDE Wayland | Hyprland, Sway |
| --- | :-: | :-: | :-: | :-: | :-: |
| Savollarga javob (Google qidiruv) | ✓ | ✓ | ✓ | ✓ | ✓ |
| Dastur ochish, sayt, YouTube | ✓ | ✓ | ✓ | ✓ | ✓ |
| Ovoz, musiqa, yorug'lik, qulflash | ✓ | ✓ | ✓ | ✓ | ✓ |
| Oynalarni ko'rish, o'tish, yopish | ✓ | ✓ | ✓ | `kdotool` bilan | ✓ |
| Tugma bosish, matn yozish | ✓ | ✓ | ✓ | — | ✓ |
| Ekranga qarash va sichqoncha | ✓ | ✓ | ✓ | faqat qarash | ✓ |
| Ish stollari, mavzular, panel | — | — | — | — | Hyprland / Omarchy |

**GNOME (Fedora, Ubuntu) da:** GNOME oddiy dasturlarga oynalarni ko'rish, tugma bosish va sichqonchani boshqarishga
ruxsat bermaydi. Shuning uchun `aegis setup` GNOME'ga Aegis'ning kichik kengaytmasini o'rnatadi (GNOME 45 va undan
yangi). **O'rnatgandan keyin tizimdan bir marta chiqib, qayta kiring** — GNOME yangi kengaytmani faqat shunda
yuklaydi. Kengaytmadan faqat Aegis foydalana oladi (u har safar yangi maxfiy kalit yaratadi va faqat Aegis o'qiy
oladigan faylga yozadi). `aegis doctor` uning holatini ko'rsatadi.

KDE Wayland dasturlarga klaviatura va sichqonchani boshqarishga ruxsat bermaydi; hamma imkoniyat kerak bo'lsa, kirish
oynasida X11 sessiyasini tanlang.

`aegis doctor` shu kompyuterda nimalar ishlashini ko'rsatadi.

## Muammolar

- **O'zidan yonib ketyapti.** Sozlamalarda `AEGIS_WAKE_THRESHOLD=0.7` qiling, keyin `aegis restart`. `aegis log` da
  `wake word ignored (peak …)` qatorlari qaysi ball bilan rad etilganini ko'rsatadi.
- **"Hey Aegis"ni eshitmayapti.** Mikrofonni tekshiring (`aegis doctor`), aniqroq va bir oz balandroq ayting yoki
  `AEGIS_WAKE_THRESHOLD=0.5` qiling. Windows: Sozlamalar → Maxfiylik → Mikrofon → "Ilovalarga ruxsat" yoqilgan bo'lsin.
- **"Kalit limiti tugagan".** Bepul kalitning kunlik chegarasi bor. Ertaga ishlaydi yoki boshqa Google hisobidan yangi
  kalit oling va `aegis set-key` qiling.
- **Boshqa xato.** `aegis log` (Windows: soat yonidagi belgi → Log).

## Yangilash va o'chirib tashlash

Yangilash: o'rnatish buyrug'ini qayta bering (kalit va sozlamalar saqlanib qoladi).

O'chirib tashlash:

```bash
aegis uninstall
```

```bash
uv tool uninstall aegis
```

## Barcha buyruqlar

```
aegis setup            birinchi sozlash (kalit, avtomatik ishga tushish)
aegis start | stop     yoqish / o'chirish (o'chiq qolsa, qayta yonmaydi)
aegis restart | status
aegis talk | end       "Hey Aegis"siz gaplashish / suhbatni tugatish
aegis toggle           gaplashish yoki tugatish (klaviatura yorlig'i uchun)
aegis set-key          nusxalangan yangi kalitni qo'yish
aegis key-page         kalit olish sahifasini ochish
aegis check-key        kalitni tekshirish
aegis config | log     sozlamalar fayli / log
aegis doctor           bu kompyuterda nimalar ishlaydi
aegis uninstall        o'chirish va avtomatik ishga tushishni olib tashlash
```

## Mualliflar va litsenziyalar

- Aegis kodi: MIT litsenziyasi (`LICENSE`).
- "Hey Aegis"ni aniqlash [openWakeWord](https://github.com/dscripka/openWakeWord) (Apache 2.0) usulida va uning
  ovoz modellari (`melspectrogram.onnx`, `embedding_model.onnx`, Apache 2.0) bilan ishlaydi (`src/aegis/wakeword.py`).
- `hey_aegis.onnx` modeli Aegis uchun `training/` dagi skriptlar bilan o'rgatilgan. Batafsil:
  [`src/aegis/models/LICENSE.md`](src/aegis/models/LICENSE.md).
- Ovozni aniqlash: [Silero VAD](https://github.com/snakers4/silero-vad) (MIT).

---

## English

Aegis is an Uzbek-speaking voice assistant: a local "Hey Aegis" wake word (openWakeWord) followed by a Gemini Live
voice conversation that can control the computer (apps, windows, media, volume, keyboard, mouse, screen). It runs on
Linux (X11, GNOME Wayland through a bundled GNOME Shell extension, KDE, Hyprland, Sway) and Windows 10/11. Each user brings their own free Google AI Studio
API key.

Install: Linux `curl -fsSL https://raw.githubusercontent.com/imxumoyun/aegis/main/install.sh | sh`;
Windows PowerShell `irm https://raw.githubusercontent.com/imxumoyun/aegis/main/install.ps1 | iex`.
The installer gets [uv](https://docs.astral.sh/uv/), which installs Python 3.11 and the dependencies in their own
environment, then `aegis setup` asks for the key in a small window and enables start at login.

The system prompt is Uzbek; `AEGIS_LANG` and `AEGIS_PROMPT_EXTRA` let you adapt it.

License: MIT.
