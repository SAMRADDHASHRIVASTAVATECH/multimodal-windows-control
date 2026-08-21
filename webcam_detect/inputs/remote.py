"""Phone/tablet wireless pad → REMOTE.* signals. Local HTTP, same Wi-Fi."""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from ..signals.bus import SignalBus

PORT = 8765

_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Webcam Detect — Phone</title>
<style>
body{margin:0;background:#101218;color:#e8eaed;font-family:Segoe UI,sans-serif;padding:16px}
h1{font-size:18px;margin:0 0 8px}
p{color:#8b93a7;font-size:13px}
#pad{height:48vh;background:#161a22;border:1px solid #232a38;border-radius:16px;touch-action:none;margin:12px 0}
.row{display:flex;gap:8px;flex-wrap:wrap}
button{flex:1;min-height:48px;border:none;border-radius:10px;background:#1c2230;color:#e8eaed;font-size:16px}
button:active{background:#2dd4bf;color:#06201b}
input[type=range]{width:100%}
</style></head><body>
<h1>Phone controller</h1>
<p>Touch the pad or tap a button. Same mapping engine as the webcam.</p>
<div id="pad"></div>
<div class="row">
<button data-b="a">A</button><button data-b="b">B</button>
<button data-b="x">X</button><button data-b="y">Y</button>
</div>
<p>Slider</p>
<input id="sl" type="range" min="0" max="100" value="50"/>
<script>
const pad=document.getElementById('pad');
function send(id,value){
  fetch('/v1/signal',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id,value})}).catch(()=>{});
}
function pos(e){
  const t=e.touches?e.touches[0]:e;
  const r=pad.getBoundingClientRect();
  return [Math.max(0,Math.min(1,(t.clientX-r.left)/r.width)),
          Math.max(0,Math.min(1,(t.clientY-r.top)/r.height))];
}
pad.addEventListener('pointerdown',e=>{const p=pos(e);send('REMOTE.TAP',true);send('REMOTE.XY',p);send('REMOTE.HOLD',true);});
pad.addEventListener('pointerup',e=>{send('REMOTE.HOLD',false);send('REMOTE.RELEASE',true);});
pad.addEventListener('pointermove',e=>{if(e.buttons) send('REMOTE.XY',pos(e));});
document.querySelectorAll('button[data-b]').forEach(b=>{
  b.addEventListener('pointerdown',()=>send('REMOTE.BTN.'+b.dataset.b.toUpperCase(),true));
  b.addEventListener('pointerup',()=>send('REMOTE.BTN.'+b.dataset.b.toUpperCase(),false));
});
document.getElementById('sl').addEventListener('input',e=>send('REMOTE.SLIDER',e.target.value/100));
</script></body></html>
"""


class RemoteProvider:
    def __init__(self, port: int = PORT) -> None:
        self.port = port
        self.enabled = True
        self._lock = threading.Lock()
        self._state: dict[str, Any] = {}
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.url = ""

    def start(self) -> str:
        if self._thread:
            return self.url
        provider = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):  # noqa: ARG002
                return

            def do_GET(self):
                if self.path in ("/", "/index.html"):
                    body = _HTML.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                if self.path != "/v1/signal":
                    self.send_response(404)
                    self.end_headers()
                    return
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8"))
                except Exception:
                    data = {}
                sid = str(data.get("id") or "")
                val = data.get("value")
                if sid.startswith("REMOTE."):
                    provider.push(sid, val)
                self.send_response(204)
                self.end_headers()

        try:
            httpd = ThreadingHTTPServer(("0.0.0.0", self.port), H)
        except OSError:
            httpd = ThreadingHTTPServer(("0.0.0.0", 0), H)
            self.port = httpd.server_address[1]
        self._httpd = httpd
        self.url = f"http://{_lan_ip()}:{self.port}/"
        self._thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="remote-in")
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd = None

    def push(self, sid: str, value: Any) -> None:
        with self._lock:
            self._state[sid] = value
            self._state["_seen"] = True

    def merge(self, bus: SignalBus) -> None:
        with self._lock:
            st = dict(self._state)
            # one-shot events
            tap = bool(st.pop("REMOTE.TAP", False))
            rel = bool(st.pop("REMOTE.RELEASE", False))
            if tap:
                self._state.pop("REMOTE.TAP", None)
            if rel:
                self._state.pop("REMOTE.RELEASE", None)
        vis = bool(self.enabled)
        xy = st.get("REMOTE.XY") or (0.5, 0.5)
        if not isinstance(xy, (list, tuple)) or len(xy) < 2:
            xy = (0.5, 0.5)
        hold = bool(st.get("REMOTE.HOLD"))
        slider = float(st.get("REMOTE.SLIDER") or 0.5)
        connected = bool(st.get("_seen"))

        def put(sid, title, kind, value):
            bus.set(sid, title, kind, value, 1.0 if vis else 0.0, vis)

        put("REMOTE.READY", "Phone connected", "bool", connected and vis)
        put("REMOTE.XY", "Phone touch position", "vec2", (float(xy[0]), float(xy[1])))
        put("REMOTE.TAP", "Phone tap", "bool", tap and vis)
        put("REMOTE.HOLD", "Phone hold", "bool", hold and vis)
        put("REMOTE.RELEASE", "Phone release", "bool", rel and vis)
        put("REMOTE.SLIDER", "Phone slider", "float", slider if vis else 0.0)
        put("REMOTE.BTN.A", "Phone button A", "bool", bool(st.get("REMOTE.BTN.A")) and vis)
        put("REMOTE.BTN.B", "Phone button B", "bool", bool(st.get("REMOTE.BTN.B")) and vis)
        put("REMOTE.BTN.X", "Phone button X", "bool", bool(st.get("REMOTE.BTN.X")) and vis)
        put("REMOTE.BTN.Y", "Phone button Y", "bool", bool(st.get("REMOTE.BTN.Y")) and vis)
        # swipe from last xy delta stored
        put("REMOTE.SWIPE.LEFT", "Phone swipe left", "bool", False)
        put("REMOTE.SWIPE.RIGHT", "Phone swipe right", "bool", False)


def _lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"
