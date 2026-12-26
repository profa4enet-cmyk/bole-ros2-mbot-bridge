#!/usr/bin/env python3
import os
import re
import json
import time
import uuid
import socket
import threading
import subprocess
import urllib.request
import urllib.error
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def load_dotenv(path: str = ".env"):
    """Učitava KEY=VALUE parove iz .env fajla ako već nisu u okruženju."""
    if not os.path.exists(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass


load_dotenv()

HTTP_PORT = int(os.getenv("BRIDGE_PORT", "8095"))
TCP_HOST = os.getenv("MBOT_HOST", "127.0.0.1")
TCP_PORT = int(os.getenv("MBOT_PORT", "8888"))

MILA_HOST = os.getenv("MILA_HOST", "").rstrip("/")
MILA_API_KEY = os.getenv("MILA_API_KEY", "")
MILA_MODEL = os.getenv("MILA_MODEL", "Mila-AI")
STT_URL = os.getenv("STT_URL", "")

MILA_URL = f"{MILA_HOST}/api/chat/completions" if MILA_HOST else ""

STATE = {
    "text": "Zdravo! Ja sam Bole.",
    "speaking_until": 0.0,
    "distance": "--",
    "last_path": "INIT",
    "last_cmd": "",
}
MBOT_LOCK = threading.Lock()


def log_path(path_type: str, detail: str):
    STATE["last_path"] = path_type
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [{path_type}] {detail}", flush=True)


def speak_tts(text: str):
    clean = re.sub(r"[*_#`\[\]()]", "", text or "").strip()
    if not clean:
        return
    try:
        subprocess.Popen(["termux-tts-speak", "-l", "sr", clean])
    except Exception:
        pass


def bole_say_text(display_txt: str, tts_txt: str = None):
    STATE["text"] = display_txt
    say = tts_txt if tts_txt is not None else display_txt
    STATE["speaking_until"] = time.time() + max(2.0, min(14.0, len(say) * 0.075))
    threading.Thread(target=speak_tts, args=(say,), daemon=True).start()


def send_mbot_cmd(cmd: str, duration: float = 0.0, path_type: str = "FAST_PATH") -> dict:
    c = (cmd or "").strip().upper()
    if not c:
        return {"ok": False, "error": "Prazna komanda", "path": path_type}

    mapping = {
        "FORWARD": "F", "MOVE_FORWARD": "F", "NAPRED": "F",
        "BACKWARD": "B", "MOVE_BACKWARD": "B", "NAZAD": "B",
        "LEFT": "L", "TURN_LEFT": "L", "LEVO": "L",
        "RIGHT": "R", "TURN_RIGHT": "R", "DESNO": "R",
        "STOP": "S", "STANI": "S",
        "DIST": "D", "DISTANCE": "D", "UDALJENOST": "D",
        "INTRODUCE": "I",
    }
    c = mapping.get(c, c[0])
    STATE["last_cmd"] = c
    log_path(path_type, f"cmd={c} duration={duration}")

    if c == "I":
        intro_msg = "Ja sam Bole, Milin brat, prvi AI-to-physical-robot!"
        bole_say_text(intro_msg, intro_msg)
        return {"ok": True, "cmd": "I", "response": intro_msg, "path": path_type}

    with MBOT_LOCK:
        try:
            with socket.create_connection((TCP_HOST, TCP_PORT), timeout=3) as s:
                s.settimeout(2.0)
                s.sendall((c + "\n").encode("utf-8"))
                resp_txt = ""
                if c == "D":
                    try:
                        data = s.recv(128).decode("utf-8", errors="ignore").strip()
                        if data:
                            resp_txt = data
                            STATE["distance"] = data.replace("DIST:", "").strip()
                            try:
                                val = float(STATE["distance"])
                                if val > 0:
                                    cm = int(round(val))
                                    bole_say_text(f"Prepreka je na {cm} cm", f"Prepreka je na {cm} centimetara")
                            except Exception:
                                pass
                    except Exception:
                        pass
                if duration and duration > 0 and c in ("F", "B", "L", "R"):
                    def _auto_stop():
                        time.sleep(duration)
                        try:
                            with socket.create_connection((TCP_HOST, TCP_PORT), timeout=2) as s2:
                                s2.sendall(b"S\n")
                        except Exception:
                            pass
                    threading.Thread(target=_auto_stop, daemon=True).start()
            return {
                "ok": True,
                "cmd": c,
                "duration": duration,
                "response": resp_txt,
                "path": path_type,
            }
        except Exception as e:
            return {"ok": False, "cmd": c, "error": str(e), "path": path_type}


def ask_mila_and_speak(user_text: str) -> str:
    log_path("SLOW_PATH", f"LLM upit: {user_text[:80]}")
    if not MILA_URL:
        err = "MILA_HOST nije podešen u .env fajlu."
        bole_say_text(err, err)
        return err

    payload = json.dumps({
        "model": MILA_MODEL,
        "tool_ids": ["ros2_robot_controller"],
        "messages": [{"role": "user", "content": user_text}],
        "stream": False,
    }).encode("utf-8")

    headers = {"Content-Type": "application/json"}
    if MILA_API_KEY:
        headers["Authorization"] = f"Bearer {MILA_API_KEY}"

    req = urllib.request.Request(MILA_URL, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            reply = res["choices"][0]["message"]["content"].strip()
            bole_say_text(reply, reply)
            return reply
    except Exception as e:
        err = f"Greška veze sa Milom: {e}"
        bole_say_text(err, "Greška u vezi sa Milom.")
        return err


def transcribe_and_ask_mila(audio_bytes: bytes, filename="voice.webm", mime="audio/webm") -> dict:
    log_path("SLOW_PATH", f"STT glasovni unos ({len(audio_bytes)} bytes)")
    if not STT_URL:
        return {"ok": False, "error": "STT_URL nije podešen u .env fajlu.", "path": "SLOW_PATH"}

    boundary = "----BoleBoundary" + uuid.uuid4().hex
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nsmall\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\nsr\r\n".encode(),
        (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n"
        ).encode() + audio_bytes + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)

    req = urllib.request.Request(
        STT_URL,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        stt_res = json.loads(resp.read().decode("utf-8"))
    transcript = (stt_res.get("text") or "").strip()
    if not transcript:
        return {"ok": False, "error": "Nisam razumeo govor.", "path": "SLOW_PATH"}
    reply = ask_mila_and_speak(transcript)
    return {"ok": True, "transcript": transcript, "reply": reply, "path": "SLOW_PATH"}


JOYSTICK_HTML = """<!DOCTYPE html>
<html lang="sr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bole • Web Džojstik</title>
<style>
  body { background:#070d19; color:#e2f1ff; font-family:system-ui,sans-serif; display:flex; flex-direction:column; align-items:center; justify-content:center; min-height:100vh; margin:0; }
  h2 { color:#00e5ff; letter-spacing:1.5px; margin-bottom:6px; }
  .sub { color:#7aa2c4; font-size:13px; margin-bottom:20px; }
  .pad { display:grid; grid-template-columns:repeat(3, 92px); grid-gap:12px; margin-bottom:20px; }
  button { background:#0f213d; color:#00e5ff; border:2px solid #00b8d4; border-radius:16px; height:84px; font-size:18px; font-weight:700; cursor:pointer; }
  button:active { background:#00e5ff; color:#05101f; }
  .stop { border-color:#ff5252; color:#ff6e6e; }
  .bar { display:flex; gap:10px; margin-bottom:14px; }
  .bar button { height:46px; padding:0 18px; font-size:14px; }
  #log { background:#0b162b; border:1px solid #1d3b66; border-radius:10px; padding:10px 14px; width:290px; font-size:13px; color:#9be7ff; text-align:center; }
  a { color:#00e5ff; margin-top:16px; font-size:13px; text-decoration:none; }
</style>
</head>
<body>
  <h2>BOLE • WEB DŽOJSTIK</h2>
  <div class="sub">FAST_PATH • mBot Bridge</div>
  <div class="pad">
    <div></div>
    <button onpointerdown="go('F')" onpointerup="stop()" onpointerleave="stop()">▲<br>NAPRED</button>
    <div></div>
    <button onpointerdown="go('L')" onpointerup="stop()" onpointerleave="stop()">◀<br>LEVO</button>
    <button class="stop" onclick="stop()">■<br>STOP</button>
    <button onpointerdown="go('R')" onpointerup="stop()" onpointerleave="stop()">▶<br>DESNO</button>
    <div></div>
    <button onpointerdown="go('B')" onpointerup="stop()" onpointerleave="stop()">▼<br>NAZAD</button>
    <div></div>
  </div>
  <div class="bar">
    <button onclick="pulse('F',0.6)">Korak Napred (0.6s)</button>
    <button onclick="dist()">DALJINA (D)</button>
  </div>
  <div id="log">Spremno za vožnju.</div>
  <a href="/face">Otvori Bole Lice i Glasovni Interfejs (/face) →</a>
<script>
async function send(url) {
  const log = document.getElementById('log');
  try {
    const r = await fetch(url);
    const d = await r.json();
    log.textContent = d.ok ? ('OK: ' + JSON.stringify(d)) : ('GREŠKA: ' + (d.error || 'nepoznato'));
  } catch(e) {
    log.textContent = 'Mrežna greška: ' + e;
  }
}
function go(c) { send('/cmd?c=' + c + '&t=0'); }
function stop() { send('/cmd?c=S&t=0'); }
function pulse(c, t) { send('/cmd?c=' + c + '&t=' + t); }
function dist() { send('/cmd?c=D&t=0'); }
</script>
</body>
</html>"""

FACE_HTML = """<!DOCTYPE html>
<html lang="sr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bole • AI-to-Physical-Robot</title>
<style>
  body { background:#060b14; color:#e6f4ff; font-family:system-ui,sans-serif; display:flex; flex-direction:column; align-items:center; justify-content:space-between; min-height:94vh; margin:0; padding:16px; box-sizing:border-box; }
  .badge { color:#00d8ff; font-size:12px; letter-spacing:2px; font-weight:700; margin-top:4px; }
  .eyes { display:flex; gap:44px; margin-top:26px; }
  .eye { width:68px; height:68px; background:#00e5ff; border-radius:50%; box-shadow:0 0 28px #00e5ff; }
  .eye.blink { transform:scaleY(0.1); }
  .mouth-wrap { height:44px; display:flex; align-items:center; justify-content:center; }
  .mouth { width:110px; height:26px; border-bottom:5px solid #00e5ff; border-radius:0 0 60px 60px; }
  .mouth.talk { height:34px; border:4px solid #00e5ff; border-radius:50%; background:rgba(0,229,255,0.18); }
  #sub { width:92%; max-width:420px; max-height:135px; overflow-y:auto; background:rgba(12,28,56,0.85); border:1.5px solid #1e56a0; border-radius:16px; padding:12px 16px; font-size:15px; line-height:1.38; color:#f0f8ff; }
  .controls { display:flex; flex-direction:column; align-items:center; gap:8px; margin-bottom:8px; width:100%; }
  #talkBtn { background:linear-gradient(135deg,#00e5ff,#00b0ff); color:#04101e; border:none; border-radius:999px; padding:15px 34px; font-size:17px; font-weight:800; cursor:pointer; }
  #heard { font-size:12px; color:#5cd6ff; min-height:16px; text-align:center; }
</style>
</head>
<body>
  <div class="badge">BOLE • AI-TO-PHYSICAL-ROBOT</div>
  <div class="eyes"><div class="eye"></div><div class="eye"></div></div>
  <div class="mouth-wrap"><div id="mouth" class="mouth"></div></div>
  <div id="sub">Zdravo! Ja sam Bole.</div>
  <div class="controls">
    <button id="talkBtn" onclick="recordVoice()">🎤 PRIČAJ (5s)</button>
    <div id="heard"></div>
  </div>
<script>
async function poll() {
  try {
    const r = await fetch('/state');
    const d = await r.json();
    const sub = document.getElementById('sub');
    if (d.text && sub.textContent !== d.text) sub.textContent = d.text;
    const m = document.getElementById('mouth');
    if (d.speaking) m.classList.add('talk'); else m.classList.remove('talk');
  } catch(e) {}
}
setInterval(poll, 450);

async function recordVoice() {
  const btn = document.getElementById('talkBtn');
  const heard = document.getElementById('heard');
  const sub = document.getElementById('sub');
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const rec = new MediaRecorder(stream);
    const chunks = [];
    rec.ondataavailable = e => { if (e.data.size > 0) chunks.push(e.data); };
    btn.disabled = true;
    btn.textContent = '🔴 SLUŠAM (5s)...';
    rec.start();
    setTimeout(() => rec.stop(), 5000);
    rec.onstop = async () => {
      stream.getTracks().forEach(t => t.stop());
      btn.textContent = '⏳ MILA RAZMIŠLJA...';
      const blob = new Blob(chunks, { type: rec.mimeType || 'audio/webm' });
      try {
        const r = await fetch('/voice_upload', { method: 'POST', headers: { 'Content-Type': blob.type }, body: blob });
        const d = await r.json();
        if (d.transcript) heard.textContent = 'Ti: "' + d.transcript + '"';
        if (d.reply) sub.textContent = d.reply;
        else if (d.error) sub.textContent = 'Greška: ' + d.error;
      } catch(err) {
        sub.textContent = 'Greška pri slanju glasa: ' + err;
      }
      btn.disabled = false;
      btn.textContent = '🎤 PRIČAJ (5s)';
    };
  } catch(err) {
    sub.textContent = 'Mikrofon nije dostupan: ' + err;
  }
}
</script>
</body>
</html>"""


class BridgeHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_html(self, html: str):
        data = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        if parsed.path in ("/", "/index.html", "/joystick"):
            self._send_html(JOYSTICK_HTML)
        elif parsed.path == "/face":
            self._send_html(FACE_HTML)
        elif parsed.path == "/state":
            self._send_json(200, {
                "ok": True,
                "text": STATE["text"],
                "speaking": time.time() < STATE["speaking_until"],
                "distance": STATE["distance"],
                "last_path": STATE["last_path"],
                "last_cmd": STATE["last_cmd"],
            })
        elif parsed.path == "/status":
            self._send_json(200, {
                "ok": True,
                "bridge": "active",
                "tcp_port": TCP_PORT,
                "last_path": STATE["last_path"],
            })
        elif parsed.path == "/cmd":
            c = (qs.get("c") or [""])[0]
            try:
                t = float((qs.get("t") or ["0"])[0])
            except ValueError:
                t = 0.0
            res = send_mbot_cmd(c, t, path_type="FAST_PATH")
            self._send_json(200, res)
        else:
            self._send_json(404, {"ok": False, "error": "Nepoznata putanja"})

    def do_POST(self):
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b""

        if parsed.path == "/voice_upload":
            mime = self.headers.get("Content-Type", "audio/webm")
            try:
                res = transcribe_and_ask_mila(raw, mime=mime)
                self._send_json(200, res)
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e), "path": "SLOW_PATH"})
        elif parsed.path in ("/cmd", "/command"):
            try:
                data = json.loads(raw.decode("utf-8")) if raw else {}
            except Exception:
                data = {}
            c = data.get("c") or data.get("cmd") or data.get("intent") or data.get("action") or ""
            t = float(data.get("t") or data.get("duration") or 0.6)
            say = data.get("say") or data.get("text")
            src = str(data.get("source") or "").lower()
            path_type = "SLOW_PATH" if ("mila" in src or say) else "FAST_PATH"
            if say:
                log_path(path_type, f"say: {say[:60]}")
                bole_say_text(say, say)
            res = send_mbot_cmd(c, t, path_type=path_type)
            self._send_json(200, res)
        else:
            self._send_json(404, {"ok": False, "error": "Nepoznata POST putanja"})

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), BridgeHandler)
    print(f"mBot Bridge aktivan na 0.0.0.0:{HTTP_PORT} -> {TCP_HOST}:{TCP_PORT}", flush=True)
    server.serve_forever()
