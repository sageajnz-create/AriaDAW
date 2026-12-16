"""Magenta adapter tests: licence-first, Route A live path, honest absence."""
import base64, io, json, math, os, struct, sys, threading, urllib.request, urllib.error, wave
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
assert plan["licence_gate"]["download_gb"] == 1.235
assert plan["licence_gate"]["size_bytes"] == 1326277984
assert "Magenta" in plan["attribution"] and "CC-BY-4.0" in plan["attribution"]

wav = mag.silent_wav(plan["seconds"])
with wave.open(io.BytesIO(wav)) as w:
    assert abs(w.getnframes() / w.getframerate() - plan["seconds"]) < 0.01

assert mag.plan_loop(bpm=999, bars=99)["bpm"] == 200
assert mag.plan_loop(bpm=999, bars=99)["bars"] == 8

# download_model still refuses: no implicit downloads, ever
try:
    mag.download_model(); raise AssertionError("download_model must refuse")
except NotImplementedError as e:
    assert "CC-BY-4.0" in str(e)

# Absence honesty: point env at missing files, errors must name the piece
os.environ["LOOPFORGE_MAGENTA_MODEL"] = "/nonexistent/magenta.gguf"
os.environ["LOOPFORGE_AUDIOCPP_CLI"] = "/nonexistent/audiocpp_cli"
assert mag.weights_present() is False and mag.binary_present() is False
try:
    mag.generate(); raise AssertionError("must refuse without weights")
except NotImplementedError as e:
    assert "weights not present" in str(e) and "CC-BY-4.0" in str(e)
os.environ.pop("LOOPFORGE_MAGENTA_MODEL")
if mag.weights_present():
    os.environ["LOOPFORGE_AUDIOCPP_CLI"] = "/nonexistent/audiocpp_cli"
    try:
        mag.generate(); raise AssertionError("must refuse without binary")
    except NotImplementedError as e:
        assert "audio.cpp CLI not present" in str(e)
    os.environ.pop("LOOPFORGE_AUDIOCPP_CLI")

# Backend selection: cpu default, vulkan opt-in, typos fail loudly.
# build_cmd is pure, so this pins the flag without running inference.
os.environ.pop("LOOPFORGE_AUDIOCPP_BACKEND", None)
assert mag.backend() == "cpu"
cmd = mag.build_cmd(plan, "out.wav")
assert cmd[cmd.index("--backend") + 1] == "cpu", cmd
os.environ["LOOPFORGE_AUDIOCPP_BACKEND"] = "vulkan"
assert mag.backend() == "vulkan"
cmd = mag.build_cmd(plan, "out.wav")
assert cmd[cmd.index("--backend") + 1] == "vulkan", cmd
os.environ["LOOPFORGE_AUDIOCPP_BACKEND"] = "vulcan"
try:
    mag.backend(); raise AssertionError("typo backend must refuse")
except ValueError as e:
    assert "vulcan" in str(e) and "vulkan" in str(e)
os.environ.pop("LOOPFORGE_AUDIOCPP_BACKEND")

# runner contract: dry_run 200 with plan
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

reg = json.loads((Path(__file__).parent.parent / "runner" / "registry.json").read_text())
mag_entry = next(e for e in reg["engines"] if e["id"] == "magenta")
assert mag_entry["size_gb"] == 1.235 and mag_entry["size_bytes"] == 1326277984
assert "Route A" in mag_entry["download"]

if mag.weights_present() and mag.binary_present():
    # LIVE path: real generation through the runner, grid-fit exact.
    # 1 bar @ 200 BPM = 1.2 s keeps CPU time down; duration is exact
    # after grid-fit regardless of the model's raw chunk length.
    code, body = post({"engine": "magenta", "prompt": "deep dub reggae",
                       "bpm": 200, "bars": 1, "seed": 7})
    assert code == 200 and body["dry_run"] is False, body
    assert body["seconds"] == 1 * 4 * 60 / 200, body["seconds"]
    wav = base64.b64decode(body["wav_base64"])
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getframerate() == 48000 and w.getnchannels() == 2
        n, ch = w.getnframes(), w.getnchannels()
        raw = w.readframes(n)
    samples = struct.unpack("<%dh" % (n * ch), raw)
    rms = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32767
    peak = max(abs(s) for s in samples) / 32767
    assert rms > 0.001 and peak > 0.01, (rms, peak)  # non-silent
    assert body["grid_fit"]["frames"] == n
    assert body["generation"]["generation_seconds"] > 0
    print(f"LIVE magenta: rms={rms:.4f} peak={peak:.4f} "
          f"gen={body['generation']['generation_seconds']}s")
else:
    # Absent case at runner level: precise 501, licence gate attached
    code, body = post({"engine": "magenta", "prompt": "deep dub"})
    assert code == 501 and "not present" in body["error"], body
    assert "CC-BY-4.0" in body["licence_gate"]["licence"]

print("ALL MAGENTA ADAPTER TESTS PASS")
