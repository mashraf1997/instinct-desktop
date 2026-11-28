<div align="center">

<img src="app/assets/icon.png" width="132" alt="Instinct">

# Instinct Desktop

### Talk to your AI. Hands-free, from anywhere on Windows.

A futuristic voice companion for the **Instinct** AI assistant on Telegram.<br>
Say *"Hey Instinct"* and it records you, sends a voice note, and plays the answer out loud, all from a cinematic HUD running quietly in your tray.

<br>

[![Download for Windows](https://img.shields.io/badge/Download-Windows%2010%20%2F%2011-3ee0ff?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/mashraf1997/instinct-desktop/releases/latest)
&nbsp;
[![Made by Mirror](https://img.shields.io/badge/Crafted%20by-MIRROR-0b1628?style=for-the-badge&labelColor=3ee0ff)](https://mirrororg.com/)

![Version](https://img.shields.io/badge/version-1.1.0-3ee0ff?style=flat-square)
![Platform](https://img.shields.io/badge/platform-Windows-0b1628?style=flat-square)
![Python](https://img.shields.io/badge/python-3.13-0b1628?style=flat-square&logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-0b1628?style=flat-square)

<br>

**Designed &amp; engineered by [Mirror](https://mirrororg.com/)**

</div>

---

<p align="center">
  <img src="docs/screenshots/hud-recording.png" alt="Instinct Desktop while recording" width="100%">
</p>

## Why Instinct Desktop

Opening Telegram, holding the mic button and waiting for a reply breaks your flow. Instinct Desktop turns the conversation into something you just **speak**:

- **Wake word, always ready.** Say *"hey instinct"* from across the room. The speech model runs offline on your PC; no audio leaves your machine until you speak to it.
- **Instant replies.** Answers start playing **~0.4 s** after they arrive, streamed while they download, not 4–5 s later.
- **A HUD worth looking at.** A living, audio-reactive orb, telemetry panels and a comms log that shows voice, text, images and files.
- **Lives in your tray.** Starts with Windows, stays out of the way, one hotkey away.

## Features

| | |
|---|---|
| 🎙️ **Voice, end to end** | Wake word → recording that stops when you stop talking → Telegram voice note → reply played automatically |
| ⚡ **Streaming playback** | Replies play while still downloading, with a pre-warmed connection to the Telegram data center that stores them |
| 💬 **Conversation mode** | After a reply, keep talking without saying the wake word again |
| 🖼️ **Images &amp; files** | Inline image previews with a full-screen viewer; any file can be saved, opened or shown in its folder, or auto-saved |
| 🔊 **Read text aloud** | Text replies spoken in natural neural voices (incl. Egyptian Arabic) or offline Windows voices |
| ⏸️ **Every way to stop listening** | WAKE button, global hotkey, tray menu, voice command (*"stop listening"*), timed pauses, idle sleep, quiet hours, pause on lock screen |
| 🎨 **Make it yours** | Rename the assistant, 7 accent colors, reduce-motion mode, always-on-top, custom hotkeys, full screen (F11) |
| 🔐 **Private by design** | Your login and keys stay in `%APPDATA%\Instinct`; the microphone is physically closed while paused |
| 🌐 **Connection control** | SOCKS5 / HTTP / MTProxy, connection test, test message, chat switcher |
| 🧩 **Proper Windows app** | Per-user installer (no admin), Start Menu &amp; desktop shortcuts, start with Windows, clean uninstall |

<p align="center">
  <img src="docs/screenshots/settings-pause.png" alt="Pause and privacy settings" width="49%">
  &nbsp;
  <img src="docs/screenshots/accent-violet.png" alt="Custom name and accent" width="49%">
</p>

## How it works

```mermaid
flowchart LR
    A["🎙️ You speak"] --> B["Wake word<br/>(offline, Vosk)"]
    B --> C["Record until silence"]
    C --> D["Opus voice note"]
    D -->|Telegram MTProto| E["🤖 Instinct"]
    E -->|voice / text / image / file| F["Instinct Desktop"]
    F --> G["🔊 Streamed playback"]
    F --> H["🖼️ Comms log"]
```

Instinct Desktop signs in as **your own Telegram account** (like Telegram Desktop does) and talks to the Instinct chat you pick. Nothing runs on a third-party server.

## Install

1. Download **`Instinct-Setup-1.1.0.exe`** from [**Releases**](https://github.com/mashraf1997/instinct-desktop/releases/latest).
2. Run it. If Windows SmartScreen says *"Windows protected your PC"*, click **More info → Run anyway** (the app isn't code-signed yet).
3. Click **INSTALL**. It installs for your user only, so no admin rights are needed.

> Requirements: Windows 10 or 11 (64-bit), a microphone and speakers, a Telegram account that has started a chat with the Instinct bot.

### First run

1. **Telegram API keys** (one time): open [my.telegram.org](https://my.telegram.org) → *API development tools* → create an app with any name → paste your `api_id` and `api_hash`.
2. **Link your account**: scan the QR code from your phone in *Telegram → Settings → Devices → Link Desktop Device*. Phone-code login is also available.
3. **Pick the Instinct chat.** That's it. Say *"hey instinct"*.

## Using it

| Action | How |
|---|---|
| Talk | Say *"hey instinct"*, press **TALK**, press **Space** in the window, or the global hotkey (default `Ctrl+Shift+Space`) |
| Send now | Press TALK / the hotkey again while recording |
| Pause listening | **WAKE** button, `Ctrl+Shift+M`, the tray menu, or say *"stop listening"* |
| Settings | **SETUP** (gear) under the orb |
| Full screen | `F11` (Esc to exit); double-click the title bar to maximize |
| Quit | Right-click the tray icon → *Quit*. The ✕ button only hides the window to the tray. |

## Privacy &amp; security

- **Your data stays local.** API keys, settings and the Telegram session live in `%APPDATA%\Instinct`. The installer contains none of the developer's data.
- **Never share `instinct.session`.** It grants full access to your Telegram account.
- **Audio** is sent only to Telegram, only after the wake word or a button press. Recordings are deleted after sending.
- **Neural read-aloud** sends the text being read to Microsoft's online speech service; switch to *Windows (offline)* voices in *SETUP → REPLIES* if you prefer.

## Performance

Measured on a real Instinct reply (WAV stored on another Telegram data center):

| | Before | v1.1 |
|---|---|---|
| Reply arrives → audio starts | 4.6 s | **0.38 s** |
| Full reply download | 4.6 s | **0.53 s** |

Most of the remaining wait is Instinct's own thinking time (typically 8–18 s); the HUD shows what it's doing (*"recording a voice reply… 7s"*) while you wait.

## Build from source

```powershell
git clone https://github.com/mashraf1997/instinct-desktop.git
cd instinct-desktop
python -m pip install -r requirements.txt
python app\main.py                                   # run from source
powershell -ExecutionPolicy Bypass -File build.ps1   # -> dist\InstinctSetup.exe
```

`build.ps1` bundles the Vosk English model if it finds it (pass `-Models <folder>`); otherwise the app downloads it once on first run.

<details>
<summary><b>Project layout</b></summary>

```
app/
  main.py        window (pywebview/WebView2), tray, global hotkeys, single instance
  engine.py      wake word, recording, Telegram send/receive, streaming playback, TTS, media
  settings.py    config, paths, start-with-Windows
  shell.py       shortcuts &amp; uninstall registration
  uninstall.py   Instinct.exe --uninstall
  ui/            the HUD (HTML, CSS, canvas). Preview at ui/index.html?demo over http
installer/       per-user installer (single exe)
tools/           icon &amp; splash generator
build.ps1        one-command build
```
</details>

<details>
<summary><b>Built with</b></summary>

[Telethon](https://github.com/LonamiWebs/Telethon) ·
[Vosk](https://alphacephei.com/vosk/) ·
[pywebview](https://pywebview.flowrl.com/) + WebView2 ·
[sounddevice](https://python-sounddevice.readthedocs.io/) ·
[FFmpeg](https://ffmpeg.org/) via imageio-ffmpeg ·
[edge-tts](https://github.com/rany2/edge-tts) ·
[pystray](https://github.com/moses-palmer/pystray) ·
[PyInstaller](https://pyinstaller.org/)

Third-party components keep their own licenses (Vosk model: Apache-2.0, FFmpeg: LGPL/GPL, edge-tts: GPL-3.0, pystray: LGPL-3.0, Telethon: MIT). The source of every bundled component is publicly available from the links above.
</details>

---

<details>
<summary><b>🇪🇬 بالعربي</b></summary>

**Instinct Desktop** مساعد صوتي على الويندوز لإنستنكت على تليجرام. تقول «hey instinct»، فيسجّل صوتك ويبعته فويس، ويشغّل الرد لوحده وهو لسه بيتحمّل، من واجهة مستقبلية بتشتغل في الخلفية.

- **التسطيب:** نزّل `Instinct-Setup-1.1.0.exe` من صفحة Releases وشغّله. لو ويندوز حذّرك، دوس More info وبعدين Run anyway.
- **أول تشغيل:** حط مفاتيح my.telegram.org، وامسح الـ QR من موبايلك، واختار شات إنستنكت.
- **الإعدادات:** من زرار SETUP: الاسم، الألوان، الاختصارات، إمتى يبطّل يسمع، قراءة النصوص، البروكسي.
- **الخصوصية:** دخولك ومفاتيحك على جهازك بس. متبعتش ملف `instinct.session` لحد.

صُمّم وطُوّر بواسطة **[Mirror](https://mirrororg.com/)**.
</details>

---

<div align="center">

<img src="app/assets/icon.png" width="44" alt="">

**Instinct Desktop** is designed, engineered and maintained by **[Mirror](https://mirrororg.com/)**.<br>
<sub>Product design · Interface · Voice engineering · Windows packaging</sub>

<sub>Not affiliated with Telegram. Released under the [MIT License](LICENSE) · © 2026 Mirror</sub>

</div>
