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

# AI slot: 501 with licence info, never silent
code, body = post("/generate", {"engine": "ace-step", "prompt": "deep dub"})
assert code == 501 and "MIT" in body["engine"]["licence"]

# unknown engine
code, _ = post("/generate", {"engine": "nope"})
assert code == 400

print("ALL RUNNER TESTS PASS")
