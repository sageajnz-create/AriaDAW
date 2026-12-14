"""ACE-Step adapter stub tests: no weights, exact-bar plan only."""
import io, sys, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "runner"))
import ace_step_adapter as ace

plan = ace.plan_loop(prompt="deep dub skank", vibe="dub", bpm=90, key=11, bars=8, seed=42)
assert plan["seconds"] == round(8 * 4 * 60 / 90, 3), plan["seconds"]
assert plan["key"] == "B"
assert "90 BPM" in plan["acestep_request"]["caption"]
assert plan["acestep_request"]["duration"] == plan["seconds"]
assert plan["licence_gate"]["licence"] == "MIT"
assert plan["licence_gate"]["download_gb"] > 0

wav = ace.silent_wav(plan["seconds"])
with wave.open(io.BytesIO(wav)) as w:
    assert abs(w.getnframes() / w.getframerate() - plan["seconds"]) < 0.01

# clamping keeps the contract sane
assert ace.plan_loop(bpm=999, bars=99)["bpm"] == 200
assert ace.plan_loop(bpm=999, bars=99)["bars"] == 8

# download path refuses in the spike
try:
    ace.download_model()
    raise AssertionError("download must be stubbed")
except NotImplementedError:
    pass

print("ALL ACE-STEP ADAPTER TESTS PASS")
