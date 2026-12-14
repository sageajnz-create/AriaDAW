"""ACE-Step 1.5 adapter stub for LoopForge (spike, branch-only).

Tempo-locked plan builder for Aria's existing acestep.cpp path.
No model weights are downloaded or loaded here; dry-run returns the
exact-bar plan and a silent WAV of exactly the loop length so the
/generate contract can be exercised end to end without weights.

Design notes (see verdict doc):
- Reuse Aria's acestep.cpp GGUF engine (Vulkan on RX 6650 XT), do NOT
  build a second Python/PyTorch ROCm stack. gfx1032 is not officially
  ROCm-supported; Aria already solved this with GGML Vulkan.
- Licence (MIT) and download size are surfaced before any download;
  the download path itself is stubbed and refuses to run.
- Exact bars at exact BPM: duration is derived from bpm/bars, never
  free-form. Grid-fit post-processing (stretch/trim/crossfade) lands
  with the real wiring; the plan records where it applies.
"""
import io, struct, wave

SR = 44100
KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

LICENCE_GATE = {
    "engine": "ace-step",
    "model": "ACE-Step 1.5 Turbo (GGUF Q8_0 via acestep.cpp)",
    "licence": "MIT",
    "download_gb": 6.2,
    "note": "Licence and size shown before any download. "
            "Reuses Aria's existing GGUF set where present; "
            "no download happens in this spike.",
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
        "engine": "ace-step",
        "dry_run": True,
        "bpm": bpm,
        "bars": bars,
        "key": key_name,
        "seed": int(seed),
        "seconds": round(seconds, 3),
        "frames": int(SR * seconds),
        "licence_gate": LICENCE_GATE,
        # Payload shape mirrors Aria's acestep.cpp server (engine/test-request.json).
        "acestep_request": {
            "caption": ", ".join(caption_bits),
            "duration": round(seconds, 3),
            "inference_steps": 8,
            "guidance_scale": 1.0,
            "shift": 3.0,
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
    """Stubbed on purpose: spike downloads nothing. Real wiring reuses
    Aria's model manager (resumable, checksummed) after licence gate."""
    raise NotImplementedError(
        "ACE-Step download is stubbed in this spike; licence MIT, "
        "~6.2 GB, shown to user before any real download.")
