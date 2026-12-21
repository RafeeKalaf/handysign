"""Local HTTP server serving the mobile signing canvas."""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from handysign.image_ops import MAX_PAYLOAD_BYTES, SaveResult, save_signature_png

MAX_HTTP_BODY_BYTES = int(MAX_PAYLOAD_BYTES * 1.4)
PIN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{4,32}$")
_AUTH_WINDOW_SECONDS = 60.0
_AUTH_MAX_FAILURES = 15
_MAX_PORT_TRIES = 25
_CSP_HEADER = (
    "default-src 'none'; "
    "script-src 'unsafe-inline'; "
    "style-src 'unsafe-inline'; "
    "img-src data:; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'none'"
)

_MOBILE_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport"
  content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<title>HandySign</title>
<style>
  :root {
    --bg: #f4f6f9;
    --card: #ffffff;
    --accent: #1f3a5f;
    --accent-active: #162b47;
    --muted: #64748b;
    --border: #cbd5e1;
    --ok: #15803d;
    --ok-bg: #dcfce7;
    --err: #b91c1c;
    --err-bg: #fee2e2;
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  html, body {
    margin: 0;
    padding: 0;
    background: var(--bg);
    color: #0f172a;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    overscroll-behavior: none;
  }
  body {
    min-height: 100dvh;
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 12px max(12px, env(safe-area-inset-right))
             max(14px, env(safe-area-inset-bottom)) max(12px, env(safe-area-inset-left));
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
  }
  header h1 {
    margin: 0;
    font-size: 1.08rem;
    font-weight: 700;
    color: var(--accent);
  }
  header span {
    font-size: 0.78rem;
    color: var(--muted);
  }
  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    background: var(--card);
    padding: 8px 10px;
    border-radius: 12px;
    border: 1px solid #e2e8f0;
  }
  .group {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .label {
    font-size: 0.78rem;
    color: var(--muted);
    margin-right: 2px;
  }
  .color-dot {
    width: 28px;
    height: 28px;
    border-radius: 50%;
    border: 2px solid transparent;
    padding: 0;
    cursor: pointer;
  }
  .color-dot.active {
    border-color: #94a3b8;
    box-shadow: 0 0 0 2px #fff inset;
    transform: scale(1.06);
  }
  .size-btn {
    padding: 5px 10px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: #fff;
    color: #334155;
    font-size: 0.8rem;
    cursor: pointer;
  }
  .size-btn.active {
    background: var(--accent);
    color: #fff;
    border-color: var(--accent);
  }
  .pad-wrap {
    position: relative;
    flex: 1 1 240px;
    min-height: 220px;
    background: var(--card);
    border: 2px solid var(--border);
    border-radius: 14px;
    overflow: hidden;
  }
  .pad-line {
    position: absolute;
    left: 24px;
    right: 24px;
    bottom: 26%;
    border-bottom: 1.5px dashed #cbd5e1;
    pointer-events: none;
  }
  .pad-hint {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 16px;
    font-size: 0.95rem;
    color: #94a3b8;
    pointer-events: none;
    transition: opacity 0.2s;
  }
  .pad-hint.hidden { opacity: 0; }
  canvas {
    position: relative;
    display: block;
    width: 100%;
    height: 100%;
    touch-action: none;
    -webkit-user-select: none;
    user-select: none;
    -webkit-touch-callout: none;
    cursor: crosshair;
  }
  .actions {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .actions-secondary {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
  }
  button.action {
    border: none;
    border-radius: 12px;
    padding: 12px 10px;
    font-size: 0.92rem;
    font-weight: 600;
    cursor: pointer;
  }
  button.secondary {
    background: #e2e8f0;
    color: #1e293b;
  }
  button.primary {
    width: 100%;
    background: var(--accent);
    color: #fff;
    padding: 13px 14px;
  }
  button.primary:active { background: var(--accent-active); }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  .status {
    display: none;
    padding: 11px 14px;
    border-radius: 12px;
    font-size: 0.88rem;
    line-height: 1.4;
  }
  .status.ok {
    display: block;
    background: var(--ok-bg);
    color: var(--ok);
    border: 1px solid #86efac;
  }
  .status.err {
    display: block;
    background: var(--err-bg);
    color: var(--err);
    border: 1px solid #fca5a5;
  }
  .preview-box {
    display: none;
    margin-top: 8px;
    background: #fff;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    padding: 8px;
    text-align: center;
  }
  .preview-box img {
    max-width: 100%;
    max-height: 90px;
    object-fit: contain;
  }
  @media (orientation: landscape) {
    .pad-wrap { min-height: 155px; }
    .actions {
      display: grid;
      grid-template-columns: 3fr 2fr;
      align-items: stretch;
    }
    button.primary { padding: 11px 12px; }
    button.action { padding: 11px 10px; }
  }
</style>
</head>
<body>
  <header>
    <h1>HandySign</h1>
    <span id="subtitle">Landscape works best for wide signatures</span>
  </header>

  <div class="toolbar">
    <div class="group">
      <span class="label" id="inkLabel">Ink:</span>
      <button class="color-dot active" data-color="#142640" style="background:#142640"
              aria-label="Navy" type="button"></button>
      <button class="color-dot" data-color="#111111" style="background:#111111"
              aria-label="Black" type="button"></button>
      <button class="color-dot" data-color="#0b4ea2" style="background:#0b4ea2"
              aria-label="Blue" type="button"></button>
    </div>
    <div class="group">
      <span class="label" id="widthLabel">Width:</span>
      <button class="size-btn" data-size="2.6" data-key="fine" type="button">Fine</button>
      <button class="size-btn active" data-size="3.8" data-key="medium"
              type="button">Medium</button>
      <button class="size-btn" data-size="5.2" data-key="bold" type="button">Bold</button>
    </div>
  </div>

  <div class="pad-wrap" id="padWrap">
    <div class="pad-line"></div>
    <div class="pad-hint" id="padHint">Sign here with your finger or stylus</div>
    <canvas id="canvas"></canvas>
  </div>

  <div class="actions">
    <div class="actions-secondary">
      <button class="action secondary" id="undoBtn" type="button" disabled>Undo</button>
      <button class="action secondary" id="redoBtn" type="button" disabled>Redo</button>
      <button class="action secondary" id="clearBtn" type="button">Clear</button>
    </div>
    <button class="action primary" id="saveBtn" type="button">Save PNG</button>
  </div>

  <div class="status" id="status">
    <div id="statusText"></div>
    <div class="preview-box" id="previewBox">
      <img id="previewImg" alt="Saved signature preview">
    </div>
  </div>

<script>
(() => {
  const SAVE_URL = __SAVE_URL_JSON__;
  const IS_DE = (navigator.language || "").toLowerCase().startsWith("de");
  const T = IS_DE
    ? {
        subtitle: "Querformat ist ideal für breite Unterschriften",
        ink: "Tinte:",
        width: "Stärke:",
        fine: "Fein",
        medium: "Mittel",
        bold: "Kräftig",
        hint: "Hier mit Finger oder Stift unterschreiben",
        undo: "Zurück",
        redo: "Vor",
        clear: "Leeren",
        save: "PNG speichern",
        saving: "Speichere...",
        emptyErr: "Bitte zuerst unterschreiben.",
        saveFail: "Speichern fehlgeschlagen.",
        savedMsg: (name, w, h) =>
          `Gespeichert: ${name} (${w}x${h} px). Du kannst jederzeit erneut unterschreiben.`,
        errPrefix: "Fehler: ",
        navy: "Dunkelblau",
        black: "Schwarz",
        blue: "Blau",
      }
    : {
        subtitle: "Landscape works best for wide signatures",
        ink: "Ink:",
        width: "Width:",
        fine: "Fine",
        medium: "Medium",
        bold: "Bold",
        hint: "Sign here with your finger or stylus",
        undo: "Undo",
        redo: "Redo",
        clear: "Clear",
        save: "Save PNG",
        saving: "Saving...",
        emptyErr: "Please sign before saving.",
        saveFail: "Save failed.",
        savedMsg: (name, w, h) => `Saved ${name} (${w}x${h} px). You can sign again anytime.`,
        errPrefix: "Error: ",
        navy: "Navy",
        black: "Black",
        blue: "Blue",
      };

  document.documentElement.lang = IS_DE ? "de" : "en";
  document.getElementById("subtitle").textContent = T.subtitle;
  document.getElementById("inkLabel").textContent = T.ink;
  document.getElementById("widthLabel").textContent = T.width;
  document.getElementById("padHint").textContent = T.hint;
  const colorLabels = [T.navy, T.black, T.blue];
  document.querySelectorAll(".color-dot").forEach((btn, idx) => {
    if (colorLabels[idx]) btn.setAttribute("aria-label", colorLabels[idx]);
  });
  document.querySelectorAll(".size-btn").forEach((btn) => {
    const key = btn.dataset.key;
    if (key && T[key]) btn.textContent = T[key];
  });

  const canvas = document.getElementById("canvas");
  const ctx = canvas.getContext("2d");
  const cacheCanvas = document.createElement("canvas");
  const cacheCtx = cacheCanvas.getContext("2d");
  const padWrap = document.getElementById("padWrap");
  const padHint = document.getElementById("padHint");
  const statusEl = document.getElementById("status");
  const statusText = document.getElementById("statusText");
  const previewBox = document.getElementById("previewBox");
  const previewImg = document.getElementById("previewImg");
  const undoBtn = document.getElementById("undoBtn");
  const redoBtn = document.getElementById("redoBtn");
  const clearBtn = document.getElementById("clearBtn");
  const saveBtn = document.getElementById("saveBtn");

  undoBtn.textContent = T.undo;
  redoBtn.textContent = T.redo;
  clearBtn.textContent = T.clear;
  saveBtn.textContent = T.save;

  let strokeColor = "#142640";
  let baseWidth = 3.8;
  // Store points in the coordinate space of the canvas when the first stroke began
  // so rotating portrait <-> landscape preserves the signature's aspect ratio.
  let originW = null;
  let originH = null;
  let viewW = 1;
  let viewH = 1;
  let dpr = 2;
  let strokes = [];
  let redoStack = [];
  let currentStroke = null;
  let activePointerId = null;

  function getTransform(w, h) {
    if (!originW || !originH) {
      return { scale: 1, offX: 0, offY: 0 };
    }
    const scale = Math.min(w / originW, h / originH);
    const offX = (w - originW * scale) * 0.5;
    const offY = (h - originH * scale) * 0.5;
    return { scale, offX, offY };
  }

  function mapPoint(pt, tf) {
    return {
      x: pt.x * tf.scale + tf.offX,
      y: pt.y * tf.scale + tf.offY,
    };
  }

  function computeSegmentWidth(stroke, prev, curr, smoothed) {
    let targetFactor = 1.0;
    if (curr.p !== null && curr.p > 0) {
      targetFactor = 0.55 + Math.min(1, curr.p) * 0.65;
    } else {
      const dt = Math.max(1, curr.t - prev.t);
      const dist = Math.hypot(curr.x - prev.x, curr.y - prev.y);
      const speed = dist / dt; // px per ms
      targetFactor = Math.max(0.55, Math.min(1.15, 1.15 - speed * 0.32));
    }
    const target = stroke.width * targetFactor;
    return smoothed === null ? target : smoothed * 0.7 + target * 0.3;
  }

  function drawStroke(targetCtx, stroke, tf) {
    const pts = stroke.points;
    if (!pts.length) return;
    targetCtx.lineCap = "round";
    targetCtx.lineJoin = "round";
    targetCtx.strokeStyle = stroke.color;
    targetCtx.fillStyle = stroke.color;

    if (pts.length === 1) {
      const p0 = mapPoint(pts[0], tf);
      const radius = (stroke.width * 0.5) * tf.scale;
      targetCtx.beginPath();
      targetCtx.arc(p0.x, p0.y, Math.max(0.5, radius), 0, Math.PI * 2);
      targetCtx.fill();
      return;
    }

    let smoothed = null;
    for (let i = 1; i < pts.length; i++) {
      const pPrev = pts[i - 1];
      const pCurr = pts[i];
      smoothed = computeSegmentWidth(stroke, pPrev, pCurr, smoothed);
      targetCtx.lineWidth = Math.max(0.6, smoothed * tf.scale);

      const mPrev = mapPoint(pPrev, tf);
      const mCurr = mapPoint(pCurr, tf);
      const startX = i === 1 ? mPrev.x : (mapPoint(pts[i - 2], tf).x + mPrev.x) * 0.5;
      const startY = i === 1 ? mPrev.y : (mapPoint(pts[i - 2], tf).y + mPrev.y) * 0.5;
      const endX = i === pts.length - 1 ? mCurr.x : (mPrev.x + mCurr.x) * 0.5;
      const endY = i === pts.length - 1 ? mCurr.y : (mPrev.y + mCurr.y) * 0.5;

      targetCtx.beginPath();
      targetCtx.moveTo(startX, startY);
      targetCtx.quadraticCurveTo(mPrev.x, mPrev.y, endX, endY);
      targetCtx.stroke();
    }
  }

  function updateControls() {
    undoBtn.disabled = strokes.length === 0;
    redoBtn.disabled = redoStack.length === 0;
    padHint.classList.toggle("hidden", strokes.length > 0 || !!currentStroke);
  }

  function rebuildCache() {
    cacheCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cacheCtx.clearRect(0, 0, viewW, viewH);
    const tf = getTransform(viewW, viewH);
    for (const s of strokes) {
      drawStroke(cacheCtx, s, tf);
    }
  }

  function renderFrame() {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(cacheCanvas, 0, 0);
    if (currentStroke) {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      drawStroke(ctx, currentStroke, getTransform(viewW, viewH));
    }
    updateControls();
  }

  function resizeCanvas() {
    const rect = padWrap.getBoundingClientRect();
    viewW = Math.max(1, rect.width);
    viewH = Math.max(1, rect.height);
    dpr = Math.max(window.devicePixelRatio || 1, 2);
    const pxW = Math.max(1, Math.round(viewW * dpr));
    const pxH = Math.max(1, Math.round(viewH * dpr));
    canvas.width = pxW;
    canvas.height = pxH;
    cacheCanvas.width = pxW;
    cacheCanvas.height = pxH;
    rebuildCache();
    renderFrame();
  }

  function getPoint(e) {
    const rect = canvas.getBoundingClientRect();
    const tf = getTransform(viewW, viewH);
    const localX = e.clientX - rect.left;
    const localY = e.clientY - rect.top;
    const x = (localX - tf.offX) / tf.scale;
    const y = (localY - tf.offY) / tf.scale;
    const clampedX = Math.min(originW, Math.max(0, x));
    const clampedY = Math.min(originH, Math.max(0, y));
    const pressure = e.pointerType === "pen" && e.pressure > 0 ? e.pressure : null;
    return { x: clampedX, y: clampedY, t: e.timeStamp || performance.now(), p: pressure };
  }

  canvas.addEventListener("pointerdown", (e) => {
    if (activePointerId !== null) return;
    e.preventDefault();
    if (!originW || !originH) {
      originW = viewW;
      originH = viewH;
    }
    activePointerId = e.pointerId;
    try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
    currentStroke = { color: strokeColor, width: baseWidth, points: [getPoint(e)] };
    renderFrame();
  });

  canvas.addEventListener("pointermove", (e) => {
    if (e.pointerId !== activePointerId || !currentStroke) return;
    e.preventDefault();
    currentStroke.points.push(getPoint(e));
    renderFrame();
  });

  function endStroke(e) {
    if (e.pointerId !== activePointerId || !currentStroke) return;
    e.preventDefault();
    strokes.push(currentStroke);
    redoStack = [];
    const tf = getTransform(viewW, viewH);
    cacheCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drawStroke(cacheCtx, currentStroke, tf);
    currentStroke = null;
    activePointerId = null;
    renderFrame();
  }

  canvas.addEventListener("pointerup", endStroke);
  canvas.addEventListener("pointercancel", endStroke);

  document.querySelectorAll(".color-dot").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".color-dot").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      strokeColor = btn.dataset.color;
    });
  });

  document.querySelectorAll(".size-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".size-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      baseWidth = parseFloat(btn.dataset.size);
    });
  });

  undoBtn.addEventListener("click", () => {
    if (!strokes.length) return;
    redoStack.push(strokes.pop());
    if (!strokes.length) {
      originW = null;
      originH = null;
    }
    rebuildCache();
    renderFrame();
  });

  redoBtn.addEventListener("click", () => {
    if (!redoStack.length) return;
    if (!originW || !originH) {
      originW = viewW;
      originH = viewH;
    }
    strokes.push(redoStack.pop());
    rebuildCache();
    renderFrame();
  });

  clearBtn.addEventListener("click", () => {
    strokes = [];
    redoStack = [];
    currentStroke = null;
    originW = null;
    originH = null;
    statusEl.className = "status";
    previewBox.style.display = "none";
    rebuildCache();
    renderFrame();
  });

  saveBtn.addEventListener("click", async () => {
    if (strokes.length === 0) {
      statusEl.className = "status err";
      statusText.textContent = T.emptyErr;
      previewBox.style.display = "none";
      return;
    }

    saveBtn.disabled = true;
    saveBtn.textContent = T.saving;
    statusEl.className = "status";
    previewBox.style.display = "none";

    try {
      const res = await fetch(SAVE_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image: canvas.toDataURL("image/png") }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) {
        throw new Error(json.error || T.saveFail);
      }

      statusEl.className = "status ok";
      statusText.textContent = T.savedMsg(json.filename, json.width, json.height);
      if (json.preview) {
        previewImg.src = json.preview;
        previewBox.style.display = "block";
      }
    } catch (err) {
      statusEl.className = "status err";
      statusText.textContent = T.errPrefix + (err.message || err);
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = T.save;
    }
  });

  window.addEventListener("resize", resizeCanvas);
  resizeCanvas();
})();
</script>
</body>
</html>
"""


def generate_pin() -> str:
    return str(secrets.randbelow(9000) + 1000)


def validate_pin(pin: str) -> str:
    cleaned = pin.strip()
    if not PIN_PATTERN.fullmatch(cleaned):
        raise ValueError("PIN must be 4-32 characters using only letters, digits, '-' or '_'.")
    return cleaned


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class SignatureServer:
    """On-demand HTTP server that receives PNG signatures from a phone browser."""

    def __init__(
        self,
        output_dir: Path,
        filename_mode: str = "timestamp",
        fixed_filename: str = "signature.png",
        preferred_port: int = 8765,
        pin: str | None = None,
        on_saved: Callable[[SaveResult], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self.output_dir = Path(output_dir)
        self.filename_mode = filename_mode
        self.fixed_filename = fixed_filename
        self.preferred_port = preferred_port
        self.pin = validate_pin(pin) if pin is not None else generate_pin()
        self.on_saved = on_saved
        self.on_error = on_error
        self._failed_attempts: dict[str, list[float]] = {}
        self._httpd: _ReusableThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.port: int | None = None

    @property
    def is_running(self) -> bool:
        return self._httpd is not None

    def update_settings(
        self,
        output_dir: Path | None = None,
        filename_mode: str | None = None,
        fixed_filename: str | None = None,
    ) -> None:
        with self._lock:
            if output_dir is not None:
                self.output_dir = Path(output_dir)
            if filename_mode is not None:
                self.filename_mode = filename_mode
            if fixed_filename is not None:
                self.fixed_filename = fixed_filename

    def regenerate_pin(self) -> str:
        with self._lock:
            self.pin = generate_pin()
            self._failed_attempts.clear()
            return self.pin

    def url_for(self, ip: str) -> str:
        port = self.port if self.port is not None else self.preferred_port
        with self._lock:
            pin = self.pin
        return f"http://{ip}:{port}/{pin}"

    def _current_state(self) -> tuple[str, Path, str, str]:
        with self._lock:
            return self.pin, self.output_dir, self.filename_mode, self.fixed_filename

    def _prune_attempts_locked(self, now: float) -> None:
        cutoff = now - _AUTH_WINDOW_SECONDS
        stale_ips: list[str] = []
        for ip, timestamps in self._failed_attempts.items():
            recent = [ts for ts in timestamps if ts > cutoff]
            if recent:
                self._failed_attempts[ip] = recent
            else:
                stale_ips.append(ip)
        for ip in stale_ips:
            del self._failed_attempts[ip]

    def _is_rate_limited(self, client_ip: str) -> bool:
        now = time.monotonic()
        with self._lock:
            self._prune_attempts_locked(now)
            return len(self._failed_attempts.get(client_ip, ())) >= _AUTH_MAX_FAILURES

    def _record_auth_failure(self, client_ip: str) -> bool:
        now = time.monotonic()
        with self._lock:
            self._prune_attempts_locked(now)
            attempts = self._failed_attempts.setdefault(client_ip, [])
            attempts.append(now)
            return len(attempts) >= _AUTH_MAX_FAILURES

    def _bind_server(
        self,
        handler_cls: type[BaseHTTPRequestHandler],
        exact_port: int | None,
    ) -> _ReusableThreadingHTTPServer:
        if exact_port is not None:
            return _ReusableThreadingHTTPServer(("0.0.0.0", exact_port), handler_cls)

        last_err: OSError | None = None
        for candidate in range(self.preferred_port, self.preferred_port + _MAX_PORT_TRIES):
            if candidate > 65535:
                break
            try:
                return _ReusableThreadingHTTPServer(("0.0.0.0", candidate), handler_cls)
            except OSError as exc:
                last_err = exc
        try:
            return _ReusableThreadingHTTPServer(("0.0.0.0", 0), handler_cls)
        except OSError as exc:
            raise (last_err or exc) from exc

    def start(self, exact_port: int | None = None) -> int:
        if self._httpd is not None:
            return int(self.port or 0)

        owner = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 15

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

            def _send_security_headers(self, *, is_html: bool = False) -> None:
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Cache-Control", "no-store")
                if is_html:
                    self.send_header("Content-Security-Policy", _CSP_HEADER)

            def _send_json(
                self,
                status: int,
                payload: dict[str, object],
                extra_headers: dict[str, str] | None = None,
            ) -> None:
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self._send_security_headers()
                if extra_headers:
                    for key, value in extra_headers.items():
                        self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

            def _send_rate_limited(self) -> None:
                self._send_json(
                    429,
                    {"ok": False, "error": "Too many invalid attempts. Please wait a minute."},
                    extra_headers={"Retry-After": str(int(_AUTH_WINDOW_SECONDS))},
                )

            def _client_ip(self) -> str:
                return str(self.client_address[0]) if self.client_address else "unknown"

            def do_GET(self) -> None:  # noqa: N802
                clean = self.path.split("?", 1)[0].rstrip("/")
                if clean == "/favicon.ico":
                    self.send_response(204)
                    self._send_security_headers()
                    self.end_headers()
                    return
                if clean == "/health":
                    self._send_json(200, {"ok": True})
                    return

                client_ip = self._client_ip()
                if owner._is_rate_limited(client_ip):
                    self._send_rate_limited()
                    return

                pin, _, _, _ = owner._current_state()
                if secrets.compare_digest(clean, f"/{pin}"):
                    save_url = f"/{pin}/save"
                    html = _MOBILE_HTML.replace(
                        "__SAVE_URL_JSON__",
                        json.dumps(save_url),
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html)))
                    self._send_security_headers(is_html=True)
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if owner._record_auth_failure(client_ip):
                    self._send_rate_limited()
                    return
                self._send_json(403, {"ok": False, "error": "Invalid link or PIN."})

            def do_POST(self) -> None:  # noqa: N802
                client_ip = self._client_ip()
                if owner._is_rate_limited(client_ip):
                    self._send_rate_limited()
                    return

                clean = self.path.split("?", 1)[0].rstrip("/")
                pin, output_dir, filename_mode, fixed_filename = owner._current_state()
                if not secrets.compare_digest(clean, f"/{pin}/save"):
                    if owner._record_auth_failure(client_ip):
                        self._send_rate_limited()
                        return
                    self._send_json(403, {"ok": False, "error": "Invalid link or PIN."})
                    return

                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send_json(400, {"ok": False, "error": "Invalid Content-Length header."})
                    return

                if length <= 0 or length > MAX_HTTP_BODY_BYTES:
                    self._send_json(
                        413,
                        {"ok": False, "error": "Payload is empty or exceeds size limit."},
                    )
                    return

                try:
                    raw_body = self.rfile.read(length).decode("utf-8")
                    body = json.loads(raw_body)
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    self._send_json(400, {"ok": False, "error": f"Invalid JSON body: {exc}"})
                    return

                if not isinstance(body, dict):
                    self._send_json(400, {"ok": False, "error": "JSON body must be an object."})
                    return

                try:
                    result = save_signature_png(
                        body.get("image", ""),
                        output_dir=output_dir,
                        filename_mode=filename_mode,
                        fixed_filename=fixed_filename,
                    )
                except ValueError as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                    return
                except OSError as exc:
                    msg = f"Failed to write PNG: {exc}"
                    if owner.on_error:
                        owner.on_error(msg)
                    self._send_json(500, {"ok": False, "error": msg})
                    return

                self._send_json(
                    200,
                    {
                        "ok": True,
                        "filename": result.path.name,
                        "width": result.width,
                        "height": result.height,
                        "preview": result.preview_data_url,
                    },
                )
                if owner.on_saved:
                    owner.on_saved(result)

        httpd = self._bind_server(Handler, exact_port)
        self._httpd = httpd
        self.port = int(httpd.server_address[1])
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self._thread = thread
        return self.port

    def stop(self) -> None:
        httpd = self._httpd
        thread = self._thread
        self._httpd = None
        self._thread = None
        self.port = None
        if httpd is not None:
            httpd.shutdown()
            httpd.server_close()
        if thread is not None:
            thread.join(timeout=2)
