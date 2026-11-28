"""`Instinct.exe --uninstall`: remove shortcuts, start-up entry, registry key and files."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys

import settings as S
import shell

MB_YESNO, MB_ICONQUESTION, MB_ICONINFO, IDYES = 0x4, 0x20, 0x40, 6


def run() -> None:
    box = ctypes.windll.user32.MessageBoxW
    if box(None, "Remove Instinct from this PC?", "Uninstall Instinct", MB_YESNO | MB_ICONQUESTION) != IDYES:
        return
    keep_data = box(None, "Also delete your Telegram login and settings?\n\n"
                          "Choose No to keep them for a future reinstall.",
                    "Uninstall Instinct", MB_YESNO | MB_ICONQUESTION) != IDYES

    # Stop other running copies (not this process)
    subprocess.run(["taskkill", "/f", "/im", "Instinct.exe", "/fi", f"PID ne {os.getpid()}"],
                   capture_output=True, creationflags=shell.CREATE_NO_WINDOW)
    S.set_autostart(False)
    for lnk in shell.shortcut_paths().values():
        try:
            os.remove(lnk)
        except FileNotFoundError:
            pass
    shell.unregister_uninstall()
    if not keep_data:
        shutil.rmtree(S.DATA_DIR, ignore_errors=True)

    install_dir = S.APP_DIR if S.FROZEN else None
    box(None, "Instinct was removed.", "Uninstall Instinct", MB_ICONINFO)
    if install_dir and os.path.basename(install_dir).lower() == "instinct":
        # Delete the program folder after this process exits.
        subprocess.Popen(f'cmd /c ping 127.0.0.1 -n 3 >nul & rmdir /s /q "{install_dir}"',
                         creationflags=shell.CREATE_NO_WINDOW, cwd=os.environ.get("TEMP", "C:\\"))
    sys.exit(0)
