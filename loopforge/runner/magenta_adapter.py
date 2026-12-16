"""Magenta RealTime 2 Small adapter for LoopForge (Route A: audio.cpp GGUF).

Live since 2026-12-17 (Sage chose Route A and approved running the
official prebuilt audio.cpp binary):
- plan_loop() builds the exact-bar, tempo-locked generation plan.
- silent_wav() returns contract filler for dry_run requests.
- generate() runs the verified audio.cpp CLI (prebuilt
  v0.9.8-mr3-acemusic, CPU backend) on the local GGUF weights and
  returns the raw 48 kHz stereo WAV; the runner passes it through
  grid-fit, which is LoopForge's tempo lock (Magenta has no BPM
  conditioning of its own).
- Missing pieces are reported precisely: no weights -> say so, no
  binary -> say so. Nothing is ever downloaded implicitly.

Weights: magenta-rt2-small-q8_0.gguf, 1,326,277,984 bytes (1.235 GiB),
SHA256 0b09d7a32bbb0e389fc204dd7be996a5c908699db34fbf0b3eb42f27ae2d3d99,
from https://huggingface.co/audio-cpp/Magenta-RealTime-2-GGUF,
a conversion of google/magenta-realtime-2. Stored in models/
(git-ignored, never committed).

Attribution (CC-BY-4.0): Magenta RealTime 2 Small by Google Magenta.
audio.cpp inference code is Apache-2.0.
"""
import io, os, struct, subprocess, sys, tempfile, time, wave
from pathlib import Path

SR = 44100  # plan maths rate; model output is 48 kHz stereo (grid-fit handles it)
MODEL_SR = 48000
KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
HERE = Path(__file__).resolve().parent
DEFAULT_MODEL = HERE / "models" / "magenta-rt2-small-q8_0.gguf"
DEFAULT_CLI = HERE / "bin" / "audiocpp" / (
    "audiocpp_cli.exe" if sys.platform.startswith("win") else "audiocpp_cli")
# Backends verified for this adapter's CLI shape. CPU is the proven
# default; Vulkan is the RX 6650 XT path (Windows Vulkan-portable
# build). Anything else must be verified before it is added here,
# so a typo fails loudly instead of silently benchmarking CPU.
BACKENDS = ("cpu", "vulkan")
MODEL_SHA256 = "0b09d7a32bbb0e389fc204dd7be996a5c908699db34fbf0b3eb42f27ae2d3d99"
MODEL_BYTES = 1326277984

LICENCE_GATE = {
    "engine": "magenta",
    "model": "Magenta RealTime 2 Small",
    "licence": "CC-BY-4.0 (attribution required)",
    "attribution": "Generated with Magenta RealTime 2 Small by Google "
                   "Magenta, licensed under CC-BY-4.0.",
    "download_gb": 1.235,
    "size_bytes": MODEL_BYTES,
    "ram_gb": 4,
    "runtime": "audio.cpp v0.9.8-mr3-acemusic (Apache-2.0), prebuilt "
               "Ubuntu x64 CPU-portable binary, approved by Sage "
               "2026-12-17",
    "note": "Route A chosen by Sage 2026-12-17: audio.cpp GGUF Q8_0 "
            "single file, 1,326,277,984 bytes, SHA256 " + MODEL_SHA256 +
            ". Official JAX set (~2.26 GB) not used. Weights are local "
            "only and never downloaded by this adapter.",
}


def model_path():
    """Local GGUF weights: env override, else the default models/ path."""
    p = os.environ.get("LOOPFORGE_MAGENTA_MODEL", "")
    return Path(p) if p else DEFAULT_MODEL


def weights_present():
    p = model_path()
    return bool(p and p.exists() and p.stat().st_size == MODEL_BYTES)


def cli_path():
    p = os.environ.get("LOOPFORGE_AUDIOCPP_CLI", "")
    return Path(p) if p else DEFAULT_CLI


def binary_present():
    p = cli_path()
    return bool(p and p.exists() and os.access(p, os.X_OK))


def backend():
    """audio.cpp backend: LOOPFORGE_AUDIOCPP_BACKEND, default cpu."""
    b = os.environ.get("LOOPFORGE_AUDIOCPP_BACKEND", "cpu").strip().lower()
    if b not in BACKENDS:
        raise ValueError(
            "LOOPFORGE_AUDIOCPP_BACKEND=%r is not a verified backend "
            "for this adapter (expected one of: %s)"
            % (b, ", ".join(BACKENDS)))
    return b


def status():
    return {
        "engine": "magenta",
        "dry_run": False,
        "live": weights_present() and binary_present(),
        "weights_present": weights_present(),
        "binary_present": binary_present(),
        "model_path": str(model_path()),
        "cli_path": str(cli_path()),
        "backend": backend(),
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
        "dry_run": False,
        "bpm": bpm,
        "bars": bars,
        "key": key_name,
        "seed": int(seed),
        "seconds": round(seconds, 3),
        "frames": int(MODEL_SR * seconds),
        "licence_gate": LICENCE_GATE,
        "attribution": LICENCE_GATE["attribution"],
        "weights_present": weights_present(),
        "binary_present": binary_present(),
        "magenta_request": {
            "prompt": ", ".join(caption_bits),
            "duration": round(seconds, 3),
            "bpm": bpm,
            "seed": int(seed),
        },
        "grid_fit": "applied by runner after generation: trim/pad to "
                    "exact bars at BPM, loop-point crossfade, "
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
    """No implicit downloads, ever. The GGUF was fetched once, with
    Sage's approval, from the audio.cpp HuggingFace repo; see
    docs/MAGENTA-RUNTIME-DECISION.md Route A addendum."""
    raise NotImplementedError(
        "Magenta weights are not downloaded by this adapter "
        "(CC-BY-4.0; GGUF Q8_0 1,326,277,984 bytes from "
        "huggingface.co/audio-cpp/Magenta-RealTime-2-GGUF; place the "
        "file at loopforge/runner/models/magenta-rt2-small-q8_0.gguf).")


def missing_piece():
    """Precise name of what blocks live generation, or None."""
    if not weights_present():
        return ("Magenta weights not present: expected "
                "magenta-rt2-small-q8_0.gguf (1,326,277,984 bytes, "
                "CC-BY-4.0) at " + str(model_path()))
    if not binary_present():
        return ("audio.cpp CLI not present/executable: expected the "
                "prebuilt v0.9.8-mr3-acemusic audiocpp_cli at " +
                str(cli_path()) + " (or set LOOPFORGE_AUDIOCPP_CLI)")
    return None


def build_cmd(plan, out_wav, seed=1523, temperature=1.3, top_k=40,
              guidance_scale=3.0):
    """The exact audio.cpp CLI invocation for a plan. Pure, so tests
    can pin the backend flag without running inference."""
    return [str(cli_path()),
            "--model", str(model_path()),
            "--family", "magenta_realtime_2",
            "--task", "gen", "--backend", backend(),
            "--text", plan["magenta_request"]["prompt"],
            "--request-option", f"duration_sec={plan['seconds']}",
            "--request-option", f"seed={int(seed)}",
            "--request-option", f"temperature={temperature}",
            "--request-option", f"top_k={int(top_k)}",
            "--request-option", f"guidance_scale={guidance_scale}",
            "--out", out_wav, "--metrics"]


def generate(prompt="", vibe="dub", bpm=90, key=9, bars=4, seed=1523,
             temperature=1.3, top_k=40, guidance_scale=3.0):
    """Real inference via the audio.cpp CLI. Returns (wav_bytes, info)
    with the raw 48 kHz stereo model output; grid-fit is the runner's
    job. Raises NotImplementedError naming the precise missing piece."""
    miss = missing_piece()
    if miss:
        raise NotImplementedError(miss + " (CC-BY-4.0 licence gate).")
    plan = plan_loop(prompt=prompt, vibe=vibe, bpm=bpm, key=key,
                     bars=bars, seed=seed)
    with tempfile.TemporaryDirectory() as td:
        out_wav = str(Path(td) / "magenta.wav")
        cmd = build_cmd(plan, out_wav, seed=seed,
                        temperature=temperature, top_k=top_k,
                        guidance_scale=guidance_scale)
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=3600)
        wall = time.time() - t0
        if r.returncode != 0 or not Path(out_wav).exists():
            raise RuntimeError(
                "audio.cpp CLI failed (exit %s): %s" %
                (r.returncode, (r.stdout + r.stderr)[-500:]))
        wav_bytes = Path(out_wav).read_bytes()
    info = {
        "plan": plan,
        "generation_seconds": round(wall, 2),
        "backend": backend(),
        "runtime": LICENCE_GATE["runtime"],
        "attribution": LICENCE_GATE["attribution"],
    }
    return wav_bytes, info
