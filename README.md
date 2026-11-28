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

[Features](#-everything-it-does) · [Settings](#%EF%B8%8F-settings-reference) · [Install](#-install) · [Privacy](#-privacy--security) · [Build](#-build-from-source) · [بالعربي](#-بالعربي)

</div>

---

<p align="center">
  <img src="docs/screenshots/hud-recording.png" alt="Instinct Desktop while recording" width="100%">
</p>

## Why Instinct Desktop

Opening Telegram, holding the mic button and waiting for a reply breaks your flow. Instinct Desktop turns the conversation into something you just **speak**:

- **Wake word, always ready.** Say *"hey instinct"* from across the room. The speech model runs offline on your PC; nothing leaves your machine until you talk to it.
- **Instant replies.** Answers start playing **~0.4 s** after they arrive, streamed while they download, not 4–5 s later.
- **A HUD worth looking at.** A living, audio-reactive orb, telemetry panels and a comms log for voice, text, images and files.
- **Lives in your tray.** Starts with Windows, stays out of the way, one hotkey away.

---

## ✨ Everything it does

### 🎙️ Voice

| Feature | Details |
|---|---|
| **Offline wake word** | Say *"instinct"* / *"hey instinct"* (or your own phrases). Recognition runs locally with Vosk; the model ships inside the installer. |
| **Smart recording** | Starts with a chime, stops by itself when you stop talking, sends instantly. Adjustable sensitivity, silence time and max length. |
| **Push-to-talk** | TALK button, `Space` in the window, or a global hotkey from any app. Press again to send right away. |
| **Real voice notes** | Recordings are encoded to Opus and arrive in Telegram as proper voice messages. |
| **Conversation mode** | After a reply finishes it keeps listening for a few seconds, so you can answer back without the wake word. |
| **Interrupt** | Press TALK while it's speaking to cut the reply and talk over it. |
| **Echo-proof** | The microphone is ignored while a reply plays, so the speakers never trigger the wake word. |

### ⚡ Speed

| Feature | Details |
|---|---|
| **Streaming playback** | WAV replies start playing on the first downloaded chunk (~0.4 s), not after the whole file. |
| **Pre-warmed data center** | Keeps an authorized connection to the Telegram data center that stores the replies, saving the ~2 s cross-DC handshake. |
| **Big download parts** | 512 KB requests instead of 128 KB: up to 4× fewer round trips for files. |
| **Live waiting status** | Shows what the assistant is doing (*thinking*, *typing*, *recording a voice reply*) with a seconds counter. |

### 💬 Replies of every kind

| Type | What you get |
|---|---|
| **Voice / audio** | Plays automatically, waveform in the log, replay button. |
| **Text** | Shown in the log (Arabic/RTL aware), with **READ ALOUD** and **COPY** buttons. Can be read automatically. |
| **Images** | Inline preview, click for a full-screen viewer, **SAVE / OPEN / FOLDER**. |
| **Files &amp; video** | File card with name, size and type, download progress, **SAVE / OPEN / FOLDER**. |
| **Captions** | Captions on images, files and voice notes are shown and can be read aloud. |

### 🖥️ Interface

| Element | What it shows |
|---|---|
| **The orb** | Audio-reactive core that changes color and motion with the state: listening, recording, transmitting, awaiting, speaking, standby. |
| **Status chips** | Telegram link (secure / syncing / offline), listening status, active hotkey. |
| **System panel** | Account, chat, wake words, speech model, uptime, messages sent/received, live input meter, output scope. |
| **Comms log** | Every voice note, text, image and file in both directions, with timestamps and delivery status. |
| **Window** | Frameless HUD, minimize, maximize (or double-click the title bar), full screen with `F11`, hide to tray. |

| State | Color | Meaning |
|---|---|---|
| LISTENING | your accent | Waiting for the wake word |
| RECORDING | amber | Capturing your voice (progress ring = max length) |
| TRANSMITTING | blue | Encoding and uploading the voice note |
| AWAITING RESPONSE | violet | The assistant is working on it |
| *NAME* SPEAKING | aqua | Playing the reply (ripples follow the voice) |
| STANDBY | grey | Listening paused; the microphone is closed |

### 🪟 Windows integration

- **System tray**: open, talk now, live listening status, pause menu (15 min / 1 h / 8 h / until resumed), resume, start with Windows, quit.
- **Start with Windows** in the background, optionally hidden in the tray.
- **Single instance**: launching it again just brings the window to the front.
- **Per-user installer** with a loading splash, Start Menu and desktop shortcuts, and an entry in *Settings → Apps* for a clean uninstall (optionally keeping your login).

---

## ⚙️ Settings reference

Open **SETUP** (the gear under the orb). Changes apply instantly and are saved automatically.

### General

<img src="docs/screenshots/settings-general.png" alt="General settings" width="100%">

| Setting | Default | What it does |
|---|---|---|
| Assistant name | `Instinct` | Renames the assistant everywhere: HUD, log, tray, window title. |
| Use as wake word | n/a | One click adds *"hey &lt;name&gt;"* to the wake phrases. |
| Accent color | Cyan | Cyan, Ice, Violet, Matrix, Ember, Gold or Crimson. |
| Reduce motion | Off | Lighter animations and 30 fps, for older PCs or less distraction. |
| Always on top | Off | Keeps the window above other apps. |
| Start with Windows | On | Launches in the background when you sign in. |
| Start hidden in tray | Off | Opens straight to the tray instead of showing the window. |

### Listening

<img src="docs/screenshots/settings-listen.png" alt="Listening settings" width="100%">

| Setting | Default | What it does |
|---|---|---|
| Wake phrases | `instinct, hey instinct, instinct voice` | Comma-separated. Warns you if a word isn't in the speech model's vocabulary. |
| Activation chime | On | Rising chime when it starts listening, falling chime when it sends. |
| Voice sensitivity | 80 | Level your voice must pass (live meter + marker). Lower = more sensitive. |
| Send after I stop talking for | 1.0 s | Silence that ends the recording (0.5–4 s). |
| Longest recording | 20 s | Hard limit per message (5–120 s). |
| Give up if I say nothing for | 6 s | Cancels a recording that never hears speech (2–20 s). |
| Conversation mode | Off | Keep listening up to 15 s after each reply, no wake word needed. |

### Pause

<img src="docs/screenshots/settings-pause.png" alt="Pause settings" width="100%">

| Setting | Default | What it does |
|---|---|---|
| Right now | n/a | Live status plus **15 min / 1 hour / 8 hours / Until I resume / RESUME**. |
| Go to sleep after no activity | Never | Auto-pause after 5–180 idle minutes. |
| Quiet hours | Off · 00:00–08:00 | Never listens during these hours (overnight ranges supported). |
| Pause while the PC is locked | On | Stops listening on the Windows lock screen. |
| Voice commands | On | Say *"stop listening"*, *"go to sleep"* or *"pause listening"* to pause hands-free. |

> **All the ways to stop it listening:** WAKE button · global hotkey · tray menu · voice command · timed pause · idle sleep · quiet hours · lock screen. While paused the microphone is **fully closed**; TALK and the talk hotkey still work.

### Replies

<img src="docs/screenshots/settings-replies.png" alt="Reply settings" width="100%">

| Setting | Default | What it does |
|---|---|---|
| Play voice replies automatically | On | Off = replies wait in the log for you to press play. |
| Reply volume | 100 % | 10–150 %, independent of Windows volume. |
| Read text replies automatically | Off | Speaks every text reply as it arrives. |
| Voice engine | Neural | **Neural**: natural Microsoft voices (online). **Windows**: offline system voices. |
| Arabic voice | Salma (Egyptian) | Salma, Shakir (Egyptian) · Zariyah, Hamed (Saudi) · Fatima, Hamdan (Emirati). |
| English voice | Aria (US) | Aria, Guy, Jenny, Christopher (US) · Ryan, Sonia (UK). |
| Windows voice | System default | Any voice installed in Windows. |
| Speaking speed | Normal | −50 % to +50 %. **Test voice** plays a sample. |
| Show images in the log | On | Inline previews and the full-screen viewer. |
| Save every image and file automatically | Off | Saves everything Instinct sends. |
| Save to | `Downloads\<name>` | **Change…**, **Open folder**, **Default**. |

### Audio

<img src="docs/screenshots/settings-audio.png" alt="Audio settings" width="100%">

| Setting | Default | What it does |
|---|---|---|
| Microphone | System default | Pick any input device. |
| Speakers | System default | Pick where replies and chimes play. |
| Chime volume | 60 % | 0 % silences the chime. |
| Live microphone level | n/a | Real-time meter against your sensitivity marker. |

### Shortcuts

<img src="docs/screenshots/settings-keys.png" alt="Shortcut settings" width="100%">

| Shortcut | Default | What it does |
|---|---|---|
| Talk / send now | `Ctrl + Shift + Space` | Works in every app. Click the box and press any combination; Backspace turns it off. |
| Pause / resume listening | `Ctrl + Shift + M` | Toggles the microphone from anywhere. |
| In the window | `Space` · `F11` · `Esc` | Talk · full screen · exit full screen / close panels. |

Each hotkey shows **Active**, **Taken by another app** or **Invalid**, so a clash is visible right away.

### Connection

<img src="docs/screenshots/settings-link.png" alt="Connection settings" width="100%">

| Setting | What it does |
|---|---|
| Account · Chat · Status | Who you're signed in as, the chat in use, live link state. |
| Test connection | Round-trip time to Telegram in milliseconds. |
| Send test message | Sends a short text to the chat to confirm everything is wired. |
| Change chat | Pick a different chat (matches for "Instinct" are highlighted). |
| Proxy | None, **SOCKS5**, **HTTP** (host, port, user, password) or **MTProxy** (host, port, secret). Apply reconnects. |
| API keys | Shows your `api_id`; change keys and reconnect. |
| Log out | Signs this PC out of Telegram. |

---

## 📦 Install

1. Download **`Instinct-Setup-1.1.0.exe`** from [**Releases**](https://github.com/mashraf1997/instinct-desktop/releases/latest).
2. Run it. If Windows SmartScreen says *"Windows protected your PC"*, click **More info → Run anyway** (the app isn't code-signed yet).
3. Click **INSTALL**. It installs for your user only, so no admin rights are needed.

> **Requirements:** Windows 10 or 11 (64-bit), a microphone and speakers, a Telegram account that has started a chat with the Instinct bot.

### First run

<img src="docs/screenshots/login-qr.png" alt="Link your Telegram account" width="100%">

1. **Telegram API keys** (one time): open [my.telegram.org](https://my.telegram.org) → *API development tools* → create an app with any name → paste your `api_id` and `api_hash`.
2. **Link your account**: scan the QR code from your phone in *Telegram → Settings → Devices → Link Desktop Device*. Phone-code login and two-step passwords are supported too.
3. **Pick the Instinct chat.** That's it. Say *"hey instinct"*.

## 🎮 Using it

| Action | How |
|---|---|
| Talk | Say *"hey instinct"*, press **TALK**, press **Space** in the window, or the global hotkey |
| Send now | Press TALK / the hotkey again while recording |
| Interrupt a reply | Press TALK while it's speaking |
| Pause listening | **WAKE** button (opens the pause menu), `Ctrl+Shift+M`, the tray, or say *"stop listening"* |
| Replay / read / save | Buttons on each item in the comms log |
| Settings | **SETUP** (gear) under the orb |
| Full screen | `F11` (Esc to exit) · double-click the title bar to maximize |
| Quit | Right-click the tray icon → *Quit*. The ✕ button only hides the window to the tray. |

## 🔐 Privacy &amp; security

- **Your data stays local.** API keys, settings and the Telegram session live in `%APPDATA%\Instinct`. The installer contains none of the developer's data.
- **Never share `instinct.session`.** It grants full access to your Telegram account.
- **Audio** goes only to Telegram, only after the wake word or a button press. Recordings are deleted after sending.
- **The microphone is closed** whenever listening is paused, including quiet hours and the lock screen.
- **Neural read-aloud** sends the text being read to Microsoft's online speech service; switch to *Windows (offline)* voices if you prefer.

## 🚀 Performance

Measured on a real Instinct reply (WAV stored on another Telegram data center):

| | Before | v1.1 |
|---|---|---|
| Reply arrives → audio starts | 4.6 s | **0.38 s** |
| Full reply download | 4.6 s | **0.53 s** |

Most of the remaining wait is Instinct's own thinking time (typically 8–18 s), and the HUD shows what it's doing while you wait.

## 🧠 How it works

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

Instinct Desktop signs in as **your own Telegram account** (like Telegram Desktop does) and talks to the chat you pick. No third-party server sits in between.

## 🛠 Build from source

```powershell
git clone https://github.com/mashraf1997/instinct-desktop.git
cd instinct-desktop
python -m pip install -r requirements.txt
python app\main.py                                   # run from source
powershell -ExecutionPolicy Bypass -File build.ps1   # -> dist\InstinctSetup.exe
```

`build.ps1` bundles the Vosk English model if it finds it (pass `-Models <folder>`); otherwise the app downloads it once on first run. Preview the HUD without Python: serve `app/ui` over http and open `index.html?demo`.

<details>
<summary><b>Project layout</b></summary>

```
app/
  main.py        window (pywebview/WebView2), tray, global hotkeys, single instance
  engine.py      wake word, recording, Telegram send/receive, streaming playback, TTS, media
  settings.py    config, paths, start-with-Windows
  shell.py       shortcuts &amp; uninstall registration
  uninstall.py   Instinct.exe --uninstall
  ui/            the HUD (HTML, CSS, canvas)
installer/       per-user installer (single exe, --silent supported)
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

## 🇪🇬 بالعربي

**Instinct Desktop** مساعد صوتي على الويندوز لإنستنكت على تليجرام. تقول «hey instinct»، فيسجّل صوتك ويبعته فويس، والرد بيشتغل وهو لسه بيتحمّل، من واجهة مستقبلية بتشتغل في الخلفية.

**المميزات:**
- كلمة نداء بتشتغل أوفلاين على جهازك، أو زرار TALK، أو اختصار من أي برنامج
- الرد بيبدأ بعد حوالي 0.4 ثانية من وصوله
- الردود كلها بتظهر: صوت، نص، صور، ملفات. وتقدر تشغّل، أو تقرا بصوت عالي، أو تنسخ، أو تحفظ، أو تفتح
- وضع المحادثة: ترد من غير ما تقول كلمة النداء تاني
- قراءة النصوص بأصوات طبيعية، منها مصري (سلمى وشاكر)

**الإعدادات (من زرار SETUP):**
- **GENERAL:** اسم المساعد، اللون، تخفيف الحركة، فوق كل النوافذ، التشغيل مع الويندوز
- **LISTENING:** كلمات النداء، الحساسية، مدة السكوت قبل الإرسال، أطول مدة للتسجيل، وضع المحادثة
- **PAUSE:** إيقاف مؤقت (15 دقيقة، ساعة، 8 ساعات، أو لحد ما ترجّعه)، النوم لوحده لو مفيش استخدام، ساعات الهدوء، الإيقاف وإنت قافل الجهاز، الأوامر الصوتية
- **REPLIES:** التشغيل التلقائي، علوّ الصوت، قراءة النصوص، الأصوات، السرعة، الصور والملفات، وفولدر الحفظ
- **AUDIO:** الميكروفون، السماعة، علوّ صوت البيب
- **SHORTCUTS:** اختصار الكلام، واختصار الإيقاف والتشغيل
- **CONNECTION:** تجربة الاتصال، رسالة تجريبية، تغيير الشات، بروكسي، مفاتيح الـ API، تسجيل الخروج

**التسطيب:** نزّل `Instinct-Setup-1.1.0.exe` من صفحة Releases. لو ويندوز حذّرك، دوس More info وبعدين Run anyway. وبعدين حط مفاتيح my.telegram.org، وامسح الـ QR، واختار شات إنستنكت.

**الخصوصية:** دخولك ومفاتيحك على جهازك بس. متبعتش ملف `instinct.session` لحد.

صُمّم وطُوّر بواسطة **[Mirror](https://mirrororg.com/)**.

---

<div align="center">

<img src="app/assets/icon.png" width="44" alt="">

**Instinct Desktop** is designed, engineered and maintained by **[Mirror](https://mirrororg.com/)**.<br>
<sub>Product design · Interface · Voice engineering · Windows packaging</sub>

<sub>Not affiliated with Telegram. Released under the [MIT License](LICENSE) · © 2026 Mirror</sub>

</div>
