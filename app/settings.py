"""Paths, config storage and Windows start-up registration for Instinct."""
from __future__ import annotations

import json
import os
import sys
import threading

APP_NAME = "Instinct"
APP_VERSION = "1.1.0"

FROZEN = getattr(sys, "frozen", False)
# Folder holding the program files (exe + bundled data) or the source folder.
APP_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)
UI_DIR = os.path.join(RES_DIR, "ui")
ASSETS_DIR = os.path.join(RES_DIR, "assets")
BUNDLED_MODELS = os.path.join(RES_DIR, "models")

# Per-user data: config, Telegram session, downloaded models, reply cache.
DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), APP_NAME)
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
SESSION_PATH = os.path.join(DATA_DIR, "instinct")  # Telethon adds .session
MODELS_DIR = os.path.join(DATA_DIR, "models")
# Temp audio lives in %TEMP% (also keeps ffmpeg working under Microsoft Store Python's AppData virtualization).
CACHE_DIR = os.path.join(os.environ.get("TEMP") or DATA_DIR, "instinct-cache")
LOG_PATH = os.path.join(DATA_DIR, "instinct.log")

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

DEFAULTS = {
    "api_id": 0,
    "api_hash": "",
    "target": "",
    "target_name": "",
    "wake_words": ["instinct", "hey instinct", "instinct voice"],
    "vosk_model": "vosk-model-small-en-us-0.15",
    "max_record_seconds": 20,
    "silence_seconds": 1.0,
    "silence_rms": 80,
    "min_speech_seconds": 0.35,
    "beep": True,
    "autoplay": True,
    "input_device": None,
    "output_device": None,
    "mic_enabled": True,
    "start_minimized": False,
    # identity & look
    "assistant_name": "Instinct",
    "accent": "cyan",
    "reduce_motion": False,
    "always_on_top": False,
    # listening behaviour
    "follow_up_seconds": 0,          # after a reply, listen this long without the wake word (0 = off)
    "no_speech_timeout": 6,          # give up a recording if nothing is said for this long
    "voice_commands": True,          # "stop listening" / "go to sleep" pause the wake word
    "pause_until": 0,                # epoch seconds; timed pause
    "auto_sleep_minutes": 0,         # pause after this many idle minutes (0 = never)
    "quiet_hours": False,
    "quiet_start": "00:00",
    "quiet_end": "08:00",
    "pause_on_lock": True,
    # audio
    "chime_volume": 60,
    "reply_volume": 100,
    # shortcuts
    "hotkey_talk": "Ctrl+Shift+Space",
    "hotkey_mute": "Ctrl+Shift+M",
    # text & media from the assistant
    "read_text_replies": False,      # speak incoming text messages
    "tts_engine": "neural",          # neural (Microsoft online voices, good Arabic) | windows (offline)
    "tts_voice_ar": "ar-EG-SalmaNeural",
    "tts_voice_en": "en-US-AriaNeural",
    "tts_voice_win": "",
    "tts_rate": 0,                   # -50..+50 percent
    "show_images": True,
    "auto_save_media": False,        # save every incoming file/image to save_dir
    "save_dir": "",                  # empty = Downloads\<assistant name>
    # connection
    "proxy_type": "none",            # none | socks5 | http | mtproxy
    "proxy_host": "",
    "proxy_port": 0,
    "proxy_user": "",
    "proxy_pass": "",
    "proxy_secret": "",
}

# Keys the UI may change.
UI_KEYS = {"wake_words", "max_record_seconds", "silence_seconds", "silence_rms", "beep",
           "autoplay", "input_device", "output_device", "mic_enabled", "start_minimized",
           "assistant_name", "accent", "reduce_motion", "always_on_top", "follow_up_seconds",
           "no_speech_timeout", "voice_commands", "pause_until", "auto_sleep_minutes", "quiet_hours",
           "quiet_start", "quiet_end", "pause_on_lock", "chime_volume", "reply_volume",
           "hotkey_talk", "hotkey_mute", "proxy_type", "proxy_host", "proxy_port", "proxy_user",
           "proxy_pass", "proxy_secret", "read_text_replies", "tts_engine", "tts_voice_ar", "tts_voice_en",
           "tts_voice_win", "tts_rate", "show_images", "auto_save_media", "save_dir"}

NEURAL_VOICES = {
    "ar": [("ar-EG-SalmaNeural", "Salma · Egyptian (female)"), ("ar-EG-ShakirNeural", "Shakir · Egyptian (male)"),
           ("ar-SA-ZariyahNeural", "Zariyah · Saudi (female)"), ("ar-SA-HamedNeural", "Hamed · Saudi (male)"),
           ("ar-AE-FatimaNeural", "Fatima · Emirati (female)"), ("ar-AE-HamdanNeural", "Hamdan · Emirati (male)")],
    "en": [("en-US-AriaNeural", "Aria · US (female)"), ("en-US-GuyNeural", "Guy · US (male)"),
           ("en-US-JennyNeural", "Jenny · US (female)"), ("en-GB-RyanNeural", "Ryan · UK (male)"),
           ("en-GB-SoniaNeural", "Sonia · UK (female)"), ("en-US-ChristopherNeural", "Christopher · US (male)")],
}


def save_dir(cfg) -> str:
    d = (cfg.get("save_dir") or "").strip()
    if not d:
        d = os.path.join(os.path.expanduser("~"), "Downloads", (cfg.get("assistant_name") or APP_NAME).strip() or APP_NAME)
    return d

PROXY_KEYS = {"proxy_type", "proxy_host", "proxy_port", "proxy_user", "proxy_pass", "proxy_secret"}
VOICE_COMMANDS = ["stop listening", "go to sleep", "pause listening"]


class Config(dict):
    """dict with load/save to the user's data folder."""

    _lock = threading.Lock()

    def __init__(self) -> None:
        super().__init__(DEFAULTS)
        os.makedirs(DATA_DIR, exist_ok=True)
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
                    self.update(json.load(fh))
            except Exception:
                pass

    def save(self) -> None:
        with self._lock:
            tmp = CONFIG_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(dict(self), fh, ensure_ascii=False, indent=2)
            os.replace(tmp, CONFIG_PATH)

    def public(self) -> dict:
        return {k: self.get(k) for k in UI_KEYS}


def launch_command(background: bool = True) -> str:
    if FROZEN:
        cmd = f'"{sys.executable}"'
    else:
        pyw = sys.executable.replace("python.exe", "pythonw.exe")
        cmd = f'"{pyw}" "{os.path.join(APP_DIR, "main.py")}"'
    return cmd + (" --background" if background else "")


def autostart_enabled() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except Exception:
        return False


def set_autostart(enabled: bool) -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, launch_command(True))
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def import_legacy(src_dir: str) -> list[str]:
    """Copy config + session from the old instinct-voice folder if we have none yet."""
    import shutil
    done = []
    os.makedirs(DATA_DIR, exist_ok=True)
    src_cfg = os.path.join(src_dir, "config.json")
    src_ses = os.path.join(src_dir, "instinct_voice.session")
    if os.path.exists(src_cfg):
        cfg = Config()
        with open(src_cfg, "r", encoding="utf-8") as fh:
            old = json.load(fh)
        for key in ("api_id", "api_hash", "target", "target_name", "silence_rms"):
            if old.get(key):
                cfg[key] = old[key]
        cfg.save()
        done.append("config")
    if os.path.exists(src_ses) and not os.path.exists(SESSION_PATH + ".session"):
        shutil.copy2(src_ses, SESSION_PATH + ".session")
        done.append("session")
    src_models = os.path.join(src_dir, "models")
    if os.path.isdir(src_models):
        for name in os.listdir(src_models):
            dst = os.path.join(MODELS_DIR, name)
            if os.path.isdir(os.path.join(src_models, name)) and not os.path.exists(dst):
                shutil.copytree(os.path.join(src_models, name), dst)
                done.append(f"model {name}")
    return done
