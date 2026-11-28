"""Instinct voice engine: wake word, recording, Telegram send/receive, playback.

Runs entirely in background threads. The UI talks to it through public methods
and receives updates through the `emit(event_dict)` callback.
"""
from __future__ import annotations

import asyncio
import base64
import collections
import json
import logging
import math
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import wave
import zipfile

import numpy as np

import settings as S

log = logging.getLogger("instinct")

SAMPLE_RATE = 16000
BLOCK = 1600  # 100 ms
CREATE_NO_WINDOW = 0x08000000


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def ffmpeg_exe() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def run_ffmpeg(args: list[str]) -> bool:
    exe = ffmpeg_exe()
    if not exe:
        return False
    try:
        subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args],
                       check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
        return True
    except subprocess.CalledProcessError as exc:
        log.warning("ffmpeg failed: %s", exc.stderr.decode("utf-8", "replace")[:300])
        return False


def wav_to_ogg(wav_path: str) -> str | None:
    ogg = os.path.splitext(wav_path)[0] + ".ogg"
    ok = run_ffmpeg(["-i", wav_path, "-c:a", "libopus", "-b:a", "32k", "-ar", "48000",
                     "-ac", "1", "-application", "voip", ogg])
    return ogg if ok and os.path.exists(ogg) else None


def decode_pcm(path: str, rate: int = 48000) -> np.ndarray | None:
    tmp = os.path.join(tempfile.mkdtemp(prefix="instinct_dec_"), "o.wav")
    try:
        if not run_ffmpeg(["-i", path, "-ar", str(rate), "-ac", "1", "-c:a", "pcm_s16le", tmp]):
            return None
        with wave.open(tmp, "rb") as wf:
            return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).copy()
    finally:
        shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)


def peaks(samples: np.ndarray, n: int = 56) -> list[float]:
    if samples is None or samples.size == 0:
        return [0.0] * n
    x = np.abs(samples.astype(np.float32))
    chunks = np.array_split(x, n)
    vals = np.array([float(c.max()) if c.size else 0.0 for c in chunks])
    top = vals.max() or 1.0
    return [round(float(v / top), 3) for v in vals]


def level_of(rms: float) -> float:
    """Map raw RMS to 0..1 on a log scale (quiet mics still show movement)."""
    return max(0.0, min(1.0, math.log10(1.0 + rms) / math.log10(1.0 + 2500.0)))


AR_START, AR_END = "؀", "ۿ"
# Fold Arabic hamza/alef/ta-marbuta variants so wake words match loosely.
_AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي",
                          "ة": "ه", "ؤ": "و", "ئ": "ي"})


def _norm(text: str) -> str:
    out = []
    for ch in text.lower().translate(_AR_FOLD):
        out.append(ch if (ch.isalnum() or AR_START <= ch <= AR_END) else " ")
    return " ".join("".join(out).split())


def _lev(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a or not b:
        return len(a) or len(b)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def is_wake_word(text: str, words: list[str]) -> bool:
    t = _norm(text)
    if not t:
        return False
    flat_t = t.replace(" ", "")
    for word in words:
        w = _norm(word)
        if not w:
            continue
        flat_w = w.replace(" ", "")
        if w in t or flat_w in flat_t:
            return True
        if len(flat_w) >= 6 and _lev(flat_t, flat_w) <= 1:
            return True
        if " " not in w and len(flat_w) >= 6:
            for tok in t.split():
                if len(tok) >= 5 and _lev(tok, flat_w) <= 1:
                    return True
    return False


def build_grammar(words: list[str], model_name: str, extra: list[str] | None = None) -> str:
    wants_ar = "ar" in model_name.lower().split("-")
    keep = [w.lower().strip() for w in list(words) + list(extra or [])
            if any(AR_START <= c <= AR_END for c in w) == wants_ar and w.strip()]
    return json.dumps((keep or ["instinct"]) + ["[unk]"], ensure_ascii=False)


def hhmm_to_min(s: str) -> int:
    try:
        h, m = str(s).split(":")
        return (int(h) % 24) * 60 + int(m) % 60
    except Exception:
        return 0


def in_quiet_hours(start: str, end: str, now: time.struct_time | None = None) -> bool:
    now = now or time.localtime()
    cur, a, b = now.tm_hour * 60 + now.tm_min, hhmm_to_min(start), hhmm_to_min(end)
    if a == b:
        return False
    return a <= cur < b if a < b else (cur >= a or cur < b)


def screen_locked() -> bool:
    """True while the Windows lock screen is in front."""
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            buf = ctypes.create_unicode_buffer(520)
            size = wintypes.DWORD(520)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower() in ("lockapp.exe", "logonui.exe")
        finally:
            kernel32.CloseHandle(h)
    except Exception:
        pass
    return False


def qr_data_uri(url: str) -> str:
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathFillImage, border=2, box_size=10)
    svg = img.to_string()
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode()


# ----------------------------------------------------------------------------
# engine
# ----------------------------------------------------------------------------
class Engine:
    def __init__(self, cfg: S.Config, emit) -> None:
        self.cfg = cfg
        self._emit = emit
        self.loop: asyncio.AbstractEventLoop | None = None
        self.client = None
        self.entity = None
        self.target_id = None
        self.account = None
        self.auth = {"step": "boot"}
        self.link = "offline"
        self.error = ""
        self.feed: collections.deque = collections.deque(maxlen=120)
        self.stats = {"tx": 0, "rx": 0, "started": time.time()}

        self._stop = threading.Event()
        self._manual = threading.Event()
        self._skip_play = threading.Event()
        self._recording = False
        self._record_started = 0.0
        self._sending = 0
        self._waiting_until = 0.0
        self._playing = False
        self._in_level = 0.0
        self._out_level = 0.0
        self._last_state = None
        self._send_q: queue.Queue = queue.Queue()
        self._play_q: queue.Queue = queue.Queue()
        self._audio_started = False
        self._model_path = None
        self._qr = None
        self._phone = None
        self._handlers_on = False
        self._audio_restart = threading.Event()
        self.hotkeys: dict = {}
        self._idle_sleep = False
        self._last_activity = time.time()
        self._locked = False
        self._block = None
        self._followup = False
        self._followup_pending = threading.Event()
        self._vocab = None  # vosk.Model used to check words
        self.on_block = None  # callback when listening becomes blocked/unblocked

    # ------------------------------------------------------------------ public
    def start(self) -> None:
        os.makedirs(S.CACHE_DIR, exist_ok=True)
        for name in os.listdir(S.CACHE_DIR):
            shutil.rmtree(os.path.join(S.CACHE_DIR, name), ignore_errors=True)
        threading.Thread(target=self._loop_thread, name="telegram", daemon=True).start()
        threading.Thread(target=self._ticker, name="ticker", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        if self.loop and self.client:
            try:
                asyncio.run_coroutine_threadsafe(self.client.disconnect(), self.loop).result(5)
            except Exception:
                pass

    def snapshot(self) -> dict:
        return {
            "state": self.state(),
            "auth": self.auth,
            "link": self.link,
            "error": self.error,
            "account": self.account,
            "target": {"name": self.cfg.get("target_name"), "ref": str(self.cfg.get("target") or "")},
            "feed": [self._public(i) for i in self.feed],
            "stats": self.stats,
            "settings": self.cfg.public(),
            "autostart": S.autostart_enabled(),
            "model": self.cfg.get("vosk_model"),
            "version": S.APP_VERSION,
            "hotkeys": self.hotkeys,
            "block": self._block,
        }

    def ptt(self) -> None:
        """Push-to-talk: start recording now, or stop the current recording."""
        self._touch()
        if self._playing:
            self._skip_play.set()  # talking over the reply interrupts it
        self._manual.set()

    def _touch(self) -> None:
        self._last_activity = time.time()
        if self._idle_sleep:
            self._idle_sleep = False

    def _settings_changed(self) -> None:
        self.cfg.save()
        self._emit({"type": "settings", "settings": self.cfg.public()})

    def set_mic(self, enabled: bool) -> None:
        """Toggle from the WAKE button / tray / hotkey. Turning on also clears timed and idle pauses."""
        self.cfg["mic_enabled"] = bool(enabled)
        if enabled:
            self.cfg["pause_until"] = 0
            self._touch()
        self._settings_changed()

    def toggle_mic(self) -> None:
        """Hotkey / tray: pause if listening, otherwise resume."""
        if self.block_reason() is None:
            self.pause(None)
        else:
            self.resume()

    def pause(self, minutes: float | None) -> None:
        """Pause the wake word: for N minutes, or until resumed (None)."""
        if minutes:
            self.cfg["mic_enabled"] = True
            self.cfg["pause_until"] = time.time() + float(minutes) * 60
        else:
            self.cfg["mic_enabled"] = False
            self.cfg["pause_until"] = 0
        self._settings_changed()

    def resume(self) -> None:
        self.set_mic(True)

    def block_reason(self) -> dict | None:
        """Why wake-word listening is off right now (None = listening)."""
        now = time.time()
        if not self.cfg.get("mic_enabled", True):
            return {"kind": "manual", "text": "Paused until you resume"}
        until = float(self.cfg.get("pause_until") or 0)
        if until > now:
            return {"kind": "timed", "text": "Paused until " + time.strftime("%H:%M", time.localtime(until)),
                    "until": until}
        if self.cfg.get("quiet_hours") and in_quiet_hours(self.cfg.get("quiet_start"), self.cfg.get("quiet_end")):
            return {"kind": "quiet", "text": f"Quiet hours until {self.cfg.get('quiet_end')}"}
        if self.cfg.get("pause_on_lock", True) and self._locked:
            return {"kind": "lock", "text": "PC locked"}
        if self._idle_sleep:
            return {"kind": "idle", "text": "Sleeping after inactivity"}
        return None

    def check_words(self, words) -> list[str]:
        """Words the speech model does not know (those can never trigger)."""
        if isinstance(words, str):
            words = [w for w in words.split(",")]
        try:
            import vosk
            if self._vocab is None:
                vosk.SetLogLevel(-1)
                self._vocab = vosk.Model(self._model_path or self._model())
            unknown = []
            for phrase in words:
                for w in _norm(phrase).split():
                    if any(AR_START <= c <= AR_END for c in w):
                        continue  # Arabic words need the Arabic model; skip
                    if self._vocab.vosk_model_find_word(w) < 0 and w not in unknown:
                        unknown.append(w)
            return unknown
        except Exception:
            log.exception("vocab check")
            return []

    def test_connection(self) -> dict:
        async def ping():
            t0 = time.perf_counter()
            await self.client.get_me()
            return round((time.perf_counter() - t0) * 1000)
        try:
            return {"ok": True, "ms": self._call(ping(), 20)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def send_test(self) -> dict:
        async def go():
            await self.client.send_message(self.entity, f"{self.cfg.get('assistant_name') or 'Instinct'} desktop: connection test")
        try:
            self._call(go(), 30)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def stop_speaking(self) -> None:
        self._skip_play.set()

    def replay(self, item_id: str) -> None:
        for item in self.feed:
            if item.get("id") == item_id and item.get("file") and os.path.exists(item["file"]):
                self._play_q.put((item["file"], False))
                return

    INT_KEYS = {"silence_rms", "max_record_seconds", "follow_up_seconds", "no_speech_timeout",
                "auto_sleep_minutes", "chime_volume", "reply_volume", "proxy_port"}
    BOOL_KEYS = {"beep", "autoplay", "mic_enabled", "start_minimized", "reduce_motion", "always_on_top",
                 "voice_commands", "quiet_hours", "pause_on_lock"}

    def update_settings(self, changes: dict) -> dict:
        audio_changed = proxy_changed = False
        for key, val in (changes or {}).items():
            if key not in S.UI_KEYS:
                continue
            if key == "wake_words" and isinstance(val, str):
                val = [w.strip() for w in val.split(",") if w.strip()]
            if key in ("input_device", "output_device"):
                val = None if val in (None, "", "default", -1) else int(val)
                audio_changed = audio_changed or (key == "input_device" and val != self.cfg.get(key))
            elif key in self.INT_KEYS:
                val = int(float(val or 0))
            elif key in self.BOOL_KEYS:
                val = bool(val)
            elif key == "silence_seconds":
                val = float(val)
            elif key == "pause_until":
                val = float(val or 0)
            elif key == "assistant_name":
                val = (str(val).strip() or "Instinct")[:24]
            if key in ("wake_words", "voice_commands") and val != self.cfg.get(key):
                audio_changed = True
            if key in S.PROXY_KEYS and val != self.cfg.get(key):
                proxy_changed = True
            self.cfg[key] = val
        if "mic_enabled" in (changes or {}) and self.cfg["mic_enabled"]:
            self.cfg["pause_until"] = 0
            self._touch()
        self._settings_changed()
        if audio_changed:
            self._audio_restart.set()
        if proxy_changed and self.loop:
            asyncio.run_coroutine_threadsafe(self._reconnect(), self.loop)
        return self.cfg.public()

    def _proxy(self):
        t = (self.cfg.get("proxy_type") or "none").lower()
        host, port = self.cfg.get("proxy_host"), int(self.cfg.get("proxy_port") or 0)
        if t == "none" or not host or not port:
            return None, None
        if t == "mtproxy":
            from telethon import connection
            return connection.ConnectionTcpMTProxyRandomizedIntermediate, (host, port, self.cfg.get("proxy_secret") or "")
        return None, {"proxy_type": t, "addr": host, "port": port, "rdns": True,
                      "username": self.cfg.get("proxy_user") or None, "password": self.cfg.get("proxy_pass") or None}

    async def _reconnect(self) -> None:
        self._toast("Reconnecting with new connection settings...")
        try:
            if self.client:
                await self.client.disconnect()
        except Exception:
            pass
        self.client = None
        self._handlers_on = False
        self._held_dcs = set()
        await self._boot()

    @staticmethod
    def devices() -> dict:
        try:
            import sounddevice as sd
            apis = sd.query_hostapis()
            mme = next((i for i, a in enumerate(apis) if a["name"] == "MME"), None)
            ins, outs = [], []
            for i, d in enumerate(sd.query_devices()):
                if mme is not None and d["hostapi"] != mme:
                    continue
                if "Sound Mapper" in d["name"]:
                    continue
                if d["max_input_channels"] > 0:
                    ins.append({"id": i, "name": d["name"]})
                if d["max_output_channels"] > 0:
                    outs.append({"id": i, "name": d["name"]})
            din = sd.query_devices(kind="input")["name"]
            dout = sd.query_devices(kind="output")["name"]
            return {"inputs": ins, "outputs": outs, "default_in": din, "default_out": dout}
        except Exception as exc:
            return {"inputs": [], "outputs": [], "error": str(exc)}

    # auth (called from UI threads) -------------------------------------------
    def _call(self, coro, timeout: float = 60):
        if not self.loop:
            raise RuntimeError("Engine not started")
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    def set_keys(self, api_id, api_hash: str) -> None:
        self.cfg["api_id"] = int(str(api_id).strip())
        self.cfg["api_hash"] = str(api_hash).strip()
        self.cfg.save()
        asyncio.run_coroutine_threadsafe(self._boot(), self.loop)

    def login_qr(self) -> None:
        asyncio.run_coroutine_threadsafe(self._qr_flow(), self.loop)

    def send_code(self, phone: str) -> dict:
        return self._call(self._send_code(phone.strip()))

    def submit_code(self, code: str) -> dict:
        return self._call(self._submit_code(code.strip()))

    def submit_password(self, pw: str) -> dict:
        return self._call(self._submit_password(pw))

    def list_chats(self) -> list:
        return self._call(self._list_chats())

    def set_target(self, peer_id) -> dict:
        return self._call(self._set_target(int(peer_id)))

    def logout(self) -> None:
        self._call(self._logout())

    # ------------------------------------------------------------------ state
    def state(self) -> str:
        if self.auth.get("step") != "ready":
            return "auth" if self.auth.get("step") not in ("boot", "connecting") else "connecting"
        if self.link != "online":
            return "connecting"
        if self._playing:
            return "speaking"
        if self._recording:
            return "recording"
        if self._sending:
            return "sending"
        if time.time() < self._waiting_until:
            return "waiting"
        return "idle" if self._block is None else "standby"

    def _set_auth(self, step: str, **extra) -> None:
        self.auth = {"step": step, **extra}
        self._emit({"type": "auth", "auth": self.auth})

    def _set_link(self, link: str) -> None:
        if link != self.link:
            self.link = link
            self._emit({"type": "link", "link": link})

    def _toast(self, text: str, kind: str = "info") -> None:
        self._emit({"type": "toast", "text": text, "kind": kind})

    def _add_feed(self, item: dict) -> dict:
        item.setdefault("id", uuid.uuid4().hex[:12])
        item.setdefault("ts", time.time())
        self.feed.append(item)
        self._emit({"type": "feed", "item": self._public(item)})
        return item

    @staticmethod
    def _public(item: dict) -> dict:
        out = {k: v for k, v in item.items() if k != "file" and not k.startswith("_")}
        out["replay"] = item.get("kind") == "voice" and bool(item.get("file"))
        out["has_full"] = item.get("kind") == "image" and bool(item.get("file"))
        return out

    def _update_feed(self, item_id: str, **changes) -> None:
        for item in self.feed:
            if item["id"] == item_id:
                item.update(changes)
        self._emit({"type": "feed_update", "id": item_id, "changes": changes})

    def _ticker(self) -> None:
        """Pushes levels (~15 fps) and state changes to the UI; checks pause rules."""
        n = 0
        while not self._stop.is_set():
            n += 1
            if n % 30 == 0:  # every ~2 s
                if self.cfg.get("pause_on_lock", True):
                    self._locked = screen_locked()
                mins = int(self.cfg.get("auto_sleep_minutes") or 0)
                busy = self._recording or self._playing or self._sending
                if mins and not busy and not self._idle_sleep and time.time() - self._last_activity > mins * 60:
                    self._idle_sleep = True
                    self._toast(f"No activity for {mins} min - wake word paused. Press TALK or resume to wake.")
                until = float(self.cfg.get("pause_until") or 0)
                if until and until <= time.time():
                    self.cfg["pause_until"] = 0
                    self._settings_changed()
            block = self.block_reason()
            ev = {"type": "tick", "in": round(self._in_level, 3), "out": round(self._out_level, 3)}
            if block != self._block:
                self._block = block
                ev["block"] = block
                ev["block_changed"] = True
                if self.on_block:
                    try:
                        self.on_block()
                    except Exception:
                        pass
            st = self.state()
            if st != self._last_state:
                self._last_state = st
                ev["state"] = st
                ev["stats"] = self.stats
            if self._recording:
                ev["rec"] = round(time.time() - self._record_started, 1)
                ev["rec_max"] = self.cfg.get("max_record_seconds", 20)
                ev["followup"] = self._followup
            if st == "waiting":
                ev["wait"] = round(time.time() - getattr(self, "_sent_at", time.time()), 1)
                remote = getattr(self, "_remote", None)
                ev["remote"] = remote[0] if remote and time.time() - remote[1] < 7 else None
            self._emit(ev)
            self._out_level *= 0.8
            time.sleep(1 / 15)

    # --------------------------------------------------------------- telegram
    def _loop_thread(self) -> None:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.create_task(self._boot())
        self.loop.run_forever()

    async def _boot(self) -> None:
        from telethon import TelegramClient
        self.error = ""
        if not self.cfg.get("api_id") or not self.cfg.get("api_hash"):
            self._set_auth("keys")
            return
        self._set_auth("connecting")
        self._set_link("connecting")
        try:
            if self.client is None:
                conn, proxy = self._proxy()
                extra = {"proxy": proxy} if proxy else {}
                if conn:
                    extra["connection"] = conn
                self.client = TelegramClient(S.SESSION_PATH, int(self.cfg["api_id"]), self.cfg["api_hash"],
                                             device_model="Instinct Desktop", app_version=S.APP_VERSION,
                                             **extra)
            if not self.client.is_connected():
                await self.client.connect()
            self._set_link("online")
            if not await self.client.is_user_authorized():
                self._set_auth("choose")
                return
            await self._after_login()
        except Exception as exc:
            log.exception("boot failed")
            self._set_link("offline")
            self.error = str(exc)
            self._set_auth("error", message=str(exc))
            await asyncio.sleep(8)
            if not self._stop.is_set():
                self.loop.create_task(self._boot())

    async def _after_login(self) -> None:
        me = await self.client.get_me()
        self.account = {"name": " ".join(filter(None, [me.first_name, me.last_name])) or me.username or str(me.id),
                        "username": me.username or ""}
        self._emit({"type": "account", "account": self.account})
        if self.cfg.get("target"):
            try:
                self.entity = await self.client.get_entity(self.cfg["target"])
            except Exception:
                self.entity = None
        if self.entity is None:
            self._set_auth("chat", chats=await self._list_chats())
            return
        await self._ready()

    async def _ready(self) -> None:
        from telethon import utils
        self.target_id = utils.get_peer_id(self.entity)
        if not self._handlers_on:
            self._register_handlers()
            self._handlers_on = True
        if not getattr(self, "_watch_on", False):
            self._watch_on = True
            self.loop.create_task(self._link_watch())
        self.loop.create_task(self._hold_dc())
        self._set_auth("ready")
        self._emit({"type": "target", "target": {"name": self.cfg.get("target_name"),
                                                 "ref": str(self.cfg.get("target") or "")}})
        if not self._audio_started:
            self._audio_started = True
            threading.Thread(target=self._audio_thread, name="mic", daemon=True).start()
            threading.Thread(target=self._sender_thread, name="sender", daemon=True).start()
            threading.Thread(target=self._player_thread, name="player", daemon=True).start()

    async def _link_watch(self) -> None:
        while not self._stop.is_set():
            client = self.client
            if client is None or self.auth.get("step") != "ready":
                await asyncio.sleep(3)
                continue
            ok = client.is_connected()
            self._set_link("online" if ok else "connecting")
            if not ok:
                try:
                    await client.connect()
                except Exception:
                    pass
            await asyncio.sleep(3)

    async def _qr_flow(self) -> None:
        from telethon.errors import SessionPasswordNeededError
        try:
            self._qr = await self.client.qr_login()
            while self.auth.get("step") in ("choose", "qr"):
                self._set_auth("qr", qr=qr_data_uri(self._qr.url), expires=60)
                try:
                    await self._qr.wait(timeout=60)
                    await self._after_login()
                    return
                except asyncio.TimeoutError:
                    await self._qr.recreate()
                except SessionPasswordNeededError:
                    self._set_auth("password", hint="")
                    return
        except Exception as exc:
            log.exception("qr login")
            self._set_auth("choose", message=f"QR login failed: {exc}")

    async def _send_code(self, phone: str) -> dict:
        try:
            sent = await self.client.send_code_request(phone)
            self._phone = phone
            kind = type(sent.type).__name__.replace("SentCodeType", "")
            where = {"App": "in your Telegram app (chat named \"Telegram\")",
                     "Sms": "by SMS"}.get(kind, f"via {kind}")
            self._set_auth("code", where=where)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    async def _submit_code(self, code: str) -> dict:
        from telethon.errors import SessionPasswordNeededError
        try:
            await self.client.sign_in(self._phone, code)
        except SessionPasswordNeededError:
            self._set_auth("password", hint="")
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        await self._after_login()
        return {"ok": True}

    async def _submit_password(self, pw: str) -> dict:
        try:
            await self.client.sign_in(password=pw)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        await self._after_login()
        return {"ok": True}

    async def _list_chats(self) -> list:
        from telethon import utils
        out = []
        async for d in self.client.iter_dialogs(limit=60):
            ent = d.entity
            kind = "bot" if getattr(ent, "bot", False) else ("channel" if d.is_channel and not d.is_group
                                                             else "group" if d.is_group else "private")
            out.append({"id": utils.get_peer_id(ent), "name": d.name or "?", "kind": kind,
                        "username": getattr(ent, "username", None) or ""})
        out.sort(key=lambda c: (0 if "instinct" in c["name"].lower() or "instinct" in c["username"].lower()
                                else 1 if c["kind"] == "bot" else 2))
        return out

    async def _set_target(self, peer_id: int) -> dict:
        try:
            ent = await self.client.get_entity(peer_id)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        from telethon import utils
        self.entity = ent
        uname = getattr(ent, "username", None)
        self.cfg["target"] = f"@{uname}" if uname else peer_id
        self.cfg["target_name"] = utils.get_display_name(ent)
        self.cfg.save()
        await self._ready()
        return {"ok": True}

    async def _logout(self) -> None:
        try:
            await self.client.log_out()
        except Exception:
            pass
        self.client = None
        self.entity = None
        self.account = None
        self.cfg["target"] = ""
        self.cfg["target_name"] = ""
        self.cfg.save()
        await self._boot()

    def _register_handlers(self) -> None:
        from telethon import events

        @self.client.on(events.NewMessage())
        async def _on_message(event):  # noqa: ANN001
            try:
                if self.target_id is None or event.chat_id != self.target_id:
                    return
                msg = event.message
                if msg.out:
                    if msg.message and not msg.media:  # typed on another device
                        self._add_feed({"dir": "out", "kind": "text", "text": msg.message})
                    return
                if msg.voice or msg.audio or msg.video_note or self._is_audio_doc(msg):
                    self._remember_dc(msg)
                    self.stats["rx"] += 1
                    self._waiting_until = 0
                    self._touch()
                    if msg.document and self._is_wav(msg) and self.cfg.get("autoplay", True):
                        await self._stream_wav(msg)  # starts playing on the first chunk
                        return
                    d = tempfile.mkdtemp(prefix="in_", dir=S.CACHE_DIR)
                    path = await self._fast_download(msg, d)
                    if not path:
                        return
                    pcm = await asyncio.get_running_loop().run_in_executor(None, decode_pcm, path, 48000)
                    dur = round(len(pcm) / 48000, 1) if pcm is not None else 0
                    item = self._add_feed({"dir": "in", "kind": "voice", "dur": dur,
                                           "peaks": peaks(pcm), "file": path,
                                           "text": msg.message or ""})
                    if self.cfg.get("autoplay", True):
                        self._play_q.put(("pcm", pcm, 48000, 1, True) if pcm is not None else (item["file"], True))
                elif msg.photo or msg.sticker or self._is_image_doc(msg):
                    await self._on_image(msg)
                elif msg.media and msg.file:
                    await self._on_file(msg)
                elif msg.message:
                    self.stats["rx"] += 1
                    self._waiting_until = 0
                    self._touch()
                    item = self._add_feed({"dir": "in", "kind": "text", "text": msg.message})
                    if self.cfg.get("read_text_replies"):
                        self.speak(item["id"])
            except Exception:
                log.exception("incoming message")

        @self.client.on(events.UserUpdate())
        async def _on_action(event):  # noqa: ANN001
            """Show what the assistant is doing (typing / recording a voice / uploading)."""
            try:
                if self.target_id is None or event.chat_id != self.target_id:
                    return
                if event.recording or event.audio:
                    act = "recording"
                elif event.uploading:
                    act = "uploading"
                elif event.typing:
                    act = "typing"
                else:
                    act = None
                self._remote = (act, time.time()) if act else None
                self._emit({"type": "remote", "action": act})
            except Exception:
                pass

    # ------------------------------------------------------------------ speed
    def _remember_dc(self, msg) -> None:  # noqa: ANN001
        dc = getattr(msg.document, "dc_id", None) if msg.document else None
        if dc and dc != self.cfg.get("media_dc"):
            self.cfg["media_dc"] = dc
            self.cfg.save()
            if self.loop:
                self.loop.create_task(self._hold_dc(dc))

    async def _hold_dc(self, dc_id: int | None = None) -> None:
        """Keep an authorized connection open to the DC where replies are stored, so the
        first download doesn't pay the ~2 s cross-DC handshake."""
        dc_id = dc_id or self.cfg.get("media_dc")
        try:
            if not dc_id or not self.client or dc_id == self.client.session.dc_id:
                return
            held = getattr(self, "_held_dcs", set())
            if dc_id in held:
                return
            await self.client._borrow_exported_sender(dc_id)  # never returned: stays connected
            held.add(dc_id)
            self._held_dcs = held
            log.info("holding media DC %s", dc_id)
        except Exception:
            log.exception("prewarm DC")

    @staticmethod
    def _is_wav(msg) -> bool:  # noqa: ANN001
        mime = (msg.document.mime_type or "").lower() if msg.document else ""
        name = (msg.file.name or "").lower() if msg.file else ""
        return mime in ("audio/x-wav", "audio/wav", "audio/wave", "audio/vnd.wave") or name.endswith(".wav")

    async def _fast_download(self, msg, folder: str, progress=None) -> str | None:  # noqa: ANN001
        """Documents in 512 KB requests (default is 128 KB) = far fewer round trips."""
        if msg.document:
            name = self._file_meta(msg)["name"]
            path = os.path.join(folder, name)
            await self.client.download_file(msg.document, path, part_size_kb=512, progress_callback=progress)
            return path
        return await msg.download_media(file=folder, progress_callback=progress)

    async def _stream_wav(self, msg) -> None:  # noqa: ANN001
        d = tempfile.mkdtemp(prefix="in_", dir=S.CACHE_DIR)
        path = os.path.join(d, self._file_meta(msg)["name"] or "reply.wav")
        item = self._add_feed({"dir": "in", "kind": "voice", "dur": 0, "peaks": [], "status": "live",
                               "text": msg.message or ""})
        chunks: queue.Queue = queue.Queue()
        self._play_q.put(("stream", chunks, path, True))
        try:
            with open(path, "wb") as fh:
                # small first requests = audio starts after one round trip; bandwidth is far above playback rate
                async for chunk in self.client.iter_download(msg.document, request_size=128 * 1024):
                    fh.write(chunk)
                    chunks.put(bytes(chunk))
        finally:
            chunks.put(None)
        item["file"] = path
        pcm, rate = await asyncio.get_running_loop().run_in_executor(None, self._read_wav, path)
        self._update_feed(item["id"], status="", dur=round(len(pcm) / rate, 1) if rate else 0,
                          peaks=peaks(pcm), replay=True)

    @staticmethod
    def _read_wav(path: str):
        try:
            with wave.open(path, "rb") as wf:
                ch, rate = wf.getnchannels(), wf.getframerate()
                pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
                if ch > 1:
                    pcm = pcm.reshape(-1, ch).mean(axis=1).astype(np.int16)
                return pcm, rate
        except Exception:
            pcm = decode_pcm(path, 48000)
            return (pcm if pcm is not None else np.zeros(0, np.int16)), 48000

    # ------------------------------------------------------------------ media
    @staticmethod
    def _is_image_doc(msg) -> bool:  # noqa: ANN001
        doc = msg.document
        return bool(doc and (doc.mime_type or "").lower().startswith("image/"))

    @staticmethod
    def _file_meta(msg) -> dict:  # noqa: ANN001
        f = msg.file
        name = (f.name if f else None) or ""
        if not name:
            ext = (f.ext if f else "") or ""
            name = f"{'photo' if msg.photo else 'file'}_{msg.id}{ext}"
        return {"name": name, "size": int(getattr(f, "size", 0) or 0), "mime": (getattr(f, "mime_type", "") or "")}

    async def _on_image(self, msg) -> None:  # noqa: ANN001
        self.stats["rx"] += 1
        self._waiting_until = 0
        self._touch()
        meta = self._file_meta(msg)
        item = {"dir": "in", "kind": "image", "text": msg.message or "", **meta, "_msg": msg}
        if self.cfg.get("show_images", True):
            d = tempfile.mkdtemp(prefix="img_", dir=S.CACHE_DIR)
            path = await msg.download_media(file=os.path.join(d, meta["name"]))
            if path:
                item["file"] = path
                item["thumb"] = await asyncio.get_running_loop().run_in_executor(None, self._thumb, path)
        item = self._add_feed(item)
        if self.cfg.get("auto_save_media"):
            await self._save(item)
        if item.get("text") and self.cfg.get("read_text_replies"):
            self.speak(item["id"])

    async def _on_file(self, msg) -> None:  # noqa: ANN001
        self.stats["rx"] += 1
        self._waiting_until = 0
        self._touch()
        meta = self._file_meta(msg)
        kind = "video" if msg.video or meta["mime"].startswith("video/") else "file"
        item = self._add_feed({"dir": "in", "kind": kind, "text": msg.message or "", **meta, "_msg": msg})
        if self.cfg.get("auto_save_media"):
            await self._save(item)
        if item.get("text") and self.cfg.get("read_text_replies"):
            self.speak(item["id"])

    @staticmethod
    def _thumb(path: str) -> str | None:
        try:
            from io import BytesIO
            from PIL import Image
            with Image.open(path) as im:
                im = im.convert("RGBA") if im.mode in ("P", "LA") else im
                im.thumbnail((720, 720))
                buf = BytesIO()
                fmt = "PNG" if im.mode == "RGBA" else "JPEG"
                (im if fmt == "PNG" else im.convert("RGB")).save(buf, fmt, quality=85)
            return f"data:image/{fmt.lower()};base64," + base64.b64encode(buf.getvalue()).decode()
        except Exception:
            log.exception("thumbnail")
            return None

    def _item(self, item_id: str) -> dict | None:
        return next((i for i in self.feed if i.get("id") == item_id), None)

    async def _save(self, item: dict) -> str:
        """Download (if needed) into the save folder; returns the saved path."""
        if item.get("saved") and os.path.exists(item["saved"]):
            return item["saved"]
        dest_dir = S.save_dir(self.cfg)
        os.makedirs(dest_dir, exist_ok=True)
        base, ext = os.path.splitext(item.get("name") or f"file_{item['id']}")
        dest, n = os.path.join(dest_dir, base + ext), 1
        while os.path.exists(dest):
            n += 1
            dest = os.path.join(dest_dir, f"{base} ({n}){ext}")
        if item.get("file") and os.path.exists(item["file"]):
            shutil.copy2(item["file"], dest)
        elif item.get("_msg") is not None:
            self._update_feed(item["id"], progress=0)

            def prog(done, total):
                self._update_feed(item["id"], progress=round(done * 100 / (total or 1)))
            m = item["_msg"]
            if m.document:
                await self.client.download_file(m.document, dest, part_size_kb=512, progress_callback=prog)
            else:
                dest = await m.download_media(file=dest, progress_callback=prog)
        else:
            raise RuntimeError("File is no longer available")
        item["saved"] = dest
        self._update_feed(item["id"], saved=dest, progress=None)
        return dest

    def save_file(self, item_id: str) -> dict:
        item = self._item(item_id)
        if not item:
            return {"ok": False, "error": "Item not found"}
        try:
            path = self._call(self._save(item), 600)
            return {"ok": True, "path": path}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_file(self, item_id: str, reveal: bool = False) -> dict:
        res = self.save_file(item_id)
        if not res.get("ok"):
            return res
        try:
            if reveal:
                subprocess.Popen(["explorer", "/select,", res["path"]])
            else:
                os.startfile(res["path"])  # noqa: S606 - user clicked "Open"
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        return res

    def image_full(self, item_id: str) -> str | None:
        item = self._item(item_id)
        if not item or not item.get("file"):
            return None
        try:
            with open(item["file"], "rb") as fh:
                data = fh.read()
            mime = item.get("mime") or "image/jpeg"
            if not mime.startswith("image/"):
                mime = "image/jpeg"
            return f"data:{mime};base64," + base64.b64encode(data).decode()
        except Exception:
            return None

    # ------------------------------------------------------------------ text to speech
    def speak(self, item_id: str) -> None:
        item = self._item(item_id)
        if item and item.get("text"):
            threading.Thread(target=self._speak, args=(item["text"],), daemon=True).start()

    def speak_text(self, text: str) -> None:
        if text:
            threading.Thread(target=self._speak, args=(str(text)[:2000],), daemon=True).start()

    def _speak(self, text: str) -> None:
        try:
            d = tempfile.mkdtemp(prefix="tts_", dir=S.CACHE_DIR)
            is_ar = any(AR_START <= c <= AR_END for c in text)
            rate = max(-50, min(50, int(self.cfg.get("tts_rate") or 0)))
            if self.cfg.get("tts_engine", "neural") == "neural":
                import edge_tts
                voice = self.cfg.get("tts_voice_ar" if is_ar else "tts_voice_en") or \
                    ("ar-EG-SalmaNeural" if is_ar else "en-US-AriaNeural")
                out = os.path.join(d, "say.mp3")

                async def go():
                    await edge_tts.Communicate(text, voice, rate=f"{rate:+d}%").save(out)
                asyncio.run(go())
            else:
                out = os.path.join(d, "say.wav")
                txt = os.path.join(d, "say.txt")
                with open(txt, "w", encoding="utf-8") as fh:
                    fh.write(text)
                voice = (self.cfg.get("tts_voice_win") or "").replace("'", "")
                ps = ("Add-Type -AssemblyName System.Speech;"
                      "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                      + (f"$s.SelectVoice('{voice}');" if voice else "")
                      + f"$s.Rate={round(rate / 10)};"
                      f"$s.SetOutputToWaveFile('{out}');"
                      f"$s.Speak([IO.File]::ReadAllText('{txt}',[Text.Encoding]::UTF8));$s.Dispose()")
                subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                               check=True, capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=120)
            if os.path.exists(out):
                self._play_q.put((out, False))
        except Exception as exc:
            log.exception("tts")
            self._toast(f"Read aloud failed: {exc}", "error")

    @staticmethod
    def voices() -> dict:
        win = []
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                "Add-Type -AssemblyName System.Speech;"
                                "(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices()|"
                                "%{$_.VoiceInfo.Name+'|'+$_.VoiceInfo.Culture}"],
                               capture_output=True, text=True, creationflags=CREATE_NO_WINDOW, timeout=20)
            win = [ln.split("|") for ln in r.stdout.splitlines() if "|" in ln]
        except Exception:
            pass
        return {"neural": S.NEURAL_VOICES, "windows": [{"name": n, "lang": c} for n, c in win]}

    @staticmethod
    def _is_audio_doc(msg) -> bool:  # noqa: ANN001
        doc = msg.document
        if not doc:
            return False
        if (doc.mime_type or "").lower().startswith("audio/"):
            return True
        name = (msg.file.name or "").lower() if msg.file else ""
        return name.endswith((".ogg", ".oga", ".opus", ".mp3", ".m4a", ".wav", ".aac", ".flac"))

    # ------------------------------------------------------------------ audio
    def _model(self) -> str:
        name = self.cfg.get("vosk_model") or S.DEFAULTS["vosk_model"]
        for base in (S.BUNDLED_MODELS, S.MODELS_DIR):
            p = os.path.join(base, name)
            if os.path.isdir(p):
                return p
        import urllib.request
        os.makedirs(S.MODELS_DIR, exist_ok=True)
        url = f"https://alphacephei.com/vosk/models/{name}.zip"
        zpath = os.path.join(S.MODELS_DIR, name + ".zip")
        self._toast("Downloading speech model (one time)...")
        with urllib.request.urlopen(url, timeout=60) as resp, open(zpath, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total:
                    self._emit({"type": "download", "pct": round(done * 100 / total)})
        with zipfile.ZipFile(zpath) as zf:
            zf.extractall(S.MODELS_DIR)
        os.remove(zpath)
        return os.path.join(S.MODELS_DIR, name)

    def _chirp(self, up: bool = True) -> None:
        if not self.cfg.get("beep", True):
            return
        try:
            import sounddevice as sd
            sr = 44100
            t = np.linspace(0, 0.16, int(sr * 0.16), False)
            f0, f1 = (660, 1320) if up else (1100, 550)
            freq = f0 + (f1 - f0) * (t / t[-1])
            phase = 2 * np.pi * np.cumsum(freq) / sr
            env = np.minimum(1, t / 0.01) * np.exp(-t * 14)
            vol = max(0, min(100, int(self.cfg.get("chime_volume", 60)))) / 100 * 0.42
            tone = (vol * env * (np.sin(phase) + 0.35 * np.sin(2 * phase))).astype(np.float32)
            sd.play(tone, sr, device=self.cfg.get("output_device"))
            sd.wait()
        except Exception:
            pass

    def _audio_thread(self) -> None:
        try:
            self._model_path = self._model()
        except Exception as exc:
            log.exception("model")
            self._toast(f"Speech model unavailable: {exc}", "error")
            return
        while not self._stop.is_set():
            self._audio_restart.clear()
            try:
                self._listen()
            except Exception as exc:
                log.exception("mic")
                self._toast(f"Microphone error: {exc}", "error")
                self._recording = False
                time.sleep(3)

    def _listen(self) -> None:
        import sounddevice as sd
        import vosk

        vosk.SetLogLevel(-1)
        model = vosk.Model(self._model_path)
        commands = list(S.VOICE_COMMANDS) if self.cfg.get("voice_commands", True) else []
        grammar = build_grammar(self.cfg["wake_words"], os.path.basename(self._model_path), commands)
        try:
            rec = vosk.KaldiRecognizer(model, SAMPLE_RATE, grammar)
        except Exception:
            rec = vosk.KaldiRecognizer(model, SAMPLE_RATE)

        audio_q: queue.Queue = queue.Queue()

        def callback(indata, frames, time_info, status):  # noqa: ANN001
            audio_q.put(bytes(indata))

        stream = None
        mode = "listen"
        buf: list[bytes] = []
        preroll: collections.deque = collections.deque(maxlen=3)
        speech = silence = 0
        was_playing = False

        def open_stream():
            s = sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=BLOCK, dtype="int16", channels=1,
                                  callback=callback, device=self.cfg.get("input_device"))
            s.start()
            return s

        try:
            while not self._stop.is_set() and not self._audio_restart.is_set():
                manual = self._manual.is_set()
                followup = self._followup_pending.is_set()
                listening = self._block is None
                want_mic = listening or mode == "record" or manual or followup or self._playing
                if want_mic and stream is None:
                    stream = open_stream()
                elif not want_mic and stream is not None:
                    stream.stop()
                    stream.close()
                    stream = None
                    self._in_level = 0.0
                    while not audio_q.empty():
                        audio_q.get_nowait()
                if stream is None:
                    time.sleep(0.1)
                    continue

                try:
                    block = audio_q.get(timeout=0.25)
                except queue.Empty:
                    block = None

                if block is not None:
                    smp = np.frombuffer(block, dtype=np.int16).astype(np.float32)
                    rms = float(np.sqrt(np.mean(smp * smp))) if smp.size else 0.0
                    self._in_level = level_of(rms)
                else:
                    rms = 0.0

                if self._playing:  # don't let the speakers trigger us
                    was_playing = True
                    continue
                if was_playing:
                    was_playing = False
                    rec.Reset()
                    preroll.clear()
                    if mode == "listen" and not manual:
                        continue

                if mode == "listen":
                    triggered = False
                    self._followup = False
                    if manual:
                        self._manual.clear()
                        self._followup_pending.clear()
                        triggered = True
                        buf = []
                    elif followup:
                        # conversation mode: reply just finished, listen without the wake word
                        self._followup_pending.clear()
                        triggered = True
                        self._followup = True
                        buf = []
                    elif block is not None and listening:
                        preroll.append(block)
                        final = rec.AcceptWaveform(block)
                        text = json.loads(rec.Result()).get("text", "") if final \
                            else json.loads(rec.PartialResult()).get("partial", "")
                        if final and commands and any(c in _norm(text) for c in commands):
                            rec.Reset()
                            self.pause(None)
                            self._chirp(False)
                            self._toast("Voice command: listening paused. Press WAKE or the hotkey to resume.")
                            continue
                        if text and is_wake_word(text, self.cfg["wake_words"]) \
                                and not any(c in _norm(text) for c in commands):
                            triggered = True
                            buf = list(preroll)
                    if triggered:
                        self._touch()
                        rec.Reset()
                        self._chirp(True)
                        while not audio_q.empty():  # drop the chirp itself
                            audio_q.get_nowait()
                        mode = "record"
                        speech = silence = 0
                        self._record_started = time.time()
                        self._recording = True
                    continue

                # recording
                stop_now = False
                if manual:
                    self._manual.clear()
                    stop_now = True
                if block is not None:
                    buf.append(block)
                    if rms > float(self.cfg.get("silence_rms", 80)):
                        speech += 1
                        silence = 0
                    elif speech:
                        silence += 1
                min_speech = max(1, int(self.cfg["min_speech_seconds"] * SAMPLE_RATE / BLOCK))
                need_sil = max(2, int(self.cfg["silence_seconds"] * SAMPLE_RATE / BLOCK))
                max_frames = max(4, int(self.cfg["max_record_seconds"] * SAMPLE_RATE / BLOCK))
                wait_s = self.cfg.get("follow_up_seconds", 0) if self._followup else self.cfg.get("no_speech_timeout", 6)
                no_speech_timeout = not speech and len(buf) >= int(max(2, float(wait_s or 6)) * SAMPLE_RATE / BLOCK)
                done = stop_now or (speech >= min_speech and silence >= need_sil) \
                    or len(buf) >= max_frames or no_speech_timeout
                if not done:
                    continue
                mode = "listen"
                self._recording = False
                if speech < min_speech and not (stop_now and speech):
                    if not self._followup:
                        self._toast("Didn't catch that - no clear speech.", "warn")
                    self._followup = False
                    continue
                self._followup = False
                threading.Thread(target=self._chirp, args=(False,), daemon=True).start()  # don't delay the send
                pcm = np.frombuffer(b"".join(buf), dtype=np.int16)
                dur = round(len(pcm) / SAMPLE_RATE, 1)
                out_dir = tempfile.mkdtemp(prefix="out_", dir=S.CACHE_DIR)
                wav_path = os.path.join(out_dir, "voice.wav")
                with wave.open(wav_path, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(SAMPLE_RATE)
                    wf.writeframes(pcm.tobytes())
                item = self._add_feed({"dir": "out", "kind": "voice", "dur": dur, "peaks": peaks(pcm),
                                       "status": "sending"})
                self._sending += 1
                self._send_q.put((item["id"], wav_path, dur))
        finally:
            self._recording = False
            if stream is not None:
                stream.stop()
                stream.close()

    def _sender_thread(self) -> None:
        while not self._stop.is_set():
            try:
                item_id, wav_path, dur = self._send_q.get(timeout=0.3)
            except queue.Empty:
                continue
            try:
                ogg = wav_to_ogg(wav_path)
                fut = asyncio.run_coroutine_threadsafe(self._send_voice(ogg or wav_path, dur), self.loop)
                fut.result(timeout=180)
                self.stats["tx"] += 1
                self._waiting_until = time.time() + 90
                self._sent_at = time.time()
                self._remote = None
                self._update_feed(item_id, status="sent")
            except Exception as exc:
                log.exception("send")
                self._update_feed(item_id, status="failed")
                self._toast(f"Send failed: {exc}", "error")
            finally:
                self._sending = max(0, self._sending - 1)
                shutil.rmtree(os.path.dirname(wav_path), ignore_errors=True)

    async def _send_voice(self, path: str, seconds: float) -> None:
        from telethon import types
        if path.lower().endswith(".ogg"):
            attrs = [types.DocumentAttributeAudio(duration=int(max(1, round(seconds))), voice=True)]
            await self.client.send_file(self.entity, path, attributes=attrs, force_document=False)
        else:
            await self.client.send_file(self.entity, path, force_document=True)

    def _wav_stream(self, chunks: queue.Queue):
        """Parse a WAV header from the first downloaded bytes; returns (rate, channels, frame generator)."""
        import struct
        buf = b""
        rate = ch = data_at = data_len = None
        while data_at is None:
            part = chunks.get(timeout=30)
            if part is None:
                break
            buf += part
            if len(buf) < 12 or buf[:4] != b"RIFF" or buf[8:12] != b"WAVE":
                if len(buf) >= 12:
                    raise RuntimeError("not a PCM WAV stream")
                continue
            pos = 12
            while pos + 8 <= len(buf):
                cid, size = buf[pos:pos + 4], struct.unpack("<I", buf[pos + 4:pos + 8])[0]
                if cid == b"fmt " and pos + 8 + 16 <= len(buf):
                    fmt, ch, rate, _br, _ba, bits = struct.unpack("<HHIIHH", buf[pos + 8:pos + 24])
                    if fmt not in (1, 0xFFFE) or bits != 16:
                        raise RuntimeError(f"unsupported WAV format {fmt}/{bits}-bit")
                elif cid == b"data":
                    data_at = pos + 8
                    # stop at the end of the audio: replies carry metadata (e.g. a C2PA chunk) after it
                    data_len = size if 0 < size < 0xFFFFFFF0 else None
                    break
                pos += 8 + size + (size & 1)
        if data_at is None or not rate:
            raise RuntimeError("could not read WAV header")
        frame_bytes = 2 * ch

        def gen():
            rest = buf[data_at:]
            left = data_len  # bytes of audio still to play (None = until the stream ends)
            while True:
                if left is not None and len(rest) > left:
                    rest = rest[:left]
                usable = len(rest) - len(rest) % frame_bytes
                if usable:
                    yield np.frombuffer(rest[:usable], dtype=np.int16).copy()
                    rest = rest[usable:]
                    if left is not None:
                        left -= usable
                if left is not None and left < frame_bytes:
                    while chunks.get(timeout=30) is not None:  # drain the metadata tail
                        pass
                    return
                part = chunks.get(timeout=30)
                if part is None:
                    return
                rest += part
        return rate, ch, gen()

    def _play_frames(self, rate: int, ch: int, blocks) -> bool:
        """Play int16 blocks (interleaved) with volume, level meter and interruption. True = played to the end."""
        import sounddevice as sd
        vol = max(0, min(150, int(self.cfg.get("reply_volume", 100)))) / 100
        dev = self.cfg.get("output_device")
        out_rate = rate
        try:
            out = sd.OutputStream(samplerate=rate, channels=ch, dtype="int16", device=dev)
        except Exception:
            out_rate = 48000  # device refuses this rate: resample
            out = sd.OutputStream(samplerate=out_rate, channels=ch, dtype="int16", device=dev)
        self._skip_play.clear()
        self._playing = True
        piece = max(256, out_rate // 40) * ch  # 25 ms
        try:
            with out:
                for block in blocks:
                    f = block.astype(np.float32)
                    if out_rate != rate and f.size:
                        frames = f.reshape(-1, ch)
                        n = int(len(frames) * out_rate / rate)
                        x = np.linspace(0, len(frames) - 1, n)
                        f = np.stack([np.interp(x, np.arange(len(frames)), frames[:, c]) for c in range(ch)], 1).ravel()
                    if vol != 1:
                        f = f * vol
                    data = np.clip(f, -32768, 32767).astype(np.int16)
                    for i in range(0, len(data), piece):
                        if self._skip_play.is_set() or self._stop.is_set():
                            return False
                        p = data[i:i + piece]
                        pf = p.astype(np.float32)
                        self._out_level = max(self._out_level, level_of(float(np.sqrt(np.mean(pf * pf)))) if pf.size else 0)
                        out.write(p.reshape(-1, ch))
            return True
        finally:
            self._playing = False
            self._out_level = 0.0

    def _player_thread(self) -> None:
        while not self._stop.is_set():
            try:
                job = self._play_q.get(timeout=0.3)
            except queue.Empty:
                continue
            auto = job[-1]
            finished = False
            try:
                if job[0] == "stream":
                    _, chunks, path, _a = job
                    try:
                        stream = self._wav_stream(chunks)
                    except Exception:
                        log.warning("WAV streaming not possible, playing after download", exc_info=True)
                        while chunks.get(timeout=120) is not None:
                            pass
                        stream = None
                    if stream:
                        finished = self._play_frames(*stream)
                    else:
                        pcm = decode_pcm(path, 48000)
                        finished = pcm is not None and self._play_frames(
                            48000, 1, (pcm[i:i + 2400] for i in range(0, len(pcm), 2400)))
                elif job[0] == "pcm":
                    _, pcm, rate, ch, _a = job
                    finished = self._play_frames(rate, ch, (pcm[i:i + rate // 20] for i in range(0, len(pcm), rate // 20)))
                else:
                    pcm = decode_pcm(job[0], 48000)
                    if pcm is None or not pcm.size:
                        self._toast("Could not decode the audio.", "error")
                        continue
                    finished = self._play_frames(48000, 1, (pcm[i:i + 2400] for i in range(0, len(pcm), 2400)))
            except Exception as exc:
                log.exception("playback")
                self._toast(f"Playback error: {exc}", "error")
            self._touch()
            if finished and auto and self._play_q.empty() and int(self.cfg.get("follow_up_seconds") or 0) > 0 \
                    and self.block_reason() is None and not self._manual.is_set():
                self._followup_pending.set()
