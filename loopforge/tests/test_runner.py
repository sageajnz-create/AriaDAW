import base64, io, json, sys, threading, urllib.request, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "runner"))
import runner
from http.server import ThreadingHTTPServer

srv = ThreadingHTTPServer(("127.0.0.1", 0), runner.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"

def get(p):
    return json.loads(urllib.request.urlopen(base + p).read())

def post(p, obj):
    req = urllib.request.Request(base + p, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(req).status, json.loads(urllib.request.urlopen(req).read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())

assert get("/health")["ok"]
engines = get("/engines")["engines"]
assert {e["id"] for e in engines} == {"procedural", "magenta", "stable-audio", "ace-step"}
assert all(e["licence"] for e in engines), "licence-first rule"

# procedural generate: exact bars
req = urllib.request.Request(base + "/generate",
    data=json.dumps({"engine": "procedural", "vibe": "dub", "bpm": 74, "bars": 4, "seed": 7}).encode(),
    headers={"Content-Type": "application/json"})
res = json.loads(urllib.request.urlopen(req).read())
wav = base64.b64decode(res["wav_base64"])
with wave.open(io.BytesIO(wav)) as w:
    frames, sr = w.getnframes(), w.getframerate()
assert abs(frames / sr - 4 * 4 * 60 / 74) < 0.01, frames / sr
assert res["seconds"] == round(4 * 4 * 60 / 74, 3)

import math, os, struct as _struct
# grid-fit unit checks: wrong-length stereo in, exact frames + -1 dBTP out
def _wav24(sr, ch, frames, freq):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(3); w.setframerate(sr)
        parts = []
        for i in range(frames):
            v = int(0.9 * math.sin(2 * math.pi * freq * i / sr) * 8388607)
            parts.append(v.to_bytes(3, "little", signed=True) * ch)
        w.writeframes(b"".join(parts))
    return out.getvalue()

want = 4 * 4 * 60 / 74
fitted, secs = runner.grid_fit(_wav24(48000, 2, int(want * 48000 * 1.07), 220), 74, 4)
with wave.open(io.BytesIO(fitted)) as w:
    assert w.getnframes() == round(want * 48000), w.getnframes()
    assert abs(w.getnframes() / w.getframerate() - want) < 1 / 48000
    raw = w.readframes(w.getnframes())
peak = max(abs(v) for v in _struct.unpack(f"<{len(raw)//2}h", raw)) / 32768
assert peak <= 0.8913 + 1e-4, peak
assert secs == want

# ace-step slot with no Aria engine answering: 503, licence-first, never silent
os.environ["ARIA_ENGINE_URL"] = "http://127.0.0.1:1"
engines = get("/engines")["engines"]
ace = next(e for e in engines if e["id"] == "ace-step")
assert ace["available"] is False and "MIT" in ace["licence"]
code, body = post("/generate", {"engine": "ace-step", "prompt": "deep dub"})
assert code == 503 and "MIT" in body["engine"]["licence"], (code, body)

# still-unwired slots keep the 501 contract
code, body = post("/generate", {"engine": "magenta", "prompt": "draft"})
assert code == 501 and "CC-BY" in body["engine"]["licence"]

# --- mock Aria engine: /props, /lm, /synth, /job, multipart result ---------
from http.server import BaseHTTPRequestHandler
mock_seen = {}
class MockAria(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _json(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/health":
            self._json({"ok": True})
        elif self.path == "/props":
            self._json({"models": ["acestep-5Hz-lm-1.7B-Q8_0.gguf",
                                   "acestep-v15-turbo-Q8_0.gguf",
                                   "acestep-v15-sft-Q8_0.gguf"]})
        elif self.path.startswith("/job?"):
            if "result=1" in self.path:
                if "id=lm1" in self.path:
                    self._json([{"caption": "deep dub loop", "codes": [1, 2, 3]}])
                else:
                    wav = _wav24(48000, 2, int(want * 48000 * 0.93), 110)  # 7% short
                    body = (b"--ace-batch-boundary\r\nContent-Type: audio/wav\r\n\r\n"
                            + wav +
                            b"\r\n--ace-batch-boundary\r\nContent-Type: application/octet-stream\r\n\r\n"
                            + b"L" * 64 + b"\r\n--ace-batch-boundary--")
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/mixed")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers(); self.wfile.write(body)
            else:
                self._json({"status": "done"})
        else:
            self._json({})
    def do_POST(self):
        mock_seen[self.path] = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        self._json({"id": "lm1" if self.path == "/lm" else "sy1"})

mock = ThreadingHTTPServer(("127.0.0.1", 0), MockAria)
threading.Thread(target=mock.serve_forever, daemon=True).start()
os.environ["ARIA_ENGINE_URL"] = f"http://127.0.0.1:{mock.server_address[1]}"

code, body = post("/generate", {"engine": "ace-step", "prompt": "deep dub", "bpm": 74,
                                "key": "G minor", "bars": 4, "seed": 1523})
assert code == 200, (code, body)
assert mock_seen["/lm"]["lyrics"] == "[Instrumental]"
assert mock_seen["/lm"]["bpm"] == 74 and mock_seen["/lm"]["keyscale"] == "G minor"
assert body["grid_fit"]["lm_model"].startswith("acestep-5Hz-lm-1.7B")
wav = base64.b64decode(body["wav_base64"])
with wave.open(io.BytesIO(wav)) as w:
    assert w.getnframes() == round(want * 48000), "grid-fit must land on exact frames"
assert body["seconds"] == round(want, 3)

# unknown engine
code, _ = post("/generate", {"engine": "nope"})
assert code == 400

print("ALL RUNNER TESTS PASS")
