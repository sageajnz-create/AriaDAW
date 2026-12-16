"""Magenta adapter tests: licence-first, no weights, exact-bar plan."""
import base64, io, json, sys, threading, urllib.request, urllib.error, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "runner"))
import magenta_adapter as mag
import runner
from http.server import ThreadingHTTPServer

plan = mag.plan_loop(prompt="deep dub skank", vibe="dub", bpm=90, key=11, bars=8, seed=42)
assert plan["seconds"] == round(8 * 4 * 60 / 90, 3), plan["seconds"]
assert plan["key"] == "B"
assert "90 BPM" in plan["magenta_request"]["prompt"]
assert plan["magenta_request"]["duration"] == plan["seconds"]
assert "CC-BY-4.0" in plan["licence_gate"]["licence"]
assert plan["licence_gate"]["download_gb"] == 2.26
assert "Magenta" in plan["attribution"] and "CC-BY-4.0" in plan["attribution"]
assert plan["weights_present"] is False  # nothing downloaded overnight

wav = mag.silent_wav(plan["seconds"])
with wave.open(io.BytesIO(wav)) as w:
    assert abs(w.getnframes() / w.getframerate() - plan["seconds"]) < 0.01

assert mag.plan_loop(bpm=999, bars=99)["bpm"] == 200
assert mag.plan_loop(bpm=999, bars=99)["bars"] == 8

for fn in (mag.download_model, mag.generate):
    try:
        fn(); raise AssertionError("must refuse without weights/go")
    except NotImplementedError as e:
        assert "CC-BY-4.0" in str(e)

# runner contract: dry_run 200 with plan, real generate 501 licence-first
srv = ThreadingHTTPServer(("127.0.0.1", 0), runner.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
def post(obj):
    req = urllib.request.Request(base + "/generate", data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req); return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())

code, body = post({"engine": "magenta", "dry_run": True, "bpm": 74, "bars": 4, "seed": 7})
assert code == 200 and body["dry_run"] is True and body["engine"] == "magenta", body
assert body["seconds"] == round(4 * 4 * 60 / 74, 3)
assert "CC-BY-4.0" in body["plan"]["licence_gate"]["licence"]
wav = base64.b64decode(body["wav_base64"])
with wave.open(io.BytesIO(wav)) as w:
    assert abs(w.getnframes() / w.getframerate() - body["seconds"]) < 0.01

code, body = post({"engine": "magenta", "prompt": "deep dub"})
assert code == 501 and "CC-BY-4.0" in body["engine"]["licence"], body
assert body["engine"]["size_gb"] == 2.26

print("ALL MAGENTA ADAPTER TESTS PASS")
