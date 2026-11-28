/* Instinct HUD — renders the engine state and talks to Python through pywebview. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const api = () => (window.pywebview && window.pywebview.api) || null;
  const call = async (name, ...args) => {
    const a = api();
    if (!a || !a[name]) return null;
    try { return await a[name](...args); } catch (e) { toast(String(e.message || e), "error"); return null; }
  };

  // ------------------------------------------------------------------ constants
  const ACCENTS = {
    cyan: [62, 224, 255], ice: [170, 215, 255], violet: [170, 120, 255], matrix: [70, 255, 140],
    ember: [255, 140, 60], gold: [255, 200, 80], crimson: [255, 70, 100],
  };
  const COLORS = {
    connecting: [120, 170, 255], auth: [255, 90, 120], idle: ACCENTS.cyan, standby: [110, 135, 170],
    recording: [255, 176, 64], sending: [90, 140, 255], waiting: [160, 120, 255], speaking: [110, 255, 214],
  };
  const ENERGY = { connecting: .3, auth: .15, idle: .28, standby: .06, recording: .55, sending: .7, waiting: .5, speaking: .55 };

  const S = {
    state: "connecting", inL: 0, outL: 0, inS: 0, outS: 0, energy: .3,
    col: [120, 170, 255], rec: 0, recMax: 20, followup: false, settings: {}, auth: { step: "boot" },
    account: null, target: null, stats: { tx: 0, rx: 0, started: Date.now() / 1000 },
    feed: new Map(), items: new Map(), localStep: null, chats: [], booted: false, block: null, hotkeys: {},
  };
  const NAME = () => (S.settings.assistant_name || "Instinct").trim() || "Instinct";

  // ------------------------------------------------------------------ helpers
  const pad = (n, w = 2) => String(Math.floor(n)).padStart(w, "0");
  const hms = (s) => `${pad(s / 3600)}:${pad((s % 3600) / 60)}:${pad(s % 60)}`;
  const clock = (ts) => { const d = new Date(ts * 1000); return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`; };
  const lvlOf = (rms) => Math.max(0, Math.min(1, Math.log10(1 + rms) / Math.log10(2501)));
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const size = (b) => !b ? "" : b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1048576).toFixed(1)} MB`;
  const ICON = {
    save: '<svg viewBox="0 0 12 12"><path d="M6 1.5v6M3.5 5 6 7.5 8.5 5M2 10.5h8"/></svg>',
    open: '<svg viewBox="0 0 12 12"><path d="M7 1.5h3.5V5M10.5 1.5 5.5 6.5M9 7.5v3H1.5V3h3"/></svg>',
    folder: '<svg viewBox="0 0 12 12"><path d="M1.5 3h3l1 1.2h5v5.3h-9z"/></svg>',
    speak: '<svg viewBox="0 0 12 12"><path d="M1.5 4.5h2L6.5 2v8L3.5 7.5h-2zM8.3 4a2.6 2.6 0 0 1 0 4M9.8 2.6a4.6 4.6 0 0 1 0 6.8"/></svg>',
    copy: '<svg viewBox="0 0 12 12"><rect x="3.5" y="3.5" width="7" height="7" rx="1"/><path d="M1.5 8V1.5H8"/></svg>',
  };

  function toast(text, kind = "info") {
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.textContent = text;
    $("#toasts").appendChild(el);
    setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 380); }, kind === "error" ? 6000 : 3400);
  }

  // ------------------------------------------------------------------ state & readout
  function labels() {
    return {
      connecting: ["ESTABLISHING LINK", "Connecting to Telegram…"],
      auth: ["AUTHENTICATION", "Link your Telegram account to begin"],
      idle: ["LISTENING", ""],
      standby: ["STANDBY", ""],
      recording: [S.followup ? "GO AHEAD" : "RECORDING", ""],
      sending: ["TRANSMITTING", "Encoding and uploading voice note…"],
      waiting: ["AWAITING RESPONSE", `${NAME()} is thinking…`],
      speaking: [`${NAME().toUpperCase()} SPEAKING`, "Press TALK to interrupt"],
    };
  }

  function setState(st) {
    if (!st || (st === S.state && S.booted)) return;
    S.state = st;
    document.body.dataset.state = st;
    renderReadout();
    $("#talk-text").textContent = st === "recording" ? "SEND" : "TALK";
  }

  function renderReadout() {
    const [label, sub] = labels()[S.state] || [S.state.toUpperCase(), ""];
    $("#state-label").textContent = label;
    let s = sub;
    const hk = S.hotkeys.hotkey_talk && S.hotkeys.hotkey_talk.ok && S.hotkeys.hotkey_talk.combo;
    if (S.state === "idle") {
      const w = (S.settings.wake_words || ["hey instinct"]);
      s = `Say “${w[1] || w[0]}” · or press TALK${hk ? " · " + hk : ""}`;
    }
    if (S.state === "waiting") {
      const doing = { recording: "is recording a voice reply", typing: "is typing", uploading: "is sending the reply" }[S.remote] || "is thinking";
      s = `${NAME()} ${doing}…${S.wait != null ? `  ${Math.floor(S.wait)}s` : ""}`;
    }
    if (S.state === "standby") s =`${S.block ? S.block.text : "Wake word paused"} · TALK still works`;
    if (S.state === "recording") s = S.followup ? `Follow-up · speak now or stay quiet to finish` : `${S.rec.toFixed(1)}s / ${S.recMax}s · pause to send · TALK to finish`;
    $("#state-sub").textContent = s;
  }

  function renderName() {
    const n = NAME();
    $("#brand-name").textContent = n.toUpperCase();
    $("#boot-logo").textContent = n.toUpperCase();
    document.title = n;
    $("#foot-ver").textContent = `${n.toUpperCase()} DESKTOP`;
    $$(".msg.in .who").forEach((el) => el.textContent = n.toUpperCase());
    const empty = $("#feed-empty .dim");
    if (empty) empty.innerHTML = `Say <b>“${esc((S.settings.wake_words || [])[1] || "hey " + n.toLowerCase())}”</b> or press <b>TALK</b>.`;
    // suggest wake word from the name
    const want = `hey ${n.toLowerCase()}`;
    const has = (S.settings.wake_words || []).map((w) => w.toLowerCase()).includes(want);
    $("#name-suggest").hidden = has || n.toLowerCase() === "instinct";
    $("#name-suggest-text").textContent = `Wake word is still “${(S.settings.wake_words || [])[0] || ""}”. Add “${want}”?`;
    renderReadout();
  }

  function applyLook() {
    const acc = ACCENTS[S.settings.accent] || ACCENTS.cyan;
    COLORS.idle = acc;
    document.body.classList.toggle("calm", !!S.settings.reduce_motion);
    $$(".swatch").forEach((b) => b.classList.toggle("on", b.dataset.acc === (S.settings.accent || "cyan")));
  }

  function renderTele() {
    $("#t-operator").textContent = S.account ? S.account.name + (S.account.username ? `  @${S.account.username}` : "") : "—";
    $("#l-account").textContent = S.account ? S.account.name + (S.account.username ? ` (@${S.account.username})` : "") : "—";
    const ch = S.target && S.target.name ? S.target.name : "—";
    $("#t-channel").textContent = ch; $("#s-channel").textContent = ch;
    $("#t-wake").textContent = (S.settings.wake_words || []).join(" · ") || "—";
    $("#t-tx").textContent = S.stats.tx || 0;
    $("#t-rx").textContent = S.stats.rx || 0;
    renderBlock();
  }

  function renderBlock() {
    const on = !S.block;
    const mic = $("#chip-mic");
    mic.className = "chip " + (on ? "ok" : "warn");
    $("#mic-text").textContent = on ? "LISTENING" : (S.block.kind === "timed" ? S.block.text.toUpperCase() : "PAUSED");
    $("#btn-mic").classList.toggle("off", !on);
    const card = $("#pause-status");
    card.className = "status-card " + (on ? "on" : "off");
    card.innerHTML = `<i class="dot"></i><span>${on ? "Listening for the wake word" : esc(S.block.text)}</span>`;
    $("#btn-resume").hidden = on;
    $$("#pause-buttons [data-pause]").forEach((b) => b.hidden = !on);
    $("#pop-status").textContent = on ? "LISTENING FOR WAKE WORD" : S.block.text.toUpperCase();
    $("[data-when-listening]").hidden = !on;
    $("[data-when-paused]").hidden = on;
    renderReadout();
  }

  function setLink(link) {
    const chip = $("#chip-link");
    chip.className = "chip " + (link === "online" ? "ok" : link === "connecting" ? "warn" : "err");
    $("#link-text").textContent = link === "online" ? "SECURE" : link === "connecting" ? "SYNCING" : "OFFLINE";
    $("#l-status").textContent = link === "online" ? "Connected" : link === "connecting" ? "Connecting…" : "Offline";
  }

  function setHotkeys(hk) {
    S.hotkeys = hk || {};
    const talk = S.hotkeys.hotkey_talk;
    $("#hk-text").textContent = talk && talk.ok && talk.combo ? talk.combo.toUpperCase().replace(/\+/g, " + ") : "NONE";
    const mute = S.hotkeys.hotkey_mute;
    $("#way-hotkey").textContent = mute && mute.ok && mute.combo ? mute.combo : "Hotkey (not set)";
    $$("[data-hkstatus]").forEach((el) => {
      const st = S.hotkeys[el.dataset.hkstatus];
      if (!st || !st.combo) { el.textContent = "Off"; el.className = "hk-status"; return; }
      el.textContent = st.ok ? "Active" : st.error === "taken" ? "Taken by another app — pick another" : "Invalid combination";
      el.className = "hk-status " + (st.ok ? "ok" : "bad");
    });
    renderReadout();
  }

  // ------------------------------------------------------------------ feed
  function drawWave(cv, peaks, color) {
    const r = cv.getBoundingClientRect(), dpr = devicePixelRatio || 1;
    cv.width = Math.max(1, r.width * dpr); cv.height = Math.max(1, r.height * dpr);
    const c = cv.getContext("2d"), n = peaks.length || 1, bw = cv.width / n;
    c.fillStyle = color;
    (peaks || []).forEach((p, i) => {
      const h = Math.max(2 * dpr, p * cv.height * .9);
      c.globalAlpha = .35 + p * .65;
      c.fillRect(i * bw + bw * .2, (cv.height - h) / 2, bw * .6, h);
    });
  }

  function fileActions(item) {
    const saved = !!item.saved;
    return `<div class="macts">
      <button class="mact ${saved ? "done" : ""}" data-act="save">${ICON.save}${saved ? "SAVED" : "SAVE"}</button>
      <button class="mact" data-act="open">${ICON.open}OPEN</button>
      <button class="mact" data-act="folder">${ICON.folder}FOLDER</button>
    </div>`;
  }

  function bodyFor(item) {
    const k = item.kind;
    if (k === "voice") {
      return `<div class="msg-b">
        ${item.replay ? `<button class="play" title="Replay"><svg viewBox="0 0 12 12"><path d="M3 1.8v8.4L10 6z"/></svg></button>` : ""}
        <canvas></canvas><span class="dur">${(item.dur || 0).toFixed(1)}s</span></div>
        ${item.text ? `<div class="msg-text" dir="auto">${esc(item.text)}</div>` : ""}`;
    }
    if (k === "image") {
      return `${item.thumb ? `<img class="thumb" src="${item.thumb}" alt="${esc(item.name)}">` : `<div class="fcard"><span class="ficon">IMG</span><div class="finfo"><b>${esc(item.name)}</b><small>${size(item.size)}</small></div></div>`}
        ${item.text ? `<div class="msg-text" dir="auto">${esc(item.text)}</div>` : ""}
        ${fileActions(item)}`;
    }
    if (k === "file" || k === "video") {
      const ext = ((item.name || "").split(".").pop() || "FILE").slice(0, 4).toUpperCase();
      return `<div class="fcard"><span class="ficon">${esc(k === "video" ? "VID" : ext)}</span>
        <div class="finfo"><b dir="auto" title="${esc(item.name)}">${esc(item.name)}</b><small>${size(item.size)}${item.mime ? " · " + esc(item.mime) : ""}</small>
        <div class="fprog" hidden><i></i></div></div></div>
        ${item.text ? `<div class="msg-text" dir="auto">${esc(item.text)}</div>` : ""}
        ${fileActions(item)}`;
    }
    // text
    return `<div class="msg-text" dir="auto">${esc(item.text)}</div>
      ${item.dir === "in" ? `<div class="macts"><button class="mact" data-act="speak">${ICON.speak}READ ALOUD</button><button class="mact" data-act="copy">${ICON.copy}COPY</button></div>` : ""}`;
  }

  async function act(item, what, btn) {
    if (what === "speak") { call("speak", item.id); toast("Reading aloud…"); return; }
    if (what === "copy") { try { await navigator.clipboard.writeText(item.text || ""); toast("Copied"); } catch { toast("Copy failed", "error"); } return; }
    if (btn) btn.disabled = true;
    const r = what === "save" ? await call("save_file", item.id) : await call("open_file", item.id, what === "folder");
    if (btn) btn.disabled = false;
    if (r && r.ok) { if (what === "save") toast(`Saved: ${r.path}`); }
    else toast((r && r.error) || "Could not get the file", "error");
  }

  function addFeed(item, animate = true) {
    $("#feed-empty") && $("#feed-empty").remove();
    const el = document.createElement("div");
    el.className = `msg ${item.dir}`;
    if (!animate) el.style.animation = "none";
    el.dataset.id = item.id;
    const who = item.dir === "out" ? "YOU" : NAME().toUpperCase();
    const kind = { voice: "VOICE", image: "IMAGE", file: "FILE", video: "VIDEO", text: "TEXT" }[item.kind] || "MSG";
    el.innerHTML = `<div class="msg-h"><span class="who">${esc(who)}</span><span>${kind}</span>
        ${item.status ? `<span class="status ${item.status}">${item.status.toUpperCase()}</span>` : ""}
        <span class="t">${clock(item.ts)}</span></div>${bodyFor(item)}`;
    const feed = $("#feed");
    feed.appendChild(el);
    if (item.kind === "voice") requestAnimationFrame(() => drawWave($("canvas", el), item.peaks || [], item.dir === "out" ? "#ffb547" : "#3ee0ff"));
    const pb = $(".play", el); if (pb) pb.onclick = () => call("replay", item.id);
    const th = $(".thumb", el); if (th) th.onclick = () => openLightbox(item);
    $$("[data-act]", el).forEach((b) => b.onclick = () => act(item, b.dataset.act, b));
    S.feed.set(item.id, el); S.items.set(item.id, item);
    while (feed.children.length > 120) feed.firstChild.remove();
    $("#feed-count").textContent = `${S.feed.size} EVENTS`;
    feed.scrollTop = feed.scrollHeight;
  }

  function updateFeed(id, ch) {
    const el = S.feed.get(id), item = S.items.get(id);
    if (!el) return;
    if (item) Object.assign(item, ch);
    if ("status" in ch) {
      let st = $(".status", el);
      if (!ch.status) { if (st) st.remove(); }
      else {
        if (!st) { st = document.createElement("span"); $(".msg-h .t", el).before(st); }
        st.className = `status ${ch.status}`; st.textContent = ch.status.toUpperCase();
      }
    }
    if (ch.dur != null && $(".dur", el)) $(".dur", el).textContent = `${(+ch.dur).toFixed(1)}s`;
    if (ch.peaks && $("canvas", el)) drawWave($("canvas", el), ch.peaks, item && item.dir === "out" ? "#ffb547" : "#3ee0ff");
    if (ch.replay && !$(".play", el) && $(".msg-b", el)) {
      const b = document.createElement("button");
      b.className = "play"; b.title = "Replay";
      b.innerHTML = '<svg viewBox="0 0 12 12"><path d="M3 1.8v8.4L10 6z"/></svg>';
      b.onclick = () => call("replay", id);
      $(".msg-b", el).prepend(b);
    }
    const prog = $(".fprog", el);
    if (prog && "progress" in ch) {
      prog.hidden = ch.progress == null;
      if (ch.progress != null) $("i", prog).style.width = `${ch.progress}%`;
    }
    if (ch.saved) { const b = $('[data-act="save"]', el); if (b) { b.classList.add("done"); b.innerHTML = `${ICON.save}SAVED`; } }
  }

  // ------------------------------------------------------------------ lightbox
  let lbItem = null;
  async function openLightbox(item) {
    lbItem = item;
    $("#lb-img").src = item.thumb || "";
    $("#lb-name").textContent = item.name || "";
    $("#lightbox").hidden = false;
    if (item.has_full) { const full = await call("image_full", item.id); if (full && lbItem === item) $("#lb-img").src = full; }
  }
  function wireLightbox() {
    const close = () => { $("#lightbox").hidden = true; lbItem = null; };
    $("#lb-close").onclick = close;
    $("#lightbox").addEventListener("click", (e) => { if (e.target.id === "lightbox" || e.target.id === "lb-img") close(); });
    $("#lb-save").onclick = (e) => lbItem && act(lbItem, "save", e.target);
    $("#lb-open").onclick = (e) => lbItem && act(lbItem, "open", e.target);
    $("#lb-folder").onclick = (e) => lbItem && act(lbItem, "folder", e.target);
  }

  // ------------------------------------------------------------------ auth
  function showAuth() {
    const eng = S.auth.step;
    let step = eng;
    if (S.localStep && (eng === "choose" || eng === "qr" || S.localStep === "chat")) step = S.localStep;
    const visible = ["keys", "choose", "qr", "phone", "code", "password", "chat", "error"].includes(step);
    $("#auth").hidden = !visible;
    $$(".modal section").forEach((s) => s.classList.toggle("on", s.dataset.step === step));
    $("#auth-tag").textContent = step.toUpperCase();
    if (step === "qr" && S.auth.qr) $("#qr-img").src = S.auth.qr;
    if (step === "code" && S.auth.where) $("#code-where").textContent = `Sent ${S.auth.where}.`;
    if (step === "error") $("#auth-errmsg").textContent = S.auth.message || "";
    if (step === "chat") renderChats(S.auth.chats || S.chats);
    $("#auth-err").textContent = S.auth.message && step !== "error" ? S.auth.message : "";
    const focus = { keys: "#in-apiid", phone: "#in-phone", code: "#in-code", password: "#in-pass", chat: "#chat-filter" }[step];
    if (focus) setTimeout(() => $(focus) && $(focus).focus(), 60);
  }

  function renderChats(list) {
    S.chats = list || [];
    const q = ($("#chat-filter").value || "").toLowerCase();
    const box = $("#chats");
    box.innerHTML = "";
    S.chats.filter((c) => !q || c.name.toLowerCase().includes(q) || (c.username || "").toLowerCase().includes(q))
      .forEach((c) => {
        const b = document.createElement("button");
        const sug = /instinct/i.test(c.name + c.username);
        b.className = "chat" + (sug ? " suggest" : "");
        b.innerHTML = `<span class="av">${esc((c.name || "?").trim()[0] || "?")}</span><span class="nm" dir="auto">${esc(c.name)}</span><span class="kd">${c.kind.toUpperCase()}${sug ? " · MATCH" : ""}</span>`;
        b.onclick = async () => {
          b.disabled = true;
          const r = await call("set_target", c.id);
          if (r && r.ok) { S.localStep = null; toast(`Chat set: ${c.name}`); showAuth(); }
          else { $("#auth-err").textContent = (r && r.error) || "Could not open that chat"; b.disabled = false; }
        };
        box.appendChild(b);
      });
    if (S.auth.step === "ready") {
      const cancel = document.createElement("button");
      cancel.className = "ghost"; cancel.textContent = "Cancel";
      cancel.onclick = () => { S.localStep = null; showAuth(); };
      box.appendChild(cancel);
    }
  }

  function wireAuth() {
    const busy = (b, on) => { b.disabled = on; };
    $("#btn-keys").onclick = async (e) => {
      const id = $("#in-apiid").value.trim(), hash = $("#in-apihash").value.trim();
      if (!/^\d+$/.test(id) || hash.length < 16) { $("#auth-err").textContent = "Check api_id (digits) and api_hash."; return; }
      busy(e.target, true); await call("set_keys", id, hash); busy(e.target, false);
    };
    $("#btn-qr").onclick = () => { S.localStep = null; call("login_qr"); };
    const usePhone = () => { S.localStep = "phone"; showAuth(); };
    $("#btn-usephone").onclick = usePhone;
    $("#btn-usephone2").onclick = usePhone;
    $("#btn-backqr").onclick = () => { S.localStep = null; call("login_qr"); showAuth(); };
    $("#btn-phone").onclick = async (e) => {
      busy(e.target, true); const r = await call("send_code", $("#in-phone").value); busy(e.target, false);
      if (r && r.ok) S.localStep = null; else $("#auth-err").textContent = (r && r.error) || "Failed";
    };
    $("#btn-code").onclick = async (e) => {
      busy(e.target, true); const r = await call("submit_code", $("#in-code").value); busy(e.target, false);
      if (!(r && r.ok)) $("#auth-err").textContent = (r && r.error) || "Invalid code";
    };
    $("#btn-pass").onclick = async (e) => {
      busy(e.target, true); const r = await call("submit_password", $("#in-pass").value); busy(e.target, false);
      if (!(r && r.ok)) $("#auth-err").textContent = (r && r.error) || "Wrong password";
    };
    $("#chat-filter").oninput = () => renderChats(S.chats);
    [["#in-apihash", "#btn-keys"], ["#in-phone", "#btn-phone"], ["#in-code", "#btn-code"], ["#in-pass", "#btn-pass"]]
      .forEach(([i, b]) => $(i).addEventListener("keydown", (e) => { if (e.key === "Enter") $(b).click(); }));
    $$("[data-open]").forEach((a) => a.onclick = (e) => { e.preventDefault(); call("open_url", a.dataset.open); });
  }

  // ------------------------------------------------------------------ settings (generic binding)
  const FMT = {
    s: (v) => `${v}s`, s1: (v) => `${(+v).toFixed(1)}s`, pct: (v) => `${v}%`,
    off: (v) => (+v ? `${v}s` : "off"), minoff: (v) => (+v ? `${v} min` : "never"),
    rate: (v) => (+v === 0 ? "normal" : `${+v > 0 ? "+" : ""}${v}%`),
  };
  const readInput = (el) => {
    const t = el.dataset.type;
    if (t === "bool") return el.checked;
    if (t === "int") return parseInt(el.value, 10) || 0;
    if (t === "float") return parseFloat(el.value) || 0;
    if (t === "list") return el.value.split(",").map((w) => w.trim()).filter(Boolean);
    return el.value;
  };

  function syncSettingsForm() {
    const s = S.settings;
    $$("[data-key]").forEach((el) => {
      const v = s[el.dataset.key];
      if (v === undefined || document.activeElement === el) return;
      if (el.dataset.type === "bool") el.checked = !!v;
      else if (el.dataset.type === "list") el.value = (v || []).join(", ");
      else el.value = v ?? "";
    });
    $$("[data-show]").forEach((el) => { const v = s[el.dataset.show]; el.textContent = el.dataset.fmt ? FMT[el.dataset.fmt](v) : v; });
    $$("[data-when]").forEach((el) => { const [k, v] = el.dataset.when.split("="); el.hidden = String(s[k]) !== v; });
    $$("[data-hotkey]").forEach((el) => { if (!el.classList.contains("capturing")) el.value = s[el.dataset.hotkey] || "Off"; });
    const thr = `${lvlOf(+s.silence_rms || 80) * 100}%`;
    $("#sens-thr").style.left = thr; $("#sens-thr2").style.left = thr;
    $("#save-dir").textContent = s.save_dir || "Downloads\\" + NAME() + " (default)";
    applyLook();
  }

  let saveTimer = null, pending = {};
  function save(changes) {
    Object.assign(S.settings, changes);
    Object.assign(pending, changes);
    syncSettingsForm(); renderTele(); renderName();
    clearTimeout(saveTimer);
    saveTimer = setTimeout(async () => {
      const batch = pending; pending = {};
      const r = await call("update_settings", batch);
      if (r) { S.settings = Object.assign(S.settings, r); syncSettingsForm(); }
      if ("wake_words" in batch) checkWake();
    }, 280);
  }

  async function checkWake() {
    const unknown = await call("check_words", S.settings.wake_words || []);
    const el = $("#wake-check");
    if (unknown && unknown.length) {
      el.className = "hint warn";
      el.textContent = `The speech model doesn't know: ${unknown.join(", ")}. These words can't trigger it. Try a common English word.`;
    } else { el.className = "hint"; el.textContent = "All wake words are recognizable."; }
  }

  async function loadVoices() {
    const v = (await call("voices")) || (/demo/.test(location.search) ? {
      neural: { ar: [["ar-EG-SalmaNeural", "Salma · Egyptian (female)"], ["ar-EG-ShakirNeural", "Shakir · Egyptian (male)"]],
                en: [["en-US-AriaNeural", "Aria · US (female)"], ["en-US-GuyNeural", "Guy · US (male)"]] },
      windows: [{ name: "Microsoft Zira Desktop", lang: "en-US" }] } : null);
    if (!v) return;
    const fill = (sel, list) => { sel.innerHTML = list.map(([id, label]) => `<option value="${id}">${esc(label)}</option>`).join(""); };
    fill($("#v-ar"), v.neural.ar); fill($("#v-en"), v.neural.en);
    $("#v-win").innerHTML = `<option value="">System default</option>` + v.windows.map((w) => `<option value="${esc(w.name)}">${esc(w.name)} (${esc(w.lang)})</option>`).join("");
    syncSettingsForm();
  }

  async function openDrawer(tab) {
    $("#drawer").classList.add("open");
    if (tab) selectTab(tab);
    const dev = await call("devices");
    if (dev) {
      const fill = (sel, list, cur, def) => {
        sel.innerHTML = `<option value="">System default (${esc(def || "")})</option>` + list.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join("");
        sel.value = cur == null ? "" : String(cur);
      };
      fill($("#s-in"), dev.inputs, S.settings.input_device, dev.default_in);
      fill($("#s-out"), dev.outputs, S.settings.output_device, dev.default_out);
    }
    $("#s-autostart").checked = !!(await call("get_autostart"));
    const keys = await call("get_keys");
    if (keys) $("#l-apiid").textContent = keys.api_id || "—";
    syncProxy();
    syncSettingsForm();
    if (!loadVoices.done) { loadVoices.done = true; loadVoices(); }
    checkWake();
  }

  function selectTab(name) {
    $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
    $$(".drawer .tab").forEach((t) => t.classList.toggle("on", t.dataset.tab === name));
  }

  function syncProxy() {
    const s = S.settings;
    $("#px-type").value = s.proxy_type || "none";
    $("#px-host").value = s.proxy_host || ""; $("#px-port").value = s.proxy_port || "";
    $("#px-user").value = s.proxy_user || ""; $("#px-pass").value = s.proxy_pass || ""; $("#px-secret").value = s.proxy_secret || "";
    proxyFields();
  }
  function proxyFields() {
    const t = $("#px-type").value;
    $("#px-fields").hidden = t === "none";
    $('[data-px="auth"]').hidden = t === "mtproxy";
    $('[data-px="secret"]').hidden = t !== "mtproxy";
  }

  function keyCombo(e) {
    const mods = [];
    if (e.ctrlKey) mods.push("Ctrl");
    if (e.altKey) mods.push("Alt");
    if (e.shiftKey) mods.push("Shift");
    if (e.metaKey) mods.push("Win");
    const c = e.code;
    let key = null;
    if (/^Key[A-Z]$/.test(c)) key = c.slice(3);
    else if (/^Digit\d$/.test(c)) key = c.slice(5);
    else if (/^F\d{1,2}$/.test(c)) key = c;
    else key = { Space: "Space", Enter: "Enter", Tab: "Tab", Insert: "Insert", Delete: "Delete", Home: "Home", End: "End",
      PageUp: "PageUp", PageDown: "PageDown", ArrowUp: "Up", ArrowDown: "Down", ArrowLeft: "Left", ArrowRight: "Right",
      Backquote: "`", Minus: "-", Equal: "=", BracketLeft: "[", BracketRight: "]", Semicolon: ";", Quote: "'", Comma: ",",
      Period: ".", Slash: "/", Backslash: "\\", Pause: "Pause" }[c] || null;
    if (!key || !mods.length) return null;
    return [...mods, key].join("+");
  }

  function wireSettings() {
    $("#btn-settings").onclick = () => openDrawer();
    $("#btn-drawer-close").onclick = () => $("#drawer").classList.remove("open");
    $$("#tabs button").forEach((b) => b.onclick = () => selectTab(b.dataset.tab));

    $$("[data-key]").forEach((el) => {
      const live = el.type === "range" || el.type === "checkbox" || el.tagName === "SELECT";
      el.addEventListener(live ? (el.type === "range" ? "input" : "change") : "change", () => save({ [el.dataset.key]: readInput(el) }));
    });
    $("#s-in").onchange = (e) => save({ input_device: e.target.value === "" ? null : +e.target.value });
    $("#s-out").onchange = (e) => save({ output_device: e.target.value === "" ? null : +e.target.value });
    $("#s-autostart").onchange = async (e) => {
      const ok = await call("set_autostart", e.target.checked);
      toast(ok ? (e.target.checked ? `${NAME()} will start with Windows` : "Start-up entry removed") : "Could not change start-up setting", ok ? "info" : "error");
    };

    // accents
    const sw = $("#swatches");
    Object.entries(ACCENTS).forEach(([k, [r, g, b]]) => {
      const btn = document.createElement("button");
      btn.className = "swatch"; btn.dataset.acc = k; btn.title = k;
      btn.style.background = `radial-gradient(circle at 35% 35%, #fff8, rgb(${r},${g},${b}) 55%)`;
      btn.onclick = () => save({ accent: k });
      sw.appendChild(btn);
    });
    $("#btn-name-wake").onclick = () => {
      const n = NAME().toLowerCase();
      const words = [n, `hey ${n}`, ...(S.settings.wake_words || [])].filter((w, i, a) => a.indexOf(w) === i);
      save({ wake_words: words });
      toast(`Wake words: ${words.slice(0, 3).join(", ")}`);
    };

    // pause controls
    $$("[data-pause]").forEach((b) => b.onclick = async () => {
      const m = +b.dataset.pause;
      await call("pause", m || null);
      $("#pause-pop").hidden = true;
      toast(m ? `Listening paused for ${m >= 60 ? m / 60 + " h" : m + " min"}` : "Listening paused until you resume");
    });
    const resume = async () => { await call("resume"); $("#pause-pop").hidden = true; toast("Listening resumed"); };
    $("#btn-resume").onclick = resume;
    $("#pop-resume").onclick = resume;

    // hotkey capture
    $$("[data-hotkey]").forEach((el) => {
      el.onfocus = () => { el.classList.add("capturing"); el.value = "Press keys…"; };
      el.onblur = () => { el.classList.remove("capturing"); syncSettingsForm(); };
      el.onkeydown = (e) => {
        e.preventDefault(); e.stopPropagation();
        if (e.key === "Escape") { el.blur(); return; }
        if (e.key === "Backspace" || e.key === "Delete") { save({ [el.dataset.hotkey]: "" }); el.blur(); return; }
        const combo = keyCombo(e);
        if (combo) { save({ [el.dataset.hotkey]: combo }); el.blur(); }
      };
    });

    // replies / media
    $("#btn-tts-test").onclick = () => call("speak_text", /[؀-ۿ]/.test(NAME()) ? `أنا ${NAME()}، جاهز.` : `مرحبا، أنا ${NAME()}. Hello, I'm ${NAME()}, ready when you are.`);
    $("#btn-open-dir").onclick = () => call("open_save_dir");
    $("#btn-pick-dir").onclick = async () => { const d = await call("pick_folder"); if (d) save({ save_dir: d }); };
    $("#btn-reset-dir").onclick = () => save({ save_dir: "" });

    // connection
    $("#btn-ping").onclick = async (e) => {
      e.target.disabled = true; const r = await call("test_connection"); e.target.disabled = false;
      toast(r && r.ok ? `Connected · ${r.ms} ms round trip` : `Connection failed: ${(r && r.error) || "unknown"}`, r && r.ok ? "info" : "error");
    };
    $("#btn-sendtest").onclick = async (e) => {
      e.target.disabled = true; const r = await call("send_test"); e.target.disabled = false;
      toast(r && r.ok ? "Test message sent" : `Failed: ${(r && r.error) || "unknown"}`, r && r.ok ? "info" : "error");
    };
    $("#px-type").onchange = proxyFields;
    $("#btn-px-apply").onclick = () => {
      const t = $("#px-type").value;
      if (t !== "none" && (!$("#px-host").value.trim() || !(+$("#px-port").value))) { toast("Enter host and port", "warn"); return; }
      save({ proxy_type: t, proxy_host: $("#px-host").value.trim(), proxy_port: +$("#px-port").value || 0,
        proxy_user: $("#px-user").value, proxy_pass: $("#px-pass").value, proxy_secret: $("#px-secret").value.trim() });
    };
    $("#btn-keys-save").onclick = async () => {
      const id = $("#k-id").value.trim(), hash = $("#k-hash").value.trim();
      if (!/^\d+$/.test(id) || hash.length < 16) { toast("Check api_id (digits) and api_hash", "warn"); return; }
      if (!confirm("Change API keys and reconnect?")) return;
      await call("set_keys", id, hash); $("#l-apiid").textContent = id; toast("Keys saved, reconnecting…");
    };
    $("#btn-change-chat").onclick = async () => {
      $("#drawer").classList.remove("open");
      const list = await call("list_chats");
      if (list) { S.localStep = "chat"; S.auth.chats = list; showAuth(); }
    };
    $("#btn-logout").onclick = async () => {
      if (!confirm("Log out of Telegram on this PC? You will need to link again.")) return;
      $("#drawer").classList.remove("open");
      await call("logout");
    };
  }

  // ------------------------------------------------------------------ controls
  function wireControls() {
    $("#btn-talk").onclick = () => call("ptt");
    $("#btn-mic").onclick = (e) => {
      e.stopPropagation();
      const pop = $("#pause-pop"), r = $("#btn-mic").getBoundingClientRect();
      pop.hidden = !pop.hidden;
      if (!pop.hidden) {
        pop.style.left = `${Math.max(8, r.left + r.width / 2 - 115)}px`;
        pop.style.top = `${r.top - pop.offsetHeight - 10}px`;
      }
    };
    document.addEventListener("click", (e) => { if (!e.target.closest("#pause-pop")) $("#pause-pop").hidden = true; });
    $("#btn-min").onclick = () => call("win_minimize");
    $("#btn-max").onclick = () => call("win_toggle_max");
    $(".titlebar").addEventListener("dblclick", (e) => { if (!e.target.closest("button")) call("win_toggle_max"); });
    $("#btn-tray").onclick = () => call("win_hide");
    $("#btn-close").onclick = () => call("win_hide");
    document.addEventListener("keydown", (e) => {
      const typing = /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName);
      if (e.key === "F11") { e.preventDefault(); call("win_fullscreen"); return; }
      if (e.key === "Escape") {
        if (!$("#lightbox").hidden) { $("#lightbox").hidden = true; return; }
        if (document.body.classList.contains("fs")) call("win_fullscreen");
        $("#drawer").classList.remove("open"); $("#pause-pop").hidden = true;
        if (S.localStep === "chat") { S.localStep = null; showAuth(); }
      }
      if (e.code === "Space" && !typing && $("#auth").hidden && $("#lightbox").hidden) { e.preventDefault(); call("ptt"); }
    });
  }

  // ------------------------------------------------------------------ meters
  const vu = $("#vu");
  for (let i = 0; i < 28; i++) vu.appendChild(document.createElement("i"));
  const vuBars = [...vu.children];
  const scope = $("#scope"), sc = scope.getContext("2d");
  const outHist = new Array(120).fill(0);

  function drawMeters() {
    const lit = Math.round(S.inS * 28);
    vuBars.forEach((b, i) => { b.className = i < lit ? (i > 22 ? "hot" : "on") : ""; b.style.height = `${30 + (i / 27) * 70}%`; });
    $("#t-level").textContent = `${Math.round(S.inS * 100)}%`;
    $("#sens-live").style.width = `${S.inS * 100}%`;
    $("#sens-live2").style.width = `${S.inS * 100}%`;
    const dpr = devicePixelRatio || 1, r = scope.getBoundingClientRect();
    if (scope.width !== Math.round(r.width * dpr)) { scope.width = Math.round(r.width * dpr); scope.height = Math.round(r.height * dpr); }
    outHist.push(S.outS); outHist.shift();
    const w = scope.width, h = scope.height;
    sc.clearRect(0, 0, w, h);
    sc.strokeStyle = "rgba(120,200,255,.12)"; sc.lineWidth = 1;
    sc.beginPath(); sc.moveTo(0, h / 2); sc.lineTo(w, h / 2); sc.stroke();
    sc.strokeStyle = "#6effd6"; sc.lineWidth = 1.5 * dpr; sc.shadowColor = "#6effd6"; sc.shadowBlur = 8;
    sc.beginPath();
    outHist.forEach((v, i) => {
      const x = (i / (outHist.length - 1)) * w;
      const y = h / 2 + Math.sin(i * 1.7 + performance.now() / 90) * v * h * .42;
      i ? sc.lineTo(x, y) : sc.moveTo(x, y);
    });
    sc.stroke(); sc.shadowBlur = 0;
  }

  // ------------------------------------------------------------------ background field
  const field = $("#field"), fc = field.getContext("2d");
  let dust = [];
  function sizeField() {
    const dpr = devicePixelRatio || 1;
    field.width = innerWidth * dpr; field.height = innerHeight * dpr;
    dust = Array.from({ length: 90 }, () => ({ x: Math.random(), y: Math.random(), z: Math.random(), v: .2 + Math.random() * .8 }));
  }
  function drawField(t) {
    const w = field.width, h = field.height, dpr = devicePixelRatio || 1, calm = !!S.settings.reduce_motion;
    fc.clearRect(0, 0, w, h);
    const hz = h * .62, [r, g, b] = S.col;
    fc.strokeStyle = `rgba(${r | 0},${g | 0},${b | 0},.06)`; fc.lineWidth = 1;
    for (let i = -14; i <= 14; i++) { fc.beginPath(); fc.moveTo(w / 2 + i * w * .02, hz); fc.lineTo(w / 2 + i * w * .16, h); fc.stroke(); }
    const off = calm ? 0 : (t / 4000) % 1;
    for (let k = 0; k < 12; k++) {
      const p = (k + off) / 12, y = hz + (h - hz) * p * p;
      fc.globalAlpha = p; fc.beginPath(); fc.moveTo(0, y); fc.lineTo(w, y); fc.stroke();
    }
    fc.globalAlpha = 1;
    dust.forEach((d, i) => {
      if (calm && i > 30) return;
      if (!calm) { d.y -= d.v * .00025 * (1 + S.energy * 3); if (d.y < 0) { d.y = 1; d.x = Math.random(); } }
      fc.fillStyle = `rgba(${r | 0},${g | 0},${b | 0},${.15 + d.z * .45})`;
      fc.fillRect(d.x * w, d.y * h, (1 + d.z * 1.6) * dpr, (1 + d.z * 1.6) * dpr);
    });
  }

  // ------------------------------------------------------------------ the orb
  const orb = $("#orb"), oc = orb.getContext("2d");
  const parts = Array.from({ length: 110 }, () => ({ a: Math.random() * Math.PI * 2, r: .5 + Math.random() * .8, s: (.2 + Math.random()) * (Math.random() < .5 ? -1 : 1), z: Math.random() }));
  const ripples = [];
  let lastRipple = 0;

  function sizeOrb() {
    const dpr = devicePixelRatio || 1, r = orb.getBoundingClientRect();
    orb.width = Math.max(1, r.width * dpr); orb.height = Math.max(1, r.height * dpr);
  }
  function rgba(a) { const [r, g, b] = S.col; return `rgba(${r | 0},${g | 0},${b | 0},${a})`; }
  function arc(cx, cy, r, a0, a1, w, style, blur = 0) {
    oc.beginPath(); oc.arc(cx, cy, r, a0, a1); oc.lineWidth = w; oc.strokeStyle = style;
    oc.shadowBlur = blur; oc.shadowColor = style; oc.stroke(); oc.shadowBlur = 0;
  }

  function drawOrb(t) {
    const w = orb.width, h = orb.height, dpr = devicePixelRatio || 1;
    const cx = w / 2, cy = h / 2, R = Math.min(w, h) * .4;
    const lvl = S.state === "speaking" ? S.outS : S.inS;
    const E = S.energy, T = t / 1000, calm = !!S.settings.reduce_motion;
    oc.clearRect(0, 0, w, h);
    const halo = oc.createRadialGradient(cx, cy, R * .2, cx, cy, R * 1.7);
    halo.addColorStop(0, rgba(.16 + E * .14 + lvl * .2)); halo.addColorStop(1, "rgba(0,0,0,0)");
    oc.fillStyle = halo; oc.fillRect(0, 0, w, h);
    oc.globalCompositeOperation = "lighter";

    oc.save(); oc.translate(cx, cy); oc.rotate(T * .05);
    for (let i = 0; i < 180; i++) {
      const major = i % 15 === 0, a = (i / 180) * Math.PI * 2;
      const r0 = R * 1.08, r1 = r0 + (major ? R * .07 : R * .028);
      oc.strokeStyle = rgba(major ? .55 : .18); oc.lineWidth = (major ? 1.6 : 1) * dpr;
      oc.beginPath(); oc.moveTo(Math.cos(a) * r0, Math.sin(a) * r0); oc.lineTo(Math.cos(a) * r1, Math.sin(a) * r1); oc.stroke();
    }
    oc.restore();

    const segs = 36, rot = -T * (.12 + E * .35);
    for (let i = 0; i < segs; i++) {
      const a0 = rot + (i / segs) * Math.PI * 2, len = (Math.PI * 2 / segs) * .62;
      const bright = (Math.sin(i * 1.3 + T * 2) + 1) / 2;
      arc(cx, cy, R * .94, a0, a0 + len, (2 + bright * 2) * dpr, rgba(.18 + bright * .45));
    }

    const bs = S.state === "waiting" ? 1.6 : S.state === "sending" ? 2.4 : S.state === "connecting" ? 1.2 : .35;
    for (let k = 0; k < 3; k++) {
      const a0 = T * bs + k * (Math.PI * 2 / 3);
      arc(cx, cy, R * .82, a0, a0 + .7, 2.2 * dpr, rgba(.75), calm ? 0 : 14 * dpr);
      arc(cx, cy, R * .78, -a0 * .7, -a0 * .7 + .25, 1.2 * dpr, rgba(.4));
    }

    if (S.state === "sending" || S.state === "connecting") {
      const head = T * 5.5;
      for (let i = 0; i < 26; i++) {
        const a = head - i * .045;
        arc(cx, cy, R * .94, a - .05, a, (5 - i * .15) * dpr, rgba(Math.max(0, .9 - i * .035)), calm ? 0 : 18 * dpr);
      }
    }

    if (S.state === "recording") {
      const p = S.followup ? 1 : Math.min(1, S.rec / (S.recMax || 20));
      arc(cx, cy, R * 1.22, -Math.PI / 2, -Math.PI / 2 + p * Math.PI * 2, 3 * dpr, rgba(.95), 18 * dpr);
      arc(cx, cy, R * 1.22, -Math.PI / 2 + p * Math.PI * 2, Math.PI * 1.5, 1 * dpr, rgba(.15));
    }

    if (S.state === "speaking" && S.outS > .25 && t - lastRipple > 160) { ripples.push({ r: R * .5, a: .55 * S.outS + .2 }); lastRipple = t; }
    for (let i = ripples.length - 1; i >= 0; i--) {
      const rp = ripples[i]; rp.r += R * .012; rp.a *= .965;
      arc(cx, cy, rp.r, 0, Math.PI * 2, 1.4 * dpr, rgba(rp.a));
      if (rp.a < .02 || rp.r > R * 1.6) ripples.splice(i, 1);
    }

    const base = R * .6, amp = R * (.012 + lvl * .2 + E * .02);
    for (let layer = 0; layer < (calm ? 1 : 3); layer++) {
      oc.beginPath();
      const N = calm ? 90 : 180;
      for (let i = 0; i <= N; i++) {
        const a = (i / N) * Math.PI * 2;
        const n = Math.sin(a * 3 + T * 1.9 + layer) * .5 + Math.sin(a * 7 - T * 2.7 + layer * 2) * .3 + Math.sin(a * 13 + T * 4.1) * .2 * lvl * 3;
        const r = base + layer * R * .025 + n * amp;
        const x = cx + Math.cos(a) * r, y = cy + Math.sin(a) * r;
        i ? oc.lineTo(x, y) : oc.moveTo(x, y);
      }
      oc.closePath();
      oc.lineWidth = (layer === 0 ? 2 : 1) * dpr;
      oc.strokeStyle = rgba(layer === 0 ? .7 : .3);
      oc.shadowColor = rgba(1); oc.shadowBlur = calm ? 0 : (layer === 0 ? 22 : 8) * dpr;
      oc.stroke(); oc.shadowBlur = 0;
    }

    const np = calm ? 40 : parts.length;
    for (let i = 0; i < np; i++) {
      const p = parts[i];
      p.a += p.s * .004 * (1 + E * 4 + lvl * 6);
      const rr = R * p.r * (1 + lvl * .08 * Math.sin(T * 6 + p.z * 10));
      const x = cx + Math.cos(p.a) * rr, y = cy + Math.sin(p.a) * rr * (.92 + p.z * .08);
      oc.fillStyle = rgba(.15 + p.z * .55);
      const s = (0.8 + p.z * 1.8) * dpr;
      oc.fillRect(x - s / 2, y - s / 2, s, s);
    }

    oc.setLineDash([4 * dpr, 6 * dpr]);
    arc(cx, cy, R * .36, T * .8, T * .8 + Math.PI * 2, 1 * dpr, rgba(.35));
    oc.setLineDash([]);
    arc(cx, cy, R * .3, -T * 1.4, -T * 1.4 + Math.PI * 1.2, 1.4 * dpr, rgba(.6));

    const cr = R * (.24 + lvl * .07 + Math.sin(T * 2.2) * .008);
    const core = oc.createRadialGradient(cx, cy, 0, cx, cy, cr * 1.9);
    core.addColorStop(0, "rgba(255,255,255,.95)"); core.addColorStop(.18, rgba(.95));
    core.addColorStop(.5, rgba(.28)); core.addColorStop(1, "rgba(0,0,0,0)");
    oc.fillStyle = core; oc.beginPath(); oc.arc(cx, cy, cr * 1.9, 0, Math.PI * 2); oc.fill();

    oc.save(); oc.beginPath(); oc.arc(cx, cy, cr, 0, Math.PI * 2); oc.clip();
    oc.strokeStyle = "rgba(255,255,255,.12)"; oc.lineWidth = 1 * dpr;
    const hs = cr / 4;
    for (let yy = -cr; yy < cr; yy += hs * .866) {
      for (let xx = -cr; xx < cr; xx += hs * 1.5) {
        const ox = (Math.round(yy / (hs * .866)) % 2) * hs * .75;
        oc.beginPath();
        for (let k = 0; k < 6; k++) { const a = k * Math.PI / 3; oc.lineTo(cx + xx + ox + Math.cos(a) * hs * .45, cy + yy + Math.sin(a) * hs * .45); }
        oc.closePath(); oc.stroke();
      }
    }
    oc.restore();
    oc.globalCompositeOperation = "source-over";
  }

  // ------------------------------------------------------------------ main loop
  let last = 0;
  function frame(t) {
    requestAnimationFrame(frame);
    if (document.hidden) return;
    const fps = S.settings.reduce_motion ? 30 : 60;
    if (t - last < 1000 / fps - 2) return;
    const dt = Math.min(250, t - last || 16);
    last = t;
    const k = (ms) => 1 - Math.exp(-dt / ms);
    const target = COLORS[S.state] || COLORS.idle;
    S.col = S.col.map((v, i) => v + (target[i] - v) * k(220));
    document.documentElement.style.setProperty("--c", S.col.map((v) => v | 0).join(","));
    S.energy += ((ENERGY[S.state] ?? .3) - S.energy) * k(300);
    S.inS += (S.inL - S.inS) * k(S.inL > S.inS ? 25 : 120);
    S.outS += (S.outL - S.outS) * k(S.outL > S.outS ? 25 : 140);
    drawField(t); drawOrb(t); drawMeters();
  }

  setInterval(() => {
    const now = new Date();
    $("#clock").textContent = `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
    $("#t-uptime").textContent = hms(Math.max(0, Date.now() / 1000 - (S.stats.started || Date.now() / 1000)));
  }, 500);

  // ------------------------------------------------------------------ engine events
  const FOOT = {
    idle: "Neural link standing by", standby: "Microphone closed", recording: "Capturing voice input",
    sending: "Uplink in progress", waiting: "Awaiting downlink", speaking: "Playing response", connecting: "Negotiating secure channel", auth: "Authentication required",
  };

  function handle(ev) {
    switch (ev.type) {
      case "tick":
        S.inL = ev.in || 0; S.outL = ev.out || 0;
        if (ev.block_changed) { S.block = ev.block || null; renderBlock(); }
        if (ev.stats) { S.stats = ev.stats; renderTele(); }
        if (ev.rec != null) { S.rec = ev.rec; S.recMax = ev.rec_max; S.followup = !!ev.followup; $("#rec-fill").style.width = `${Math.min(100, ev.rec / ev.rec_max * 100)}%`; renderReadout(); }
        if (ev.wait != null) { S.wait = ev.wait; S.remote = ev.remote; if (S.state === "waiting") renderReadout(); }
        if (ev.state) { setState(ev.state); $("#foot-msg").textContent = FOOT[ev.state] || ""; }
        break;
      case "remote": S.remote = ev.action; if (S.state === "waiting") renderReadout(); break;
      case "auth": S.auth = ev.auth; if (!["choose", "qr"].includes(ev.auth.step) && S.localStep !== "chat") S.localStep = null; showAuth(); break;
      case "feed": addFeed(ev.item); break;
      case "feed_update": updateFeed(ev.id, ev.changes); break;
      case "toast": toast(ev.text, ev.kind); break;
      case "account": S.account = ev.account; renderTele(); break;
      case "target": S.target = ev.target; renderTele(); break;
      case "link": setLink(ev.link); break;
      case "settings": S.settings = ev.settings; renderTele(); renderName(); syncSettingsForm(); break;
      case "hotkeys": setHotkeys(ev.hotkeys); break;
      case "download": $("#state-sub").textContent = `Downloading speech model… ${ev.pct}%`; break;
      case "window":
        if (ev.fullscreen && !document.body.classList.contains("fs")) toast("Full screen · press F11 or Esc to exit");
        document.body.classList.toggle("fs", !!ev.fullscreen); document.body.classList.toggle("maxed", !!ev.maximized);
        break;
    }
  }
  window.__onEngine = (batch) => { (Array.isArray(batch) ? batch : [batch]).forEach((e) => { try { handle(e); } catch (err) { console.error(err); } }); };

  function applySnapshot(snap) {
    S.settings = snap.settings || {};
    S.auth = snap.auth || S.auth;
    S.account = snap.account; S.target = snap.target; S.stats = snap.stats || S.stats;
    S.block = snap.block || null;
    $("#ver").textContent = `v${snap.version || "1.0"}`;
    $("#t-model").textContent = (snap.model || "").replace("vosk-model-", "").replace(/-\d.*$/, "") || "—";
    setLink(snap.link);
    setHotkeys(snap.hotkeys);
    (snap.feed || []).forEach((it) => addFeed(it, false));
    setState(snap.state); $("#foot-msg").textContent = FOOT[snap.state] || "";
    renderTele(); renderName(); syncSettingsForm(); showAuth();
  }

  // ------------------------------------------------------------------ boot
  async function boot() {
    const lines = [["INITIALIZING CORE", 180], ["LOADING ACOUSTIC MODEL", 260], ["CALIBRATING INPUT ARRAY", 200], ["OPENING SECURE UPLINK", 240], ["SYNCHRONIZING COMMS", 160]];
    const box = $("#boot-lines");
    for (let i = 0; i < lines.length; i++) {
      const [txt, ms] = lines[i];
      const row = document.createElement("div");
      row.textContent = `> ${txt} `.padEnd(34, ".");
      box.appendChild(row);
      $("#boot-fill").style.width = `${((i + 1) / lines.length) * 100}%`;
      await new Promise((r) => setTimeout(r, ms));
      row.innerHTML += ' <span class="ok">OK</span>';
    }
    const fin = document.createElement("div"); fin.innerHTML = `<span class="ok">&gt; ${esc(NAME().toUpperCase())} ONLINE</span>`; box.appendChild(fin);
    await new Promise((r) => setTimeout(r, 320));
    $("#boot").classList.add("done");
    S.booted = true;
  }

  function resize() { sizeField(); sizeOrb(); }
  addEventListener("resize", resize);
  resize();
  wireAuth(); wireSettings(); wireControls(); wireLightbox();
  requestAnimationFrame(frame);
  boot();

  async function connect() { const snap = await call("hello"); if (snap) applySnapshot(snap); }
  if (window.pywebview && window.pywebview.api) connect();
  else window.addEventListener("pywebviewready", connect);

  // Browser preview without Python: ?demo
  if (/demo/.test(location.search)) {
    const q = new URLSearchParams(location.search);
    const demoState = q.get("state") || "idle";
    applySnapshot({ state: demoState, link: "online", auth: { step: "ready" }, account: { name: "Demo User", username: "" }, target: { name: "Instinct" },
      settings: { assistant_name: q.get("name") || "Instinct", accent: q.get("accent") || "cyan", wake_words: ["instinct", "hey instinct"], silence_rms: 80, silence_seconds: 1, max_record_seconds: 20, no_speech_timeout: 6, follow_up_seconds: 5,
        mic_enabled: true, beep: true, autoplay: true, chime_volume: 60, reply_volume: 100, tts_engine: "neural", tts_rate: 0, show_images: true, auto_sleep_minutes: 0, quiet_start: "00:00", quiet_end: "08:00", pause_on_lock: true, voice_commands: true, hotkey_talk: "Ctrl+Shift+Space", hotkey_mute: "Ctrl+Shift+M" },
      hotkeys: { hotkey_talk: { combo: "Ctrl+Shift+Space", ok: true }, hotkey_mute: { combo: "Ctrl+Shift+M", ok: true } },
      stats: { tx: 3, rx: 2, started: Date.now() / 1000 - 754 }, model: "vosk-model-small-en-us-0.15", version: "1.1.0",
      feed: [
        { id: "a", dir: "out", kind: "voice", dur: 3.4, ts: Date.now() / 1000 - 60, status: "sent", peaks: Array.from({ length: 56 }, () => Math.random()) },
        { id: "b", dir: "in", kind: "text", ts: Date.now() / 1000 - 50, text: "الصورة جاهزة، مربعة 1200×1200." },
        { id: "c", dir: "in", kind: "image", ts: Date.now() / 1000 - 49, name: "sample.jpg", size: 245000, thumb: "data:image/svg+xml;base64," + btoa('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400"><defs><linearGradient id="g"><stop offset="0" stop-color="#0af"/><stop offset="1" stop-color="#a0f"/></linearGradient></defs><rect width="400" height="400" fill="url(#g)"/><text x="200" y="210" font-size="48" text-anchor="middle" fill="#fff" font-family="sans-serif">SAMPLE</text></svg>') },
        { id: "d", dir: "in", kind: "file", ts: Date.now() / 1000 - 40, name: "campaign-brief.pdf", size: 1820000, mime: "application/pdf" },
      ] });
    S.rec = 3.2; S.wait = 7; S.remote = "recording"; renderReadout();
    setInterval(() => {
      const t = Date.now();
      S.inL = demoState === "recording" ? .45 + Math.abs(Math.sin(t / 230)) * .4 : .12 + Math.abs(Math.sin(t / 600)) * .1;
      S.outL = demoState === "speaking" ? .4 + Math.abs(Math.sin(t / 170)) * .5 : 0;
    }, 60);
    if (q.get("tab") || q.get("noboot") || q.get("auth")) { S.booted = true; $("#boot").style.display = "none"; }
    if (q.get("tab")) openDrawer(q.get("tab"));
    if (q.get("auth")) {
      $("#boot").classList.add("done");
      const qr = "data:image/svg+xml;base64," + btoa('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 29 29" shape-rendering="crispEdges">' +
        Array.from({ length: 29 * 29 }, (_, i) => { const x = i % 29, y = (i / 29) | 0; const finder = (a, b) => x >= a && x < a + 7 && y >= b && y < b + 7 && !(x > a && x < a + 6 && y > b && y < b + 6 && !(x > a + 1 && x < a + 5 && y > b + 1 && y < b + 5));
          const on = finder(0, 0) || finder(22, 0) || finder(0, 22) || (!(x < 8 && y < 8) && !(x > 20 && y < 8) && !(x < 8 && y > 20) && ((x * 7 + y * 13 + x * y) % 5 < 2));
          return on ? `<rect x="${x}" y="${y}" width="1" height="1"/>` : ""; }).join("") + "</svg>");
      S.auth = { step: q.get("auth"), qr }; showAuth();
    }
  }
})();
