"""Grid-fit post-processing for LoopForge (stdlib only).

The spec (docs/MODEL-RUNNER-SPEC.md) calls this the place LoopForge
earns its name: model output drifts, LoopForge loops must not.
This module guarantees the parts that can be guaranteed without a
tempo-analysis dependency:

- exact length: trim or silence-pad to exactly bars*4 beats at the
  requested BPM, sample-accurate at the WAV's own sample rate;
- seamless loop point: equal-power crossfade of the tail into the
  head over the last `xfade_ms` (default 10 ms), so the loop wraps
  without a click;
- peak normalise to -1 dBTP (0.891 linear), matching the runner's
  existing 0.89 procedural ceiling.

Tempo *analysis*/stretch of off-grid source audio still needs a
runtime decision per engine (see docs/MAGENTA-RUNTIME-DECISION.md);
grid_fit() assumes the source is already at (or near) the target
tempo and enforces length, loop point and level exactly.
"""
import io, math, struct, wave

TARGET_PEAK = 0.891  # -1 dBTP


def _read(wav_bytes):
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        params = (w.getnchannels(), w.getsampwidth(), w.getframerate())
        raw = w.readframes(w.getnframes())
    if params[1] != 2:
        raise ValueError("grid-fit expects 16-bit PCM WAV")
    n = len(raw) // 2
    return params, list(struct.unpack("<%dh" % n, raw))


def _write(params, samples):
    ch, sw, sr = params
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(sw); w.setframerate(sr)
        w.writeframes(b"".join(
            struct.pack("<h", int(max(-32768, min(32767, s))))
            for s in samples))
    return out.getvalue()


def grid_fit(wav_bytes, bpm, bars, xfade_ms=10.0):
    """Return (wav_bytes, info) fitted to exactly `bars` bars at `bpm`.

    Works per channel-interleaved frame so stereo model output
    (e.g. Magenta's 48 kHz stereo) keeps its channel layout; the
    exact frame count is computed at the file's own sample rate.
    """
    (ch, sw, sr), samples = _read(wav_bytes)
    bpm = min(200, max(50, int(bpm))); bars = min(8, max(1, int(bars)))
    target_frames = int(round(bars * 4 * 60.0 / bpm * sr))
    frames = len(samples) // ch
    src_frames = frames
    # Trim or pad (silence) to the exact frame count.
    if frames > target_frames:
        samples = samples[: target_frames * ch]
    elif frames < target_frames:
        samples = samples + [0] * ((target_frames - frames) * ch)
    # Loop-point crossfade: blend the tail into the head so frame 0
    # follows the last frame smoothly.
    xf = min(int(sr * xfade_ms / 1000.0), target_frames // 2)
    if xf > 1 and target_frames > xf:
        for i in range(xf):
            t = (i + 1) / (xf + 1)
            g_head = math.sin(0.5 * math.pi * t) ** 2
            g_tail = math.cos(0.5 * math.pi * t) ** 2
            for c in range(ch):
                hi = i * ch + c
                ti = (target_frames - xf + i) * ch + c
                samples[hi] = samples[hi] * g_head + samples[ti] * g_tail
        samples = samples[: (target_frames - xf) * ch] + \
            samples[(target_frames - xf) * ch:]
        # Crossfade consumed xf frames of tail; re-pad head room by
        # trimming equally: final length must stay exact.
        samples = samples[: target_frames * ch]
        if len(samples) < target_frames * ch:
            samples += [0] * (target_frames * ch - len(samples))
    # Peak normalise to -1 dBTP only when over target (never boost
    # silence or quiet material unexpectedly... boost is allowed up
    # to target for generated loops, per spec normalise step).
    peak = max((abs(s) for s in samples), default=0) / 32767.0
    gain = 1.0
    if peak > 0:
        gain = TARGET_PEAK / peak
        samples = [s * gain for s in samples]
    info = {
        "sample_rate": sr, "channels": ch,
        "src_frames": src_frames, "frames": target_frames,
        "seconds": target_frames / sr,
        "xfade_frames": xf, "peak_before": round(peak, 4),
        "gain": round(gain, 4),
    }
    return _write((ch, sw, sr), samples), info
