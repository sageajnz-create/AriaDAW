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


# --- Engine discovery (real wiring step 1, 2026-12-17) -------------
# Mirrors Aria's EnginePaths discovery (src-tauri/src/engine.rs):
# search order build-static/ace-server -> build/ace-server ->
# ace-server, under <repo>/engine/acestep.cpp and its parent, plus
# $LOOPFORGE_ACE_SERVER as an explicit override. Files containing
# Aria's "aria-dev-placeholder" marker are rejected, as in Aria.
import os
from pathlib import Path

ACE_PORT = 8422  # Aria's engine.rs port (PLAN.md's 8085 is stale)
PLACEHOLDER = b"aria-dev-placeholder"


def _repo_root():
    return Path(__file__).resolve().parents[2]


def find_ace_server():
    """Return Path to a real ace-server binary, or None."""
    override = os.environ.get("LOOPFORGE_ACE_SERVER", "")
    candidates = []
    if override:
        candidates.append(Path(override))
    root = _repo_root()
    for base in (root / "engine" / "acestep.cpp", root / "engine"):
        for sub in ("build-static", "build", ""):
            candidates.append(base / sub / "ace-server")
            candidates.append(base / sub / "ace-server.exe")
    for c in candidates:
        try:
            if c.is_file() and PLACEHOLDER not in c.read_bytes()[:4096]:
                return c
        except OSError:
            continue
    return None


def find_models_dir():
    """Aria's models resolution: $ARIA_MODELS_DIR, else a populated
    models/ beside the engine/repo. Returns Path or None."""
    env = os.environ.get("ARIA_MODELS_DIR", "")
    if env and Path(env).is_dir():
        return Path(env)
    root = _repo_root()
    for cand in (root / "engine" / "acestep.cpp" / "models",
                 root / "engine" / "models"):
        if cand.is_dir() and any(cand.glob("*.gguf")):
            return cand
    return None


def engine_status():
    srv = find_ace_server()
    models = find_models_dir()
    ggufs = sorted(p.name for p in models.glob("*.gguf")) if models else []
    return {
        "engine": "ace-step",
        "ace_server": str(srv) if srv else None,
        "models_dir": str(models) if models else None,
        "gguf_files": ggufs,
        "port": ACE_PORT,
        "ready": bool(srv and ggufs),
        "missing": ([] if srv else ["ace-server binary (run Aria setup: scripts/setup.sh --engine)"])
                   + ([] if ggufs else ["GGUF weights (Aria model manager / engine/fetch-models.sh, ~5.6 GB Standard set)"]),
    }


def generate(*_args, **_kwargs):
    """Real inference: refuses with the precise blocker until the
    engine binary and weights Aria already manages are present.
    The /lm -> /synth client lands once they are (see fallback
    scoping in docs/MAGENTA-RUNTIME-DECISION.md pass, 2026-12-17)."""
    st = engine_status()
    if not st["ready"]:
        raise NotImplementedError(
            "ACE-Step engine not ready: missing " + "; ".join(st["missing"])
            + ". LoopForge reuses Aria's acestep.cpp path; it does not "
              "download or build a second stack.")
    raise NotImplementedError(
        "ACE-Step engine and weights found, but the runner's "
        "/lm -> /synth client is not wired yet; no inference run.")
