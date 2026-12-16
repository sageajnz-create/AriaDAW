import io, math, struct, sys, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "runner"))
from gridfit import grid_fit

def mk(sr, ch, secs, amp=12000):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b"".join(
            struct.pack("<h", int(amp * math.sin(2 * math.pi * 220 * i / sr)))
            for i in range(int(sr * secs)) for _ in range(ch)))
    return out.getvalue()

def frames(wav_bytes):
    with wave.open(io.BytesIO(wav_bytes)) as w:
        return w.getnframes(), w.getframerate(), w.getnchannels()

# 48 kHz stereo (Magenta-shaped) trimmed to exact 1 bar @ 120 BPM = 2.0 s
out, info = grid_fit(mk(48000, 2, 3.0), bpm=120, bars=1)
n, sr, ch = frames(out)
assert (n, sr, ch) == (96000, 48000, 2), (n, sr, ch)
assert abs(info["seconds"] - 2.0) < 1e-9
# 44.1 kHz mono padded to exact 4 bars @ 90 BPM = 10.6667 s
out, info = grid_fit(mk(44100, 1, 1.0), bpm=90, bars=4)
n, sr, ch = frames(out)
assert abs(n / sr - 4 * 4 * 60 / 90) < 0.001, n / sr
# Peak normalised to -1 dBTP (0.891) after fit
with wave.open(io.BytesIO(out)) as w:
    raw = w.readframes(w.getnframes())
peak = max(abs(s) for s in struct.unpack("<%dh" % (len(raw) // 2), raw)) / 32767
assert 0.88 < peak <= 0.892, peak
# Silence stays silence, exact length
out, _ = grid_fit(mk(44100, 1, 0.5, amp=0), bpm=60, bars=2)
n, sr, _ = frames(out)
assert abs(n / sr - 8.0) < 0.001
print("ALL GRIDFIT TESTS PASS")
