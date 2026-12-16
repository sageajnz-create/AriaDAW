"""Magenta RealTime 2 Small adapter for LoopForge (licence-first, dry-run).

Wires the Magenta engine slot end to end behind the runner contract
(docs/MODEL-RUNNER-SPEC.md) without downloading any model weights:
- plan_loop() builds the exact-bar, tempo-locked generation plan.
- silent_wav() returns contract filler of exactly the loop length so
  POST /generate {"engine":"magenta","dry_run":true} exercises the
  full pipe (plan + WAV shape) with zero model risk.
- download_model() is stubbed and refuses: licence (CC-BY-4.0,
  attribution required) verified 2026-12-17, but the official JAX
  download is ~2.26 GB total, not the ~1.3 GB first recorded (that
  figure matches only the third-party audio.cpp GGUF Q8_0 file,
  1.24 GiB). Sage's route decision is pending; see
  docs/MAGENTA-RUNTIME-DECISION.md.
- generate() refuses until weights are present locally AND a runtime
  route (audio.cpp / ONNX Runtime per spec) is chosen on Sage's AMD
  desktop; it never downloads implicitly and never phones home.

Attribution (CC-BY-4.0): Magenta RealTime 2 Small by Google Magenta.
Any loop generated with the real model must credit Magenta / CC-BY-4.0
in its export metadata; the plan carries the attribution string so the
UI/exporter cannot forget it.
"""
import io, os, struct, wave
from pathlib import Path

SR = 44100
KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

LICENCE_GATE = {
    "engine": "magenta",
    "model": "Magenta RealTime 2 Small",
    "licence": "CC-BY-4.0 (attribution required)",
    "attribution": "Generated with Magenta RealTime 2 Small by Google "
                   "Magenta, licensed under CC-BY-4.0.",
    "download_gb": 2.26,  # official JAX set; GGUF Q8_0 route is 1.24 GiB
    "ram_gb": 4,
    "note": "Licence CC-BY-4.0 verified 2026-12-17. Official JAX set "
            "is ~2.26 GB; audio.cpp GGUF Q8_0 is 1.24 GiB (third-party "
            "conversion). No weights are downloaded by this adapter; "
            "download path is stubbed pending Sage's route decision "
            "(docs/MAGENTA-RUNTIME-DECISION.md).",
}


def model_path():
    """Local weights location if Sage has placed them; never fetched."""
    p = os.environ.get("LOOPFORGE_MAGENTA_MODEL", "")
    return Path(p) if p else None


def weights_present():
    p = model_path()
    return bool(p and p.exists())


def status():
    return {
        "engine": "magenta",
        "dry_run": True,
        "weights_present": weights_present(),
        "licence_gate": LICENCE_GATE,
    }


def plan_loop(prompt="", vibe="dub", bpm=90, key=9, bars=4, seed=1523):
    """Build the tempo-locked generation plan. Pure, no weights needed."""
    bpm = min(200, max(50, int(bpm)))
    bars = min(8, max(1, int(bars)))
    seconds = bars * 4 * 60.0 / bpm
    key_name = KEY_NAMES[int(key) % 12]
    caption_bits = [prompt.strip()] if prompt and prompt.strip() else []
    caption_bits += [
        f"{vibe} loop, instrumental, no vocals",
        f"exactly {bpm} BPM, key of {key_name} minor",
        f"{bars}-bar seamless loop, steady groove, loopable ending",
    ]
    return {
        "engine": "magenta",
        "dry_run": True,
        "bpm": bpm,
        "bars": bars,
        "key": key_name,
        "seed": int(seed),
        "seconds": round(seconds, 3),
        "frames": int(SR * seconds),
        "licence_gate": LICENCE_GATE,
        "attribution": LICENCE_GATE["attribution"],
        "weights_present": weights_present(),
        # Payload shape for the eventual local runtime (audio.cpp /
        # ONNX Runtime per MODEL-RUNNER-SPEC); not sent anywhere.
        "magenta_request": {
            "prompt": ", ".join(caption_bits),
            "duration": round(seconds, 3),
            "bpm": bpm,
            "seed": int(seed),
        },
        "grid_fit": "pending real wiring: analyse tempo, stretch to exact "
                    "BPM, trim to whole bars, crossfade loop point, "
                    "-1 dBTP normalise",
    }


def silent_wav(seconds):
    """Silent WAV of exactly `seconds` — contract filler for dry-run."""
    n = int(SR * seconds)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(struct.pack("<%dh" % n, *([0] * n)))
    return out.getvalue()


def download_model(*_args, **_kwargs):
    """Stubbed on purpose: overnight build downloads nothing. Real
    wiring needs Sage's route decision (official JAX ~2.26 GB vs
    audio.cpp GGUF 1.24 GiB) after the 2026-12-17 size correction,
    then resumable download with SHA256 via runner.download_model."""
    raise NotImplementedError(
        "Magenta download is stubbed; licence CC-BY-4.0 (attribution "
        "required); official set ~2.26 GB, GGUF route 1.24 GiB, shown to user before any real download.")


def generate(*_args, **_kwargs):
    """Real inference: refuses until weights exist locally and a
    runtime route is picked/tested on Sage's AMD desktop."""
    if not weights_present():
        raise NotImplementedError(
            "Magenta weights not present locally and download is "
            "stubbed (CC-BY-4.0; official ~2.26 GB / GGUF 1.24 GiB, route decision pending). Use dry_run for the plan.")
    raise NotImplementedError(
        "Magenta weights found but runtime route not wired yet; "
        "chosen path is audio.cpp GGUF (Vulkan/CPU) with JAX-CPU "
        "reference fallback, pending Sage's size/route decision "
        "(docs/MAGENTA-RUNTIME-DECISION.md); no inference run.")
