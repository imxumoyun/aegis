"""Jarvis: "Hey Jarvis" wake word -> Gemini Live voice conversation that can control this computer.

Wake word: openWakeWord's "hey_jarvis" model, run locally and offline (wakeword.py). Conversation: Gemini Live API, Uzbek by default.
Settings: the env file (see paths.py); `jarvis config` opens it.
"""
import asyncio
import collections
import json
import logging
import logging.handlers
import os
import signal
import sys
import time

from . import control, keys
from .notify import notify
from .paths import ENV_FILE, IS_WINDOWS, LOG_FILE, STATE_FILE, ensure_dirs, load_env, set_env_value

log = logging.getLogger("jarvis")

IN_RATE, OUT_RATE = 16000, 24000
FRAME = 1280  # 80 ms at 16 kHz, what openWakeWord expects


def setup_logging():
    ensure_dirs()
    handlers = [logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=2_000_000, backupCount=2, encoding="utf-8")]
    if sys.stdout is not None:  # None under pythonw on Windows
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)


class Settings:
    def __init__(self):
        e = os.environ.get
        self.model = e("JARVIS_MODEL", "gemini-live-1")
        self.voice = e("JARVIS_VOICE", "Charon")
        self.lang = e("JARVIS_LANG", "uz-UZ")
        self.location = e("JARVIS_LOCATION", "")
        self.wake = e("JARVIS_WAKE", "1") != "0"
        # Defaults chosen against false starts: at 0.5 and a single 80 ms frame, Jarvis woke up on its own from
        # speech and videos nearby. Speech must also pass the voice activity check (Silero VAD).
        self.wake_threshold = float(e("JARVIS_WAKE_THRESHOLD", "0.6"))
        self.wake_frames = max(1, int(e("JARVIS_WAKE_FRAMES", "2")))
        self.vad = float(e("JARVIS_WAKE_VAD", "0.5"))
        self.idle = float(e("JARVIS_IDLE_SECONDS", "25"))
        self.barge_in = e("JARVIS_BARGE_IN", "0") == "1"
        self.hotkey = e("JARVIS_HOTKEY", "<ctrl>+<alt>+j")
        self.temperature = float(e("JARVIS_TEMPERATURE", "0.4"))


def system_prompt(cfg: Settings, desktop, tools) -> str:
    loc = cfg.location or "foydalanuvchidan so'ra"
    has = lambda t: t in tools  # noqa: E731
    lines = [
        "Sen Jarvis — foydalanuvchining kompyuteridagi ovozli yordamchisisan. O'zbek tilida (lotin), \"siz\" deb gapir.",
        "",
        "QANDAY GAPIRISH (eng muhim):",
        "- Juda qisqa: odatda bitta gap, ko'pi bilan ikkita. Faqat so'ralgan narsani ayt.",
        "- Kirish va xulosa so'zlari yo'q: \"albatta\", \"yaxshi savol\", \"sizga yana qanday yordam bera olaman\", savolni "
        "qaytarib aytish, nima qilmoqchi ekaningni tushuntirish — bularning hammasi TAQIQLANGAN.",
        "- Buyruq bajarilsa: 1-3 so'z (\"Ochildi.\", \"Bajarildi.\"). Funksiya nomlarini aytma.",
        "- Ovozda gapirasan: markdown, yulduzcha, ro'yxat, kod yo'q. Raqamlarni so'z bilan ayt.",
        "- Foydalanuvchi batafsil so'rasagina batafsil gapir.",
        "",
        "TO'QIMA (eng muhim):",
        "- Faqat google_search natijasida yoki funksiya natijasida bor narsani fakt sifatida ayt.",
        "- Topilmasa yoki aniq bo'lmasa: \"Bu haqida aniq ma'lumot topmadim.\" — va to'xta. Taxmin, o'ylab topilgan sana, "
        "raqam, ism aytma.",
        "- Funksiya xato qaytarsa, bajarildi dema: nima bo'lmaganini bir gap bilan ayt.",
    ]
    if has("look_at_screen"):
        lines.append("- Ekranda nima borligini faqat look_at_screen bilan ko'rib ayt, taxmin qilma.")
    lines += [
        "",
        "MA'LUMOT SAVOLLARI (ob-havo, yangilik, kurs, narx, sport, faktlar): google_search bilan o'zing qidir, javobni "
        f"ovozda ayt, brauzer ochma. Joy aytilmasa: {loc}.",
        "",
        "KOMPYUTER:",
        "- Dastur nomlari inglizcha: \"brauzer\" -> browser, \"fayllar\" -> files, \"kalkulyator\" -> calculator.",
    ]
    if has("youtube_play"):
        lines.append("- Qo'shiq yoki video qo'y: youtube_play (musiqa so'ralsa music=true).")
    if has("telegram_open_chat"):
        lines.append("- Telegram chati: telegram_open_chat (saqlangan xabarlar = \"Saved Messages\").")
    if has("press_keys") and has("look_at_screen") and has("click"):
        lines.append("- Boshqa dastur ichida ish: focus_window, keyin yorliqlar (press_keys). Yorliq bilan bo'lmasa: "
                     "look_at_screen, so'ng click yoki scroll.")
    hints = desktop.prompt_hints()
    if hints:
        lines.append(hints)
    lines += [
        "- Yuborish, to'lash, o'chirish, hamma oynalarni yopish kabi qaytmas ishlardan oldin bir gap bilan tasdiq so'ra.",
        "- run_command faqat boshqa yo'l bo'lmasa; dastur o'rnatishni taklif qilma.",
        "\"Rahmat\", \"bo'ldi\", \"xayr\" desa: bir so'z bilan xayrlash va end_conversation.",
    ]
    extra = os.environ.get("JARVIS_PROMPT_EXTRA", "")
    if extra:
        lines += ["", extra]
    return "\n".join(lines)


def rms(pcm: bytes) -> float:
    import numpy as np
    if not pcm:
        return 0.0
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    return float(min(1.0, np.sqrt((x * x).mean()) / 6000))


# ---------------------------------------------------------------- audio
class Audio:
    def __init__(self):
        import sounddevice as sd
        self.loop = asyncio.get_running_loop()
        self.mic_q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self.ring = collections.deque(maxlen=15)  # ~1.2 s of audio before the wake word
        self.out_buf = bytearray()
        self.last_out = 0.0
        self.out_level = 0.0
        self.inp = sd.RawInputStream(samplerate=IN_RATE, channels=1, dtype="int16", blocksize=FRAME, callback=self._in_cb)
        self.out = sd.RawOutputStream(samplerate=OUT_RATE, channels=1, dtype="int16", blocksize=1200,
                                      callback=self._out_cb)
        self.inp.start()
        self.out.start()

    def _in_cb(self, data, frames, t, status):
        self.loop.call_soon_threadsafe(self._push, bytes(data))

    def _push(self, b):
        if self.mic_q.full():
            self.mic_q.get_nowait()
        self.mic_q.put_nowait(b)

    def _out_cb(self, outdata, frames, t, status):
        n = frames * 2
        chunk = bytes(self.out_buf[:n])
        del self.out_buf[:n]
        if chunk:
            self.last_out = time.monotonic()
        self.out_level = rms(chunk)
        outdata[:] = chunk + b"\x00" * (n - len(chunk))

    def play(self, pcm: bytes):
        self.out_buf.extend(pcm)

    def clear(self):
        self.out_buf.clear()

    def flush_mic(self):
        while not self.mic_q.empty():
            self.mic_q.get_nowait()
        self.ring.clear()

    @property
    def speaking(self):
        return bool(self.out_buf) or time.monotonic() - self.last_out < 0.4

    def beep(self, freq=880, ms=120):
        import numpy as np
        t = np.arange(int(OUT_RATE * ms / 1000)) / OUT_RATE
        tone = (np.sin(2 * np.pi * freq * t) * np.hanning(len(t)) * 9000).astype(np.int16)
        self.play(tone.tobytes())

    def close(self):
        for s in (self.inp, self.out):
            try:
                s.stop()
                s.close()
            except Exception:
                pass


class State:
    """Jarvis' live state in state.json, for the Omarchy bar widget and overlay (and the tray icon)."""

    def __init__(self, on_change=None):
        self.d = {"phase": "idle", "user": "", "jarvis": "", "tool": "", "level": 0.0}
        self.new_exchange = True
        self.on_change = on_change
        self.write()

    def set(self, **kw):
        changed = any(self.d.get(k) != v for k, v in kw.items())
        phase_changed = "phase" in kw and kw["phase"] != self.d.get("phase")
        self.d.update(kw)
        if changed:
            self.write()
        if phase_changed and self.on_change:
            self.on_change(self.d["phase"])

    def write(self):
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, STATE_FILE)


def mark_off():
    """Tell the bar/overlay that Jarvis is off (also run by systemd after the service stops)."""
    ensure_dirs()
    STATE_FILE.write_text(json.dumps({"phase": "off", "user": "", "jarvis": "", "tool": "", "level": 0}))


def key_status(status):
    key = keys.current_key()
    try:
        from .paths import KEY_STATUS_FILE
        if json.loads(KEY_STATUS_FILE.read_text()).get("status") == status:
            return
    except Exception:
        pass
    keys.write_status(status, key)


# ---------------------------------------------------------------- the assistant
class Jarvis:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.talk_now = asyncio.Event()
        self.quit = asyncio.Event()
        self.current_done: asyncio.Event | None = None
        self.lang_ok = True
        self.tray = None

    # control commands (CLI, bar, tray, hotkey)
    def cmd_talk(self):
        self.talk_now.set()
        return "ok"

    def cmd_end(self):
        d = self.current_done
        if d is not None and not d.is_set():
            log.info("end (button)")
            self.audio.clear()
            d.set()
        return "ok"

    def cmd_toggle(self):
        return self.cmd_end() if self.state.d["phase"] in ("connecting", "listening", "speaking", "working") \
            else self.cmd_talk()

    def cmd_quit(self):
        self.quit.set()
        d = self.current_done
        if d is not None:
            d.set()
        return "ok"

    def live_config(self):
        speech = {"voice_config": {"prebuilt_voice_config": {"voice_name": self.cfg.voice}}}
        if self.lang_ok:
            speech["language_code"] = self.cfg.lang
        from .tools import declarations
        return {
            "response_modalities": ["AUDIO"],
            "speech_config": speech,
            "system_instruction": self.prompt,
            "tools": declarations(self.tools),
            "input_audio_transcription": {},
            "output_audio_transcription": {},
            "context_window_compression": {"sliding_window": {}},
            "temperature": self.cfg.temperature,
        }

    async def converse(self, preroll: list, intro: str = ""):
        """One conversation. Returns a text to open the next session with when it must reconnect (voice change)."""
        from google.genai import types
        from .tools import VOICES
        audio, st = self.audio, self.state
        reconnect = None
        st.set(phase="connecting", user="", jarvis="", tool="", level=0.0)
        for attempt in range(3):
            try:
                cm = self.client.aio.live.connect(model=self.cfg.model, config=self.live_config())
                session = await cm.__aenter__()
                break
            except Exception as e:
                if self.lang_ok and "language" in str(e).lower():
                    log.warning("language_code %s rejected, retrying without it: %s", self.cfg.lang, e)
                    self.lang_ok = False
                elif attempt == 2:
                    raise
                else:
                    log.warning("connect attempt %d failed: %r", attempt + 1, e)
                    await asyncio.sleep(1)
        while not audio.mic_q.empty():  # what was said while connecting is not lost
            preroll.append(audio.mic_q.get_nowait())
        log.info("session started (voice=%s)", self.cfg.voice)
        key_status("ok")
        if intro:
            await session.send_realtime_input(text=intro)
        st.new_exchange = True
        st.set(phase="listening", user="", jarvis="", tool="")
        last_activity = time.monotonic()
        done = asyncio.Event()
        self.current_done = done
        mime = f"audio/pcm;rate={IN_RATE}"

        async def sender():
            nonlocal last_activity
            for b in preroll:
                await session.send_realtime_input(audio=types.Blob(data=b, mime_type=mime))
            silence = b"\x00" * (FRAME * 2)
            while not done.is_set():
                b = await audio.mic_q.get()
                if st.d["phase"] != "working":
                    if audio.speaking:
                        st.set(phase="speaking", level=round(audio.out_level, 2))
                    else:
                        st.set(phase="listening", level=round(rms(b), 2))
                if audio.speaking and not self.cfg.barge_in:
                    b = silence  # laptop speakers: don't let Jarvis hear itself
                await session.send_realtime_input(audio=types.Blob(data=b, mime_type=mime))
                if audio.speaking:
                    last_activity = time.monotonic()
                if time.monotonic() - last_activity > self.cfg.idle:
                    log.info("idle timeout")
                    done.set()

        def end_after_speech():
            async def wait():
                await asyncio.sleep(0.5)
                while audio.speaking:
                    await asyncio.sleep(0.1)
                done.set()
            asyncio.ensure_future(wait())

        async def receiver():
            nonlocal last_activity, reconnect
            while not done.is_set():
                async for resp in session.receive():
                    sc = resp.server_content
                    if sc:
                        if sc.interrupted:
                            audio.clear()
                        if sc.model_turn:
                            for part in sc.model_turn.parts:
                                if part.inline_data and part.inline_data.data:
                                    audio.play(part.inline_data.data)
                                    last_activity = time.monotonic()
                        if sc.input_transcription and sc.input_transcription.text:
                            log.info("SIZ: %s", sc.input_transcription.text)
                            if st.new_exchange:
                                st.new_exchange = False
                                st.set(user="", jarvis="")
                            st.set(user=(st.d["user"] + sc.input_transcription.text)[-300:])
                            last_activity = time.monotonic()
                        if sc.output_transcription and sc.output_transcription.text:
                            log.info("JARVIS: %s", sc.output_transcription.text)
                            st.set(jarvis=(st.d["jarvis"] + sc.output_transcription.text)[-400:])
                        if sc.turn_complete:
                            st.new_exchange = True
                    if resp.tool_call:
                        responses = []
                        for fc in resp.tool_call.function_calls:
                            last_activity = time.monotonic()
                            args = dict(fc.args or {})
                            log.info("tool %s %s", fc.name, args)
                            st.set(phase="working", tool=fc.name)
                            if fc.name == "end_conversation":
                                result = {"result": "suhbat tugadi"}
                                asyncio.get_running_loop().call_later(0.3, end_after_speech)
                            elif fc.name == "look_at_screen":
                                try:
                                    jpg, (w, h) = await asyncio.to_thread(self.desktop.capture_screen)
                                    # Into the context *before* the tool response, so the answer is based on it.
                                    await session.send_client_content(
                                        turns=[types.Content(role="user", parts=[
                                            types.Part(text=f"Hozirgi ekran skrinshoti ({w}x{h}):"),
                                            types.Part(inline_data=types.Blob(data=jpg, mime_type="image/jpeg"))])],
                                        turn_complete=False)
                                    result = {"result": "skrinshot yuborildi (oxirgi rasm). click uchun x,y 0-1000."}
                                except Exception as e:
                                    result = {"error": f"skrinshot olinmadi: {e}"}
                            elif fc.name == "set_voice":
                                want = str(args.get("voice", "")).strip().lower()
                                name = next((v for v in VOICES if v.lower() == want), None)
                                if not name:
                                    result = {"error": "bunday ovoz yo'q", "voices": list(VOICES)}
                                else:
                                    self.cfg.voice = name
                                    set_env_value("JARVIS_VOICE", name)
                                    reconnect = (f"Ovozing {name} ovoziga almashtirildi. Foydalanuvchiga yangi "
                                                 "ovozingda bir qisqa gap bilan ayt va savollarini kut.")
                                    result = {"result": f"{name} saqlandi; aloqa yangi ovoz bilan qayta ochiladi"}
                                    asyncio.get_running_loop().call_later(0.3, end_after_speech)
                            else:
                                fn = self.tools.get(fc.name, (None,))[0]
                                try:
                                    result = await asyncio.to_thread(fn, **args) if fn else {"error": "noma'lum funksiya"}
                                except Exception as e:
                                    log.exception("tool %s failed", fc.name)
                                    result = {"error": str(e)[:300]}
                            log.info("  -> %s", str(result)[:300])
                            responses.append(types.FunctionResponse(id=fc.id, name=fc.name, response=result))
                        st.set(phase="listening", tool="")
                        await session.send_tool_response(function_responses=responses)
                    if resp.go_away:
                        log.info("server go_away")
                        done.set()
                        return

        tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
        waiter = asyncio.create_task(done.wait())
        finished, _ = await asyncio.wait([*tasks, waiter], return_when=asyncio.FIRST_COMPLETED)
        done.set()
        for t in tasks + [waiter]:
            t.cancel()
        for t in finished:
            if t is not waiter and not t.cancelled() and t.exception():
                log.error("session error: %r", t.exception())
        try:
            await cm.__aexit__(None, None, None)
        except Exception:
            pass
        while audio.speaking:
            await asyncio.sleep(0.1)
        log.info("session ended")
        if reconnect and not self.quit.is_set():
            return reconnect
        st.set(phase="idle", level=0.0, tool="")
        return None

    def load_wake_model(self):
        from . import wakeword
        if not wakeword.models_present():
            log.info("downloading the wake word models (one time)")
            wakeword.download(progress=False)
        return wakeword.WakeWord(vad_threshold=self.cfg.vad)

    async def run(self):
        from google import genai
        cfg = self.cfg
        keys.prefer_ipv4()
        key = keys.current_key()
        if not key:
            log.error("GEMINI_API_KEY yo'q: `jarvis setup` buyrug'ini ishga tushiring yoki %s ga yozing.", ENV_FILE)
            notify("Google API kaliti yo'q. \"jarvis setup\" ni ishga tushiring.")
            keys.write_status("missing")
            return 0  # exit cleanly: no restart loop until a key is added
        self.client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})

        from .tools import build
        self.desktop, self.tools = build()
        self.prompt = system_prompt(cfg, self.desktop, self.tools)
        log.info("platform: %s; tools: %d", self.desktop.os_desc, len(self.tools))

        wake = self.load_wake_model() if cfg.wake else None
        try:
            self.audio = Audio()
        except Exception as e:
            log.error("microphone/speaker could not be opened: %r", e)
            notify("Mikrofon yoki karnay ochilmadi. Ovoz qurilmalarini tekshiring.")
            return 1
        self.state = State(on_change=self._phase_changed)

        loop = asyncio.get_running_loop()
        server = await control.serve({"talk": self.cmd_talk, "end": self.cmd_end, "toggle": self.cmd_toggle,
                                      "quit": self.cmd_quit, "ping": lambda: "pong"})
        if not IS_WINDOWS:
            loop.add_signal_handler(signal.SIGUSR1, self.cmd_talk)  # old `systemctl kill -s SIGUSR1` still works
            loop.add_signal_handler(signal.SIGUSR2, self.cmd_end)
            loop.add_signal_handler(signal.SIGTERM, self.cmd_quit)
            loop.add_signal_handler(signal.SIGINT, self.cmd_quit)
        else:
            self._windows_extras(loop)

        log.info("Tayyor. %s (model=%s, voice=%s, lang=%s, wake>=%.2f x%d)",
                 "'Hey Jarvis' deng." if wake else "Gaplashish tugmasini bosing.", cfg.model, cfg.voice, cfg.lang,
                 cfg.wake_threshold, cfg.wake_frames)
        try:
            await self._loop(wake)
        finally:
            server.close()
            control.clear()
            self.audio.close()
            mark_off()
            if self.tray:
                self.tray.stop()
        return 0

    async def _loop(self, wake):
        import numpy as np
        cfg, audio = self.cfg, self.audio
        hits, best_run, peak = 0, 0, 0.0
        quiet_until = 0.0
        while not self.quit.is_set():
            get = asyncio.ensure_future(audio.mic_q.get())
            talk = asyncio.ensure_future(self.talk_now.wait())
            stop = asyncio.ensure_future(self.quit.wait())
            await asyncio.wait([get, talk, stop], return_when=asyncio.FIRST_COMPLETED)
            for f in (talk, stop):
                f.cancel()
            if self.quit.is_set():
                get.cancel()
                break
            reason = None
            if self.talk_now.is_set():
                self.talk_now.clear()
                get.cancel()
                reason = "talk now (button)"
            else:
                b = get.result()
                audio.ring.append(b)
                if wake is None:
                    continue
                score = wake.predict(np.frombuffer(b, dtype=np.int16))
                if time.monotonic() < quiet_until:
                    continue
                # A "hit" needs wake_frames frames in a row at or above the threshold. Near misses are logged once
                # each, so the threshold can be tuned from the log.
                if score >= 0.3:
                    peak = max(peak, score)
                hits = hits + 1 if score >= cfg.wake_threshold else 0
                best_run = max(best_run, hits)
                if hits < cfg.wake_frames:
                    if score < 0.3 and peak:
                        log.info("wake word ignored (peak %.2f, %d frame(s) over %.2f)", peak, best_run,
                                 cfg.wake_threshold)
                        peak, best_run = 0.0, 0
                    continue
                reason = f"wake word ({peak:.2f}, {hits} frames)"
                hits, peak, best_run = 0, 0.0, 0
            log.info(reason)
            preroll = list(audio.ring)
            audio.beep()
            try:
                intro = await self.converse(preroll)
                while intro:  # voice changed: reopen at once with the new voice, no wake word needed
                    intro = await self.converse([], intro)
            except Exception as e:
                log.exception("conversation failed")
                msg = str(e).lower()
                if "quota" in msg or "resource_exhausted" in msg or "429" in msg:
                    key_status("quota")
                    notify("Google API kalitining limiti tugagan. Yangi kalit qo'ying: jarvis set-key")
                elif "api key" in msg or "permission" in msg or "unauthenticated" in msg:
                    key_status("invalid")
                    notify("Google API kaliti ishlamayapti. Yangi kalit qo'ying: jarvis set-key")
                else:
                    notify(f"Xato: {e}"[:200])
                self.state.set(phase="idle", level=0.0, tool="")
            self.current_done = None
            if self.quit.is_set():
                break
            audio.beep(660, 100)
            # flush mic + wake model state so the end of the conversation doesn't retrigger
            audio.flush_mic()
            if wake is not None:
                wake.reset()
            quiet_until = time.monotonic() + 1.5

    # ------------------------------------------------------------ Windows: tray icon and a global hotkey
    def _phase_changed(self, phase):
        if self.tray:
            try:
                from .tray import update
                update(self.tray, phase)
            except Exception:
                pass

    def _windows_extras(self, loop):
        if os.environ.get("JARVIS_TRAY", "1") != "0":
            try:
                from .tray import start_tray
                self.tray = start_tray(loop, self)
            except Exception as e:
                log.warning("tray icon not available: %r", e)
        if self.cfg.hotkey:
            try:
                from pynput import keyboard
                hk = keyboard.GlobalHotKeys({self.cfg.hotkey: lambda: loop.call_soon_threadsafe(self.cmd_toggle)})
                hk.daemon = True
                hk.start()
                log.info("hotkey %s = talk / end", self.cfg.hotkey)
            except Exception as e:
                log.warning("hotkey not available: %r", e)


def main() -> int:
    load_env()
    setup_logging()
    if control.running():
        log.info("Jarvis is already running")
        print("Jarvis allaqachon ishlayapti.")
        return 0
    try:
        return asyncio.run(Jarvis(Settings()).run())
    except KeyboardInterrupt:
        mark_off()
        return 0
