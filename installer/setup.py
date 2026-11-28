"""InstinctSetup.exe — per-user installer (no admin needed).

Extracts the bundled app.zip to %LOCALAPPDATA%\\Programs\\Instinct, creates shortcuts,
registers an uninstall entry and optionally enables start with Windows.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import zipfile
from tkinter import ttk

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import shell  # noqa: E402

VERSION = "1.1.0"
RES = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
PAYLOAD = os.path.join(RES, "app.zip")
ICON = os.path.join(RES, "icon.ico")

BG, PANEL, LINE, TEXT, DIM, ACC = "#04070d", "#0a1628", "#1b3550", "#d7ecff", "#6f8aa6", "#3ee0ff"


class Setup(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        try:
            import pyi_splash  # loading splash shown while the exe unpacks
            pyi_splash.close()
        except Exception:
            pass
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.title("Install Instinct")
        self.configure(bg=BG)
        self.resizable(False, False)
        if os.path.exists(ICON):
            self.iconbitmap(ICON)
        w, h = 560, 430
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth() - w) // 2}+{(self.winfo_screenheight() - h) // 2}")

        self.dir = shell.default_install_dir()
        self.v_desktop = tk.BooleanVar(value=True)
        self.v_startup = tk.BooleanVar(value=True)
        self.v_launch = tk.BooleanVar(value=True)

        self.canvas = tk.Canvas(self, width=w, height=120, bg=BG, highlightthickness=0)
        self.canvas.pack(fill="x")
        self._t = 0.0
        self._draw_header()

        body = tk.Frame(self, bg=BG, padx=34)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="Voice assistant for your desktop", fg=DIM, bg=BG,
                 font=("Bahnschrift", 11)).pack(anchor="w")
        tk.Label(body, text=f"Install location:  {self.dir}", fg=DIM, bg=BG,
                 font=("Cascadia Mono", 8)).pack(anchor="w", pady=(4, 14))

        for text, var in (("Create desktop shortcut", self.v_desktop),
                          ("Start Instinct with Windows (runs in the tray)", self.v_startup),
                          ("Launch Instinct when setup finishes", self.v_launch)):
            tk.Checkbutton(body, text=text, variable=var, bg=BG, fg=TEXT, selectcolor=PANEL,
                           activebackground=BG, activeforeground=TEXT, font=("Bahnschrift", 11),
                           highlightthickness=0, bd=0).pack(anchor="w", pady=3)

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("I.Horizontal.TProgressbar", troughcolor=PANEL, background=ACC,
                        bordercolor=LINE, lightcolor=ACC, darkcolor=ACC, thickness=6)
        self.bar = ttk.Progressbar(body, style="I.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(fill="x", pady=(22, 6))
        self.status = tk.Label(body, text="Ready to install.", fg=DIM, bg=BG, font=("Bahnschrift", 10))
        self.status.pack(anchor="w")

        foot = tk.Frame(self, bg=BG, padx=34, pady=18)
        foot.pack(fill="x", side="bottom")
        self.btn = tk.Button(foot, text="INSTALL", command=self.start, bg=ACC, fg="#021018",
                             activebackground="#7cf0ff", activeforeground="#021018", bd=0,
                             font=("Bahnschrift SemiBold", 12), padx=28, pady=8, cursor="hand2")
        self.btn.pack(side="right")
        tk.Button(foot, text="Cancel", command=self.destroy, bg=BG, fg=DIM, activebackground=BG,
                  activeforeground=TEXT, bd=0, font=("Bahnschrift", 11), cursor="hand2").pack(side="right", padx=14)
        self.after(30, self._animate)

    # header animation --------------------------------------------------------
    def _draw_header(self) -> None:
        import math
        c = self.canvas
        c.delete("all")
        cx, cy = 74, 62
        for i in range(12):
            a0 = i * 30 + self._t * 40
            c.create_arc(cx - 40, cy - 40, cx + 40, cy + 40, start=a0, extent=20, style="arc",
                         outline=ACC, width=4)
        c.create_oval(cx - 26, cy - 26, cx + 26, cy + 26, outline=ACC, width=2)
        r = 12 + 2 * math.sin(self._t * 3)
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#bff6ff", outline=ACC, width=3)
        c.create_text(140, 50, text="INSTINCT", anchor="w", fill=TEXT, font=("Bahnschrift SemiBold", 26))
        c.create_text(142, 82, text=f"SETUP  ·  v{VERSION}", anchor="w", fill=DIM, font=("Cascadia Mono", 9))
        c.create_line(0, 119, 560, 119, fill=LINE)

    def _animate(self) -> None:
        self._t += 0.03
        self._draw_header()
        self.after(30, self._animate)

    # install -------------------------------------------------------------------
    def say(self, text: str, pct: float | None = None) -> None:
        self.after(0, lambda: (self.status.config(text=text), pct is not None and self.bar.config(value=pct)))

    def start(self) -> None:
        self.btn.config(state="disabled", text="INSTALLING…")
        threading.Thread(target=self._install, daemon=True).start()

    def _install(self) -> None:
        try:
            self.say("Closing running Instinct…", 2)
            shell.kill_running()
            time.sleep(0.8)
            if os.path.isdir(self.dir):
                self.say("Removing previous version…", 5)
                shutil.rmtree(self.dir, ignore_errors=True)
            os.makedirs(self.dir, exist_ok=True)
            with zipfile.ZipFile(PAYLOAD) as zf:
                names = zf.infolist()
                total = sum(i.file_size for i in names) or 1
                done = 0
                for info in names:
                    zf.extract(info, self.dir)
                    done += info.file_size
                    if info.file_size > 200_000 or done == total:
                        self.say(f"Installing files…  {done * 100 // total}%", 5 + 80 * done / total)
            exe = os.path.join(self.dir, "Instinct.exe")
            self.say("Creating shortcuts…", 88)
            paths = shell.shortcut_paths()
            shell.make_shortcut(paths["start"], exe, self.dir, exe)
            if self.v_desktop.get():
                shell.make_shortcut(paths["desktop"], exe, self.dir, exe)
            self.say("Registering…", 94)
            size_kb = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(self.dir) for f in fs) // 1024
            shell.register_uninstall(self.dir, VERSION, size_kb)
            self._set_startup(exe, self.v_startup.get())
            self.say("Instinct is installed.", 100)
            self.after(0, self._finish, exe)
        except Exception as exc:
            self.say(f"Install failed: {exc}", 0)
            try:
                with open(os.path.join(os.environ.get("TEMP", "."), "instinct-setup.log"), "a", encoding="utf-8") as fh:
                    fh.write(f"{time.ctime()} install failed: {exc!r}\n")
            except Exception:
                pass
            if self.btn:
                self.after(0, lambda: self.btn.config(state="normal", text="RETRY"))

    @staticmethod
    def _set_startup(exe: str, enabled: bool) -> None:
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            if enabled:
                winreg.SetValueEx(k, "Instinct", 0, winreg.REG_SZ, f'"{exe}" --background')
            else:
                try:
                    winreg.DeleteValue(k, "Instinct")
                except FileNotFoundError:
                    pass

    def _finish(self, exe: str) -> None:
        if self.v_launch.get():
            subprocess.Popen([exe], cwd=self.dir, creationflags=0x00000008)  # DETACHED_PROCESS
            self.after(600, self.destroy)
        else:
            self.btn.config(state="normal", text="FINISH", command=self.destroy)


def silent_install() -> None:
    """InstinctSetup.exe --silent : install with defaults (desktop shortcut, start with Windows, launch)."""
    try:
        import pyi_splash
        pyi_splash.close()
    except Exception:
        pass
    app = Setup.__new__(Setup)
    app.dir = shell.default_install_dir()
    app.say = lambda *a, **k: None

    class V:
        def __init__(self, v): self.v = v
        def get(self): return self.v
    app.v_desktop, app.v_startup, app.v_launch = V(True), V(True), V(True)
    app.after = lambda _ms, fn, *a: fn(*a)
    app.btn = None
    app.destroy = lambda: None
    app._install()


if __name__ == "__main__":
    if "--silent" in sys.argv:
        silent_install()
    else:
        Setup().mainloop()
