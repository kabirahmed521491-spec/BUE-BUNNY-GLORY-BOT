import json
import os
import re
import subprocess
import sys
import threading
import time
from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
KEYS_FILE = os.path.join(BASE_DIR, "api_keys_db.json")
ADMIN_KEY = "BLUEBUNNY123"

DEFAULT_DB = {
    "approved": {
        "BLUEBUNNY123": "Walid (Admin)",
        "MY_CUSTOM_KEY": "Walid_VIP",
    },
    "pending": [],
}

SESSIONS = {}
LOCK = threading.Lock()
DB_LOCK = threading.Lock()
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\[\d+(?:;\d+)*m|\[0m")


def save_db_unlocked(data):
    tmp_file = KEYS_FILE + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp_file, KEYS_FILE)


def load_db():
    with DB_LOCK:
        if not os.path.exists(KEYS_FILE):
            fresh = json.loads(json.dumps(DEFAULT_DB))
            save_db_unlocked(fresh)
            return fresh
        try:
            with open(KEYS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raw = {}
            approved_raw = raw.get("approved")
            if not isinstance(approved_raw, dict):
                approved_raw = {}
            approved = {}
            for k, v in approved_raw.items():
                ck = str(k).strip()
                if ck:
                    approved[ck] = str(v).strip() if v else "User"
            approved.setdefault(ADMIN_KEY, "Walid (Admin)")
            approved.setdefault("MY_CUSTOM_KEY", "Walid_VIP")

            pending_raw = raw.get("pending")
            pending = []
            if isinstance(pending_raw, list):
                for item in pending_raw:
                    if isinstance(item, dict):
                        dk = str(item.get("desired_key", "")).strip()
                        nm = str(item.get("name", "")).strip()
                        tm = str(item.get("time", "")).strip() or time.strftime("%Y-%m-%d %H:%M:%S")
                        if dk and nm and dk not in approved:
                            pending.append({"name": nm, "desired_key": dk, "time": tm})
            cleaned = {"approved": approved, "pending": pending}
            save_db_unlocked(cleaned)
            return cleaned
        except Exception:
            return json.loads(json.dumps(DEFAULT_DB))


def save_db(data):
    with DB_LOCK:
        save_db_unlocked(data)


def clean_text(s: str) -> str:
    s = ANSI_RE.sub("", s)
    return s.replace("\x1b", "").replace("\r", "")


def reset_fresh_session(key: str):
    with LOCK:
        old = SESSIONS.get(key)
        if old and old.get("proc") is not None:
            try:
                if old["proc"].poll() is None:
                    old["proc"].terminate()
            except Exception:
                pass
        SESSIONS[key] = {"proc": None, "logs": []}
        return SESSIONS[key]


def append_log(key: str, line: str):
    cleaned = clean_text(line)
    with LOCK:
        sess = SESSIONS.setdefault(key, {"proc": None, "logs": []})
        sess["logs"].append(cleaned)
        if len(sess["logs"]) > 500:
            del sess["logs"][: len(sess["logs"]) - 500]


def reader_thread(key: str, proc):
    try:
        if proc.stdout:
            for raw in iter(proc.stdout.readline, ""):
                if not raw:
                    break
                append_log(key, raw.rstrip("\n"))
    finally:
        with LOCK:
            sess = SESSIONS.get(key)
            if sess and sess.get("proc") is proc:
                sess["proc"] = None
        append_log(key, "[Process ended]")


def get_req_key(data=None) -> str:
    data = data or {}
    val = (
        request.headers.get("X-Access-Key")
        or data.get("key")
        or request.form.get("key")
        or request.args.get("key")
        or ""
    )
    return str(val).strip()


def verify_user(key: str):
    clean_k = str(key or "").strip()
    if not clean_k:
        return False, "", False
    db = load_db()
    if clean_k in db["approved"]:
        return True, db["approved"][clean_k], (clean_k == ADMIN_KEY)
    return False, "", False


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>BLUE BUNNY // LIQUID ENGINE</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    :root {
      --bg: #03060f;
      --glass: rgba(12, 20, 42, 0.55);
      --glass-border: rgba(125, 211, 252, 0.28);
      --cyan: #38bdf8;
      --violet: #a855f7;
      --pink: #ec4899;
      --text: #f1f5f9;
      --muted: #94a3b8;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      background: var(--bg);
      color: var(--text);
      font-family: 'Segoe UI', Consolas, sans-serif;
      padding: 22px;
      overflow-x: hidden;
      position: relative;
    }
    #cursorShadow {
      position: fixed;
      top: 0;
      left: 0;
      width: 420px;
      height: 420px;
      border-radius: 50%;
      pointer-events: none;
      transform: translate(-50%, -50%);
      background: radial-gradient(
        circle,
        rgba(56, 189, 248, 0.30) 0%,
        rgba(168, 85, 247, 0.20) 35%,
        rgba(236, 72, 153, 0.09) 60%,
        transparent 75%
      );
      filter: blur(28px);
      z-index: 0;
    }
    .blob {
      position: fixed;
      border-radius: 42% 58% 63% 37% / 45% 42% 58% 55%;
      filter: blur(60px);
      opacity: 0.35;
      z-index: 0;
      pointer-events: none;
      animation: morphBlob 14s ease-in-out infinite alternate;
    }
    .blob-1 { width: 360px; height: 360px; top: -60px; left: -60px; background: linear-gradient(135deg, #0284c7, #6366f1); }
    .blob-2 { width: 380px; height: 380px; bottom: -80px; right: -60px; background: linear-gradient(135deg, #9333ea, #ec4899); animation-delay: -5s; }
    @keyframes morphBlob {
      0% { border-radius: 42% 58% 63% 37% / 45% 42% 58% 55%; transform: translate(0, 0) rotate(0deg); }
      50% { border-radius: 64% 36% 42% 58% / 58% 62% 38% 42%; transform: translate(25px, -20px) rotate(45deg); }
      100% { border-radius: 36% 64% 55% 45% / 38% 46% 54% 62%; transform: translate(-20px, 25px) rotate(90deg); }
    }
    .wrap { position: relative; z-index: 2; }
    .brand { text-align: center; margin-bottom: 22px; }
    .brand h1 {
      margin: 0;
      font-size: 30px;
      font-weight: 900;
      letter-spacing: 3px;
      background: linear-gradient(90deg, #38bdf8, #a855f7, #ec4899, #38bdf8);
      background-size: 250% auto;
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      animation: shineText 5s linear infinite;
    }
    @keyframes shineText { to { background-position: 250% center; } }
    .brand span { font-size: 12px; color: var(--muted); letter-spacing: 2px; }
    .liquid-card {
      background: var(--glass);
      backdrop-filter: blur(18px) saturate(160%);
      -webkit-backdrop-filter: blur(18px) saturate(160%);
      border: 1px solid var(--glass-border);
      border-radius: 26px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.65), inset 0 1px 1px rgba(255, 255, 255, 0.18);
      transition: transform 0.25s ease, box-shadow 0.25s ease, border-color 0.25s ease;
    }
    .liquid-card:hover { border-color: rgba(56, 189, 248, 0.55); }
    .auth-box { max-width: 440px; margin: 34px auto; padding: 28px; }
    .auth-box h2 { margin: 0 0 6px 0; font-size: 20px; }
    .auth-box p { margin: 0 0 16px 0; font-size: 13px; color: var(--muted); }
    input {
      width: 100%;
      padding: 13px 16px;
      margin-top: 11px;
      background: rgba(4, 9, 22, 0.72);
      border: 1px solid rgba(148, 163, 184, 0.28);
      border-radius: 16px;
      color: #fff;
      font-size: 14px;
      outline: none;
      transition: all 0.25s ease;
    }
    input:focus { border-color: var(--cyan); box-shadow: 0 0 18px rgba(56, 189, 248, 0.35); }
    .liq-btn {
      position: relative;
      overflow: hidden;
      width: 100%;
      padding: 13px 20px;
      margin-top: 13px;
      border: 1px solid rgba(255, 255, 255, 0.22);
      border-radius: 22px 14px 22px 14px;
      font-weight: 800;
      font-size: 14px;
      letter-spacing: 0.6px;
      cursor: pointer;
      color: #fff;
      background: linear-gradient(120deg, #0284c7, #6366f1, #a855f7);
      background-size: 200% 200%;
      box-shadow: 0 10px 25px rgba(56, 189, 248, 0.28);
      transition: border-radius 0.35s ease, transform 0.18s ease, box-shadow 0.25s ease;
    }
    .liq-btn:hover {
      border-radius: 14px 24px 14px 24px;
      transform: translateY(-2px) scale(1.01);
      box-shadow: 0 14px 32px rgba(168, 85, 247, 0.42);
      background-position: right center;
    }
    .liq-btn:active { transform: scale(0.96); }
    .liq-btn::before {
      content: "";
      position: absolute;
      top: -50%;
      left: -60%;
      width: 45%;
      height: 200%;
      background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.35), transparent);
      transform: rotate(25deg);
      transition: left 0.55s ease;
      pointer-events: none;
    }
    .liq-btn:hover::before { left: 130%; }
    .liq-outline { background: rgba(56, 189, 248, 0.08); border: 1px solid rgba(56, 189, 248, 0.55); color: #7dd3fc; box-shadow: none; }
    .liq-green { background: linear-gradient(120deg, #059669, #10b981, #06b6d4); background-size: 200% 200%; box-shadow: 0 10px 25px rgba(16, 185, 129, 0.3); }
    .liq-red { background: linear-gradient(120deg, #be123c, #f43f5e, #ec4899); background-size: 200% 200%; box-shadow: 0 10px 25px rgba(244, 63, 94, 0.3); }
    .ripple-wave {
      position: absolute;
      border-radius: 50%;
      transform: scale(0);
      background: radial-gradient(circle, rgba(255, 255, 255, 0.75) 0%, rgba(56, 189, 248, 0.3) 60%, transparent 100%);
      animation: rippleAnim 0.65s ease-out forwards;
      pointer-events: none;
    }
    @keyframes rippleAnim { to { transform: scale(4); opacity: 0; } }
    .msg { margin-top: 11px; font-size: 13px; min-height: 18px; }
    .err { color: #fb7185; }
    .ok { color: #34d399; }
    #dashboard { display: none; max-width: 1060px; margin: 0 auto; }
    .dash-grid { display: grid; grid-template-columns: 1fr; gap: 18px; }
    .panel-box { padding: 20px; }
    .topbar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }
    .pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: rgba(56, 189, 248, 0.14);
      border: 1px solid rgba(56, 189, 248, 0.35);
      padding: 7px 14px;
      border-radius: 999px;
      font-size: 13px;
    }
    .dot { width: 9px; height: 9px; border-radius: 50%; background: #10b981; box-shadow: 0 0 10px #10b981; }
    .row { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
    .row .liq-btn { width: auto; margin-top: 0; }
    .row input { flex: 1; min-width: 210px; margin-top: 0; }
    .console-wrap {
      margin-top: 15px;
      background: rgba(2, 5, 14, 0.88);
      border: 1px solid rgba(168, 85, 247, 0.35);
      border-radius: 18px;
      padding: 15px;
      min-height: 290px;
      max-height: 460px;
      overflow-y: auto;
      font-family: Consolas, 'Courier New', monospace;
      font-size: 13.5px;
      line-height: 1.55;
      box-shadow: inset 0 0 25px rgba(0, 0, 0, 0.85);
    }
    .rb-line {
      display: block;
      font-weight: 600;
      background: linear-gradient(90deg, #ff4d4d, #ff9e2c, #ffee32, #38ef7d, #00f2fe, #a855f7, #ff4d94, #ff4d4d);
      background-size: 300% auto;
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      animation: rainbowFlow 6s linear infinite;
      white-space: pre-wrap;
      word-break: break-word;
    }
    @keyframes rainbowFlow { 0% { background-position: 0% center; } 100% { background-position: 300% center; } }
    .req-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
      background: rgba(5, 10, 24, 0.78);
      border: 1px solid rgba(245, 158, 11, 0.4);
      border-radius: 16px;
      padding: 11px 15px;
      margin-top: 10px;
    }
    .req-actions { display: flex; gap: 8px; }
    .req-actions button { padding: 7px 14px; border: none; border-radius: 12px; color: #fff; font-weight: bold; cursor: pointer; }
    .badge-count { background: #f59e0b; color: #000; font-weight: 800; padding: 2px 9px; border-radius: 999px; font-size: 12px; margin-left: 6px; }
  </style>
</head>
<body>
  <div id="cursorShadow"></div>
  <div class="blob blob-1"></div>
  <div class="blob blob-2"></div>

  <div class="wrap">
    <div class="brand">
      <h1>BLUE BUNNY // LIQUID ENGINE</h1>
      <span>FLUID GLASS GATEWAY & RAINBOW PYTHON CONSOLE</span>
    </div>

    <div id="authSection">
      <div id="loginCard" class="liquid-card auth-box">
        <h2>Access Gateway</h2>
        <p>Enter your approved API Key to launch a fresh liquid bot workspace.</p>
        <input id="loginKey" type="text" placeholder="Enter your API Key..." autocomplete="off" autocapitalize="none" spellcheck="false">
        <button class="liq-btn" onclick="doLogin()">Unlock Workspace</button>
        <button class="liq-btn liq-outline" onclick="toggleCreate(true)">+ Create API Key</button>
        <div id="loginMsg" class="msg err"></div>
      </div>

      <div id="createCard" class="liquid-card auth-box" style="display:none;">
        <h2>Create Custom API Key</h2>
        <p>Enter your name & custom API Key. Admin approval activates it instantly.</p>
        <input id="reqName" type="text" placeholder="Your Name (e.g. Name)" autocomplete="off">
        <input id="reqKey" type="text" placeholder="Desired API Key (e.g. NAME99 or NAME123)" autocomplete="off" autocapitalize="none" spellcheck="false">
        <button class="liq-btn liq-green" onclick="submitKeyRequest()">Send Request to Admin</button>
        <button class="liq-btn liq-outline" onclick="toggleCreate(false)">Back to Login</button>
        <div id="createMsg" class="msg"></div>
      </div>
    </div>

    <div id="dashboard">
      <div class="dash-grid">
        <div class="liquid-card panel-box topbar">
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
            <div class="pill"><span class="dot"></span> <strong id="userBadge">User</strong></div>
            <div class="pill">Status: <strong id="botState">FRESH READY</strong></div>
          </div>
          <button class="liq-btn liq-red" style="width:auto;margin-top:0;padding:9px 16px;" onclick="logout()">Lock / Logout</button>
        </div>

        <div id="adminBox" class="liquid-card panel-box" style="display:none;border-color:rgba(245,158,11,0.45);">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;">
            <h3 style="margin:0;color:#fbbf24;">Admin Key Requests <span id="pendCount" class="badge-count">0</span></h3>
            <span style="font-size:12px;color:var(--muted);">Auto-refreshing live notifications</span>
          </div>
          <div id="pendingList" style="margin-top:8px;font-size:13px;color:var(--muted);">No pending requests.</div>
        </div>

        <div class="liquid-card panel-box">
          <div class="row">
            <button class="liq-btn liq-green" onclick="botAction('/start')">Start Fresh main.py</button>
            <button class="liq-btn liq-red" onclick="botAction('/stop')">Stop Bot</button>
            <button class="liq-btn liq-outline" onclick="clearConsole()">Clear Console</button>
          </div>
          <div class="row">
            <input id="botCmd" type="text" placeholder="Type command / input for bot..." autocomplete="off">
            <button class="liq-btn" onclick="sendCmd()">Send Input</button>
          </div>
          <div id="console" class="console-wrap"></div>
        </div>
      </div>
    </div>
  </div>

  <script>
    const cursorShadow = document.getElementById("cursorShadow");
    let mouseX = window.innerWidth / 2, mouseY = window.innerHeight / 2;
    let curX = mouseX, curY = mouseY;

    window.addEventListener("mousemove", (e) => { mouseX = e.clientX; mouseY = e.clientY; });
    window.addEventListener("touchmove", (e) => {
      if (e.touches && e.touches[0]) { mouseX = e.touches[0].clientX; mouseY = e.touches[0].clientY; }
    }, { passive: true });

    function animateShadow() {
      curX += (mouseX - curX) * 0.14;
      curY += (mouseY - curY) * 0.14;
      cursorShadow.style.left = curX + "px";
      cursorShadow.style.top = curY + "px";
      requestAnimationFrame(animateShadow);
    }
    animateShadow();

    document.addEventListener("click", (e) => {
      const btn = e.target.closest(".liq-btn");
      if (!btn) return;
      const rect = btn.getBoundingClientRect();
      const size = Math.max(rect.width, rect.height);
      const wave = document.createElement("span");
      wave.className = "ripple-wave";
      wave.style.width = wave.style.height = size + "px";
      wave.style.left = (e.clientX - rect.left - size / 2) + "px";
      wave.style.top = (e.clientY - rect.top - size / 2) + "px";
      btn.appendChild(wave);
      setTimeout(() => wave.remove(), 700);
    });

    let ACTIVE_KEY = "";
    let IS_ADMIN = false;
    let POLL_ID = null;

    function renderRainbowLogs(lines) {
      const el = document.getElementById("console");
      const atBottom = (el.scrollHeight - el.scrollTop - el.clientHeight) < 40;
      el.innerHTML = "";
      lines.forEach((line, idx) => {
        const div = document.createElement("div");
        div.className = "rb-line";
        div.style.animationDelay = (-idx * 0.25) + "s";
        div.textContent = line || " ";
        el.appendChild(div);
      });
      if (atBottom) el.scrollTop = el.scrollHeight;
    }

    function toggleCreate(show) {
      document.getElementById("loginCard").style.display = show ? "none" : "block";
      document.getElementById("createCard").style.display = show ? "block" : "none";
      document.getElementById("loginMsg").textContent = "";
      document.getElementById("createMsg").textContent = "";
    }

    async function submitKeyRequest() {
      const name = document.getElementById("reqName").value.trim();
      const desired_key = document.getElementById("reqKey").value.trim();
      const msg = document.getElementById("createMsg");
      msg.className = "msg";
      msg.textContent = "Sending request...";

      const res = await fetch("/api/request-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, desired_key })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) {
        msg.className = "msg err";
        msg.textContent = data.error || "Failed to send request.";
        return;
      }
      msg.className = "msg ok";
      msg.textContent = "Request sent! Wait for Admin approval, then login with your key.";
      document.getElementById("reqName").value = "";
      document.getElementById("reqKey").value = "";
    }

    async function doLogin() {
      const key = document.getElementById("loginKey").value.trim();
      const msg = document.getElementById("loginMsg");
      msg.textContent = "";

      if (!key) {
        msg.textContent = "Please enter your API Key!";
        return;
      }

      const res = await fetch("/api/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) {
        msg.textContent = data.error || "Invalid or Unapproved API Key!";
        return;
      }

      ACTIVE_KEY = key;
      IS_ADMIN = !!data.is_admin;
      document.getElementById("authSection").style.display = "none";
      document.getElementById("dashboard").style.display = "block";
      document.getElementById("userBadge").textContent = data.user;
      document.getElementById("console").innerHTML = "";
      document.getElementById("botState").textContent = "FRESH READY";
      document.getElementById("adminBox").style.display = IS_ADMIN ? "block" : "none";

      if (POLL_ID) clearInterval(POLL_ID);
      POLL_ID = setInterval(() => {
        loadLogs();
        if (IS_ADMIN) loadPending();
      }, 1500);
      loadLogs();
      if (IS_ADMIN) loadPending();
    }

    async function logout() {
      const oldKey = ACTIVE_KEY;
      ACTIVE_KEY = "";
      IS_ADMIN = false;
      if (POLL_ID) clearInterval(POLL_ID);
      if (oldKey) {
        await fetch("/stop", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Access-Key": oldKey },
          body: JSON.stringify({ key: oldKey })
        }).catch(() => {});
      }
      document.getElementById("loginKey").value = "";
      document.getElementById("console").innerHTML = "";
      document.getElementById("dashboard").style.display = "none";
      document.getElementById("authSection").style.display = "block";
    }

    async function loadPending() {
      if (!ACTIVE_KEY || !IS_ADMIN) return;
      const res = await fetch("/api/admin/pending", { headers: { "X-Access-Key": ACTIVE_KEY } });
      if (!res.ok) return;
      const data = await res.json().catch(() => ({}));
      const list = data.pending || [];
      document.getElementById("pendCount").textContent = list.length;
      const box = document.getElementById("pendingList");
      if (!list.length) {
        box.innerHTML = "No pending requests.";
        return;
      }
      box.innerHTML = list.map(item => `
        <div class="req-item">
          <div>
            <strong>${item.name}</strong> &rarr; Key: <code style="color:#38bdf8;">${item.desired_key}</code>
            <div style="font-size:11px;color:#94a3b8;">Requested at: ${item.time}</div>
          </div>
          <div class="req-actions">
            <button style="background:#10b981;" onclick="decideKey('${item.desired_key}', 'accept')">Accept</button>
            <button style="background:#f43f5e;" onclick="decideKey('${item.desired_key}', 'reject')">Reject</button>
          </div>
        </div>
      `).join("");
    }

    async function decideKey(desired_key, action) {
      const res = await fetch("/api/admin/decide", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Access-Key": ACTIVE_KEY },
        body: JSON.stringify({ key: ACTIVE_KEY, desired_key, action })
      });
      if (res.ok) loadPending();
    }

    async function botAction(path) {
      const res = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Access-Key": ACTIVE_KEY },
        body: JSON.stringify({ key: ACTIVE_KEY })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        alert(data.error || "Action failed");
        return;
      }
      if (path === "/start") {
        document.getElementById("console").innerHTML = "";
        document.getElementById("botState").textContent = "RUNNING";
      } else {
        document.getElementById("botState").textContent = "STOPPED";
      }
      loadLogs();
    }

    async function clearConsole() {
      if (!ACTIVE_KEY) return;
      document.getElementById("console").innerHTML = "";
      await fetch("/clear-logs", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Access-Key": ACTIVE_KEY },
        body: JSON.stringify({ key: ACTIVE_KEY })
      });
    }

    async function sendCmd() {
      const inp = document.getElementById("botCmd");
      const val = inp.value;
      inp.value = "";
      await fetch("/input", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Access-Key": ACTIVE_KEY },
        body: JSON.stringify({ key: ACTIVE_KEY, input: val })
      });
    }

    async function loadLogs() {
      if (!ACTIVE_KEY) return;
      const res = await fetch("/logs?key=" + encodeURIComponent(ACTIVE_KEY), { headers: { "X-Access-Key": ACTIVE_KEY } });
      if (!res.ok) return;
      const data = await res.json().catch(() => ({}));
      if (Array.isArray(data.logs)) renderRainbowLogs(data.logs);
      if (typeof data.running === "boolean") document.getElementById("botState").textContent = data.running ? "RUNNING" : "FRESH READY";
    }
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML_PAGE)


@app.route("/api/verify", methods=["POST"])
def api_verify():
    data = request.get_json(silent=True) or {}
    key = get_req_key(data)
    ok, user, is_admin = verify_user(key)
    if not ok:
        return jsonify({"ok": False, "error": "Invalid or unapproved API Key!"}), 401
    reset_fresh_session(key)
    return jsonify({"ok": True, "user": user, "is_admin": is_admin})


@app.route("/api/request-key", methods=["POST"])
def api_request_key():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    desired_key = str(data.get("desired_key", "")).strip()

    if len(name) < 2 or len(desired_key) < 4:
        return jsonify({"ok": False, "error": "Name (min 2 chars) & Key (min 4 chars) required."}), 400
    if " " in desired_key:
        return jsonify({"ok": False, "error": "API Key cannot contain spaces."}), 400

    db = load_db()
    if desired_key in db["approved"]:
        return jsonify({"ok": False, "error": "This API Key already exists!"}), 400
    if any(p.get("desired_key") == desired_key for p in db["pending"]):
        return jsonify({"ok": False, "error": "Request for this key is already pending!"}), 400

    entry = {
        "name": name,
        "desired_key": desired_key,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    db["pending"].append(entry)
    save_db(db)

    print("\a")
    print("=" * 55)
    print(f"[NEW API KEY REQUEST] Name: {name} | Key: {desired_key}")
    print("=" * 55, flush=True)

    return jsonify({"ok": True})


@app.route("/api/admin/pending")
def admin_pending():
    ok, _, is_admin = verify_user(get_req_key())
    if not ok or not is_admin:
        return jsonify({"ok": False, "error": "Admin only"}), 403
    db = load_db()
    return jsonify({"ok": True, "pending": db["pending"]})


@app.route("/api/admin/decide", methods=["POST"])
def admin_decide():
    data = request.get_json(silent=True) or {}
    ok, _, is_admin = verify_user(get_req_key(data))
    if not ok or not is_admin:
        return jsonify({"ok": False, "error": "Admin only"}), 403

    desired_key = str(data.get("desired_key", "")).strip()
    action = str(data.get("action", "")).strip()
    db = load_db()

    matched = None
    remaining = []
    for item in db["pending"]:
        if item.get("desired_key") == desired_key and matched is None:
            matched = item
        else:
            remaining.append(item)

    db["pending"] = remaining
    if matched and action == "accept":
        db["approved"][desired_key] = matched.get("name", "User")
        reset_fresh_session(desired_key)
        print(f"[APPROVED KEY] {matched.get('name')} -> {desired_key}", flush=True)
    elif matched:
        print(f"[REJECTED KEY] {matched.get('name')} -> {desired_key}", flush=True)

    save_db(db)
    return jsonify({"ok": True})


@app.route("/start", methods=["POST"])
def start():
    data = request.get_json(silent=True) or {}
    key = get_req_key(data)
    ok, _, _ = verify_user(key)
    if not ok:
        return jsonify({"ok": False, "error": "Invalid API Key"}), 401

    sess = reset_fresh_session(key)
    with LOCK:
        main_path = os.path.join(BASE_DIR, "main.py")
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen(
            [sys.executable, "-u", main_path],
            cwd=BASE_DIR,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        sess["proc"] = proc
        threading.Thread(target=reader_thread, args=(key, proc), daemon=True).start()
    return jsonify({"ok": True})


@app.route("/clear-logs", methods=["POST"])
def clear_logs():
    data = request.get_json(silent=True) or {}
    key = get_req_key(data)
    ok, _, _ = verify_user(key)
    if not ok:
        return jsonify({"ok": False, "error": "Invalid API Key"}), 401
    with LOCK:
        sess = SESSIONS.setdefault(key, {"proc": None, "logs": []})
        sess["logs"].clear()
    return jsonify({"ok": True})


@app.route("/input", methods=["POST"])
def send_input():
    data = request.get_json(silent=True) or {}
    key = get_req_key(data)
    ok, _, _ = verify_user(key)
    if not ok:
        return jsonify({"ok": False, "error": "Invalid API Key"}), 401

    text = str(data.get("input", ""))
    with LOCK:
        sess = SESSIONS.get(key)
        proc = sess.get("proc") if sess else None
        if proc is None or proc.poll() is not None or not proc.stdin:
            return jsonify({"ok": False, "error": "Bot is not running"}), 400
        proc.stdin.write(text + "\n")
        proc.stdin.flush()
    return jsonify({"ok": True})


@app.route("/stop", methods=["POST"])
def stop():
    data = request.get_json(silent=True) or {}
    key = get_req_key(data)
    ok, _, _ = verify_user(key)
    if not ok:
        return jsonify({"ok": False, "error": "Invalid API Key"}), 401

    with LOCK:
        sess = SESSIONS.get(key)
        proc = sess.get("proc") if sess else None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        if sess:
            sess["proc"] = None
    return jsonify({"ok": True})


@app.route("/logs")
def logs():
    key = get_req_key()
    ok, _, _ = verify_user(key)
    if not ok:
        return jsonify({"ok": False, "error": "Invalid API Key"}), 401
    with LOCK:
        sess = SESSIONS.get(key, {"proc": None, "logs": []})
        proc = sess.get("proc")
        running = proc is not None and proc.poll() is None
        return jsonify({"ok": True, "logs": list(sess["logs"]), "running": running})


if __name__ == "__main__":
    load_db()
    app.run(host="0.0.0.0", port=5050, debug=False)
