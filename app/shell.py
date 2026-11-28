"""Windows shell helpers shared by the app, the installer and the uninstaller."""
from __future__ import annotations

import ctypes
import os
import subprocess
from ctypes import wintypes

UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Instinct"
CSIDL_PROGRAMS = 0x02
CSIDL_DESKTOPDIRECTORY = 0x10
CREATE_NO_WINDOW = 0x08000000


def shell_folder(csidl: int) -> str:
    buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
    ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf)
    return buf.value


def default_install_dir() -> str:
    return os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Instinct")


def shortcut_paths() -> dict:
    return {
        "start": os.path.join(shell_folder(CSIDL_PROGRAMS), "Instinct.lnk"),
        "desktop": os.path.join(shell_folder(CSIDL_DESKTOPDIRECTORY), "Instinct.lnk"),
    }


def make_shortcut(lnk: str, target: str, workdir: str, icon: str, desc: str = "Instinct voice assistant") -> None:
    def q(s: str) -> str:
        return s.replace("'", "''")
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(lnk)}');"
          f"$s.TargetPath='{q(target)}';$s.WorkingDirectory='{q(workdir)}';"
          f"$s.IconLocation='{q(icon)},0';$s.Description='{q(desc)}';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                   check=True, creationflags=CREATE_NO_WINDOW)


def register_uninstall(install_dir: str, version: str, size_kb: int) -> None:
    import winreg
    exe = os.path.join(install_dir, "Instinct.exe")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        for name, val in (("DisplayName", "Instinct"), ("DisplayVersion", version), ("Publisher", "Instinct"),
                          ("DisplayIcon", exe), ("InstallLocation", install_dir),
                          ("UninstallString", f'"{exe}" --uninstall')):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)


def unregister_uninstall() -> None:
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except FileNotFoundError:
        pass


def kill_running(exe_name: str = "Instinct.exe") -> None:
    subprocess.run(["taskkill", "/im", exe_name, "/f"], capture_output=True, creationflags=CREATE_NO_WINDOW)
