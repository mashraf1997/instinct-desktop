"""Instinct desktop app: window + tray + global hotkey around the voice engine."""
from __future__ import annotations

import ctypes
import json
import logging
import os
import queue
import sys
import threading
import time
import webbrowser
from ctypes import wintypes

import settings as S

os.makedirs(S.DATA_DIR, exist_ok=True)
logging.basicConfig(filename=S.LOG_PATH, level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("instinct")

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

MUTEX_NAME = "Local\\InstinctVoiceAssistant.Mutex"
SHOW_EVENT = "Local\\InstinctVoiceAssistant.Show"


# ----------------------------------------------------------------------------
# single instance
# ----------------------------------------------------------------------------
def claim_single_instance() -> bool:
    kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        ev = kernel32.OpenEventW(0x0002, False, SHOW_EVENT)  # EVENT_MODIFY_STATE
        if ev:
            kernel32.SetEvent(ev)
            kernel32.CloseHandle(ev)
        return False
    return True


def watch_show_requests(on_show) -> None:
    ev = kernel32.CreateEventW(None, False, False, SHOW_EVENT)

    def run():
        while True:
            if kernel32.WaitForSingleObject(ev, 0xFFFFFFFF) == 0:
                on_show()
    threading.Thread(target=run, name="show-watch", daemon=True).start()


# ----------------------------------------------------------------------------
# global hotkey (Ctrl+Alt+Space)
# ----------------------------------------------------------------------------
MODS = {"ctrl": 0x2, "control": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8}
NAMED_KEYS = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "backspace": 0x08,
              "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
              "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "pause": 0x13,
              "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, ";": 0xBA, "'": 0xDE, ",": 0xBC,
              ".": 0xBE, "/": 0xBF, "\\": 0xDC}


def parse_hotkey(text: str):
    """'Ctrl+Shift+Space' -> (mods, vk) or None."""
    parts = [p.strip().lower() for p in str(text or "").split("+") if p.strip()]
    if len(parts) < 2:
        return None
    mods = 0
    for p in parts[:-1]:
        if p not in MODS:
            return None
        mods |= MODS[p]
    key = parts[-1]
    if len(key) == 1 and key.isalnum():
        vk = ord(key.upper())
    elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x6F + int(key[1:])
    else:
        vk = NAMED_KEYS.get(key)
    return (mods, vk) if vk and mods else None


class Hotkeys:
    """Global hotkeys on their own message-loop thread; re-registered on settings change."""
    WM_HOTKEY, WM_REBIND = 0x0312, 0x8001

    def __init__(self, actions: dict, on_status) -> None:
        self.actions = actions          # id -> (config key, callback)
        self.on_status = on_status
        self.tid = None
        self.cfg = None
        threading.Thread(target=self._run, name="hotkeys", daemon=True).start()

    def rebind(self) -> None:
        if self.tid:
            user32.PostThreadMessageW(self.tid, self.WM_REBIND, 0, 0)

    def _bind(self) -> None:
        status = {}
        for hid, (key, _cb) in self.actions.items():
            user32.UnregisterHotKey(None, hid)
            combo = self.cfg.get(key) or ""
            parsed = parse_hotkey(combo)
            if not combo:
                status[key] = {"combo": "", "ok": True}
            elif not parsed:
                status[key] = {"combo": combo, "ok": False, "error": "invalid"}
            elif user32.RegisterHotKey(None, hid, parsed[0] | 0x4000, parsed[1]):
                status[key] = {"combo": combo, "ok": True}
            else:
                status[key] = {"combo": combo, "ok": False, "error": "taken"}
                log.warning("hotkey %s is taken by another app", combo)
        self.on_status(status)

    def _run(self) -> None:
        self.tid = kernel32.GetCurrentThreadId()
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # create the queue
        while self.cfg is None:
            time.sleep(0.05)
        self._bind()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == self.WM_HOTKEY and msg.wParam in self.actions:
                try:
                    self.actions[msg.wParam][1]()
                except Exception:
                    log.exception("hotkey")
            elif msg.message == self.WM_REBIND:
                self._bind()


# ----------------------------------------------------------------------------
# UI event pump: batches engine events into one evaluate_js call
# ----------------------------------------------------------------------------
class Bridge:
    def __init__(self) -> None:
        self.window = None
        self.ready = False
        self.q: queue.Queue = queue.Queue()
        threading.Thread(target=self._pump, name="ui-pump", daemon=True).start()

    def emit(self, ev: dict) -> None:
        if self.ready:
            self.q.put(ev)

    def _pump(self) -> None:
        while True:
            batch = [self.q.get()]
            time.sleep(0.03)
            while not self.q.empty() and len(batch) < 200:
                batch.append(self.q.get_nowait())
            # collapse ticks: only the newest matters unless it carries a state change
            ticks = [e for e in batch if e.get("type") == "tick"]
            keep = [e for e in batch if e.get("type") != "tick" or "state" in e]
            if ticks and ticks[-1] not in keep:
                keep.append(ticks[-1])
            if not self.window:
                continue
            try:
                self.window.evaluate_js("window.__onEngine && window.__onEngine(%s)"
                                        % json.dumps(keep, ensure_ascii=False))
            except Exception:
                pass


# ----------------------------------------------------------------------------
# JS API (methods callable from the page)
# ----------------------------------------------------------------------------
class Api:
    def __init__(self, app: "App") -> None:
        self._app = app

    def hello(self):
        self._app.bridge.ready = True
        return self._app.engine.snapshot()

    def ptt(self):
        self._app.engine.ptt()

    def replay(self, item_id):
        self._app.engine.replay(item_id)

    def update_settings(self, changes):
        result = self._app.engine.update_settings(changes)
        self._app.apply_settings(changes or {})
        return result

    def pause(self, minutes=None):
        self._app.engine.pause(minutes)
        self._app.refresh_tray()

    def resume(self):
        self._app.engine.resume()
        self._app.refresh_tray()

    def check_words(self, words):
        return self._app.engine.check_words(words)

    def test_connection(self):
        return self._app.engine.test_connection()

    def send_test(self):
        return self._app.engine.send_test()

    def save_file(self, item_id):
        return self._app.engine.save_file(item_id)

    def open_file(self, item_id, reveal=False):
        return self._app.engine.open_file(item_id, bool(reveal))

    def image_full(self, item_id):
        return self._app.engine.image_full(item_id)

    def speak(self, item_id):
        self._app.engine.speak(item_id)

    def speak_text(self, text):
        self._app.engine.speak_text(text)

    def stop_speaking(self):
        self._app.engine.stop_speaking()

    def voices(self):
        return self._app.engine.voices()

    def open_save_dir(self):
        d = S.save_dir(self._app.cfg)
        os.makedirs(d, exist_ok=True)
        os.startfile(d)

    def pick_folder(self):
        import webview
        res = self._app.window.create_file_dialog(webview.FOLDER_DIALOG, directory=S.save_dir(self._app.cfg))
        return res[0] if res else None

    def get_keys(self):
        return {"api_id": self._app.cfg.get("api_id"), "has_hash": bool(self._app.cfg.get("api_hash"))}

    def devices(self):
        return self._app.engine.devices()

    def get_autostart(self):
        return S.autostart_enabled()

    def set_autostart(self, enabled):
        ok = S.set_autostart(bool(enabled))
        self._app.refresh_tray()
        return ok

    def set_keys(self, api_id, api_hash):
        self._app.engine.set_keys(api_id, api_hash)

    def login_qr(self):
        self._app.engine.login_qr()

    def send_code(self, phone):
        return self._app.engine.send_code(phone)

    def submit_code(self, code):
        return self._app.engine.submit_code(code)

    def submit_password(self, pw):
        return self._app.engine.submit_password(pw)

    def list_chats(self):
        return self._app.engine.list_chats()

    def set_target(self, peer_id):
        return self._app.engine.set_target(peer_id)

    def logout(self):
        self._app.engine.logout()

    def open_url(self, url):
        if str(url).startswith("https://"):
            webbrowser.open(url)

    def win_minimize(self):
        self._app.window.minimize()

    def win_hide(self):
        self._app.hide()

    def win_toggle_max(self):
        app = self._app
        if app.fullscreen:
            self.win_fullscreen()
            return
        if app.maximized:
            app.window.restore()
        else:
            app.window.maximize()
        app.maximized = not app.maximized
        app.bridge.emit({"type": "window", "maximized": app.maximized, "fullscreen": False})

    def win_fullscreen(self):
        app = self._app
        app.window.toggle_fullscreen()
        app.fullscreen = not app.fullscreen
        app.bridge.emit({"type": "window", "maximized": app.maximized, "fullscreen": app.fullscreen})


# ----------------------------------------------------------------------------
# tray
# ----------------------------------------------------------------------------
def tray_image():
    from PIL import Image, ImageDraw, ImageFilter
    path = os.path.join(S.ASSETS_DIR, "icon.png")
    if os.path.exists(path):
        return Image.open(path)
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((4, 4, 60, 60), outline=(62, 224, 255, 255), width=4)
    d.ellipse((22, 22, 42, 42), fill=(62, 224, 255, 255))
    return img.filter(ImageFilter.SMOOTH)


class App:
    def __init__(self, background: bool) -> None:
        import engine as E
        self.cfg = S.Config()
        self.bridge = Bridge()
        self.engine = E.Engine(self.cfg, self.bridge.emit)
        self.window = None
        self.tray = None
        self.quitting = False
        self.maximized = False
        self.fullscreen = False
        self.start_hidden = background or bool(self.cfg.get("start_minimized"))
        self.hotkeys = None

    @property
    def name(self) -> str:
        return (self.cfg.get("assistant_name") or "Instinct").strip() or "Instinct"

    def apply_settings(self, changes: dict) -> None:
        if "assistant_name" in changes:
            try:
                self.window.set_title(self.name)
                if self.tray:
                    self.tray.title = f"{self.name} - voice assistant"
            except Exception:
                pass
        if "always_on_top" in changes and self.window:
            try:
                self.window.on_top = bool(self.cfg.get("always_on_top"))
            except Exception:
                log.exception("on_top")
        if {"hotkey_talk", "hotkey_mute"} & set(changes) and self.hotkeys:
            self.hotkeys.rebind()
        self.refresh_tray()

    # window ------------------------------------------------------------------
    def show(self) -> None:
        if not self.window:
            return
        try:
            self.window.show()
            self.window.restore()
            hwnd = user32.FindWindowW(None, self.name)
            if hwnd:
                user32.SetForegroundWindow(hwnd)
        except Exception:
            log.exception("show")

    def hide(self) -> None:
        if self.window:
            self.window.hide()
            if not self.cfg.get("_hint_shown"):
                self.cfg["_hint_shown"] = True
                self.cfg.save()
                self.notify(f"{self.name} is still listening in the tray. Right-click the icon to quit.")

    def notify(self, text: str) -> None:
        try:
            if self.tray:
                self.tray.notify(text, self.name)
        except Exception:
            pass

    def on_closing(self):
        if self.quitting:
            return True
        threading.Thread(target=self.hide, daemon=True).start()
        return False

    def quit(self) -> None:
        self.quitting = True
        try:
            self.engine.stop()
        finally:
            if self.tray:
                self.tray.stop()
            if self.window:
                self.window.destroy()

    # tray ----------------------------------------------------------------------
    def build_tray(self) -> None:
        import pystray
        from pystray import Menu, MenuItem as Item

        def toggle_autostart(_i, _it):
            S.set_autostart(not S.autostart_enabled())
            self.refresh_tray()

        def pause(minutes):
            def act(_i, _it):
                self.engine.pause(minutes)
                self.refresh_tray()
            return act

        def resume(_i, _it):
            self.engine.resume()
            self.refresh_tray()

        listening = lambda _: self.engine.block_reason() is None  # noqa: E731
        menu = Menu(
            Item(lambda _: f"Open {self.name}", lambda: self.show(), default=True),
            Item("Talk now", lambda: self.engine.ptt()),
            Menu.SEPARATOR,
            Item(lambda _: "Listening for wake word" if listening(_) else
                 f"Not listening - {(self.engine.block_reason() or {}).get('text', '')}", lambda: None, enabled=False),
            Item("Resume listening", resume, visible=lambda _: not listening(_)),
            Item("Pause listening", Menu(
                Item("For 15 minutes", pause(15)),
                Item("For 1 hour", pause(60)),
                Item("For 8 hours", pause(480)),
                Item("Until I resume", pause(None)),
            ), visible=listening),
            Menu.SEPARATOR,
            Item("Start with Windows", toggle_autostart, checked=lambda _: S.autostart_enabled()),
            Menu.SEPARATOR,
            Item(lambda _: f"Quit {self.name}", lambda: self.quit()),
        )
        self.tray = pystray.Icon("Instinct", tray_image(), f"{self.name} - voice assistant", menu)
        self.tray.run_detached()

    def refresh_tray(self) -> None:
        try:
            if self.tray:
                self.tray.update_menu()
        except Exception:
            pass

    # run ---------------------------------------------------------------------
    def run(self) -> None:
        import webview

        api = Api(self)
        self.window = webview.create_window(
            self.name, url=os.path.join(S.UI_DIR, "index.html"), js_api=api,
            width=1240, height=780, min_size=(980, 640), frameless=True, easy_drag=False,
            background_color="#03060c", hidden=self.start_hidden,
            on_top=bool(self.cfg.get("always_on_top")))
        self.bridge.window = self.window
        self.window.events.closing += self.on_closing

        def started():
            self.build_tray()
            self.engine.start()
            watch_show_requests(self.show)

            def hk_status(status: dict) -> None:
                self.engine.hotkeys = status
                self.bridge.emit({"type": "hotkeys", "hotkeys": status})

            def toggle_listen() -> None:
                self.engine.toggle_mic()
                self.refresh_tray()
                blocked = self.engine.block_reason()
                self.notify("Listening paused" if blocked else "Listening resumed")
            self.hotkeys = Hotkeys({1: ("hotkey_talk", self.engine.ptt), 2: ("hotkey_mute", toggle_listen)}, hk_status)
            self.hotkeys.cfg = self.cfg
            self.engine.on_block = self.refresh_tray
            if self.start_hidden:
                self.notify(f"{self.name} is running in the background.")

        webview.start(started, gui="edgechromium", debug=False,
                      storage_path=os.path.join(S.DATA_DIR, "webview"))


def main() -> None:
    args = sys.argv[1:]
    if "--import-from" in args:
        src = args[args.index("--import-from") + 1]
        log.info("imported from %s: %s", src, S.import_legacy(src))
        return
    if "--uninstall" in args:
        import uninstall
        uninstall.run()
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Instinct.VoiceAssistant")
    except Exception:
        pass
    if not claim_single_instance():
        return
    App(background="--background" in args).run()


if __name__ == "__main__":
    main()
