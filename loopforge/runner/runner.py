#!/usr/bin/env python3
"""LoopForge runner: localhost-only engine server. Stdlib only, no deps.

Contract (docs/MODEL-RUNNER-SPEC.md):
  GET  /health   -> {"ok": true, "version": ...}
  GET  /engines  -> registry with licence/size/status per engine
  POST /generate -> {"wav_base64": ..., "bpm":..., "bars":..., "seconds":..., "engine":...}

Procedural engine is ready today; AI engines are licence-first slots that
return 501 with their registry entry until their model runner lands.
"""
import base64, hashlib, io, json, math, os, random, secrets, struct, sys, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "0.4.0"
HERE = Path(__file__).resolve().parent
REGISTRY = json.loads((HERE / "registry.json").read_text())
SR = 44100
PROG = {"reggae": [0, -4, 3, -2], "dub": [0, 0, -4, -2],
        "metalcore": [0, 0, 1, 0], "ambient": [0, -4, 8, 3]}


def mf(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def render_procedural(vibe="reggae", bpm=82, key=9, bars=4, seed=1523,
                      swing=12, energy=60):
    """Exact-bar procedural loop -> WAV bytes. Mirrors the web prototype."""
    if vibe not in PROG:
        vibe = "reggae"
    bpm = min(200, max(50, bpm)); bars = min(8, max(1, bars))
    spb = 60.0 / bpm; step = spb / 4; total = bars * 16
    dur = bars * 4 * spb; n = int(SR * dur)
    buf = [0.0] * n
    rand = random.Random(seed)
    root = 45 + (key % 12); prog = PROG[vibe]; E = energy / 100.0

    def add(t, fn, length):
        start = int(t * SR)
        for i in range(int(length * SR)):
            j = start + i
            if 0 <= j < n:
                buf[j] += fn(i / SR)

    def kick(t, v=1.0):
        add(t, lambda x: math.sin(2 * math.pi * (45 + 105 * math.exp(-x * 30)) * x)
            * 0.9 * v * math.exp(-x * 14), 0.3)

    def noise(t, v, decay, hp=False):
        prev = [0.0]
        def fn(x):
            w = rand.uniform(-1, 1)
            y = w - prev[0] if hp else w
            prev[0] = w
            return y * v * math.exp(-x * decay)
        add(t, fn, 0.35)

    def tone(t, midi, dur_s, v=0.3, saw=False):
        f = mf(midi)
        if saw:
            add(t, lambda x: (2 * ((f * x) % 1) - 1) * v * math.exp(-x * 3), dur_s)
        else:
            add(t, lambda x: math.sin(2 * math.pi * f * x) * v * math.exp(-x * 3), dur_s)

    for i in range(total):
        bar, s16 = divmod(i, 16)
        t = i * step + (step * swing / 100 if s16 % 2 else 0)
        chord = root + prog[bar % len(prog)]
        if vibe in ("reggae", "dub"):
            if s16 == 8:
                kick(t); noise(t, 0.5, 18)
            if s16 % 4 == 2:
                noise(t, 0.1 + 0.14 * E, 60, hp=True)
            if s16 in (0, 6, 10):
                tone(t, chord - 12, step * 3, 0.5)
            if s16 % 4 == 2:
                for nn in (0, 3, 7):
                    tone(t, chord + 12 + nn, step * 1.5, 0.12)
        elif vibe == "metalcore":
            if s16 % 4 == 0 or s16 in (10, 11):
                kick(t)
            if s16 in (4, 12):
                noise(t, 0.8, 16)
            if s16 % 2 == 0:
                noise(t, 0.2, 50, hp=True)
                tone(t, chord - 12, step * 1.8, 0.28, saw=True)
            if s16 == 0:
                for nn in (0, 7, 12):
                    tone(t, chord + nn, spb * 4, 0.07, saw=True)
        else:  # ambient
            if s16 == 0:
                for nn in (0, 3, 7, 14):
                    tone(t, chord + 12 + nn, spb * 4, 0.09)
            if s16 % 4 == 0:
                tone(t, chord - 12, spb * 2, 0.35)

    peak = max(1e-9, max(abs(s) for s in buf))
    scale = min(1.0, 0.89 / peak)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(
            struct.pack("<h", int(max(-1, min(1, s * scale)) * 32767))
            for s in buf))
    return out.getvalue(), dur


# ------------------------------------------------------------ grid-fit post
#
# Models drift: asked for 4 bars at 74 BPM, ACE-Step hands back audio a few
# percent long or short. Grid-fit stretches the render onto the exact target
# grid (linear resample by target/actual — a few percent of pitch shift,
# inaudible next to a broken loop), trims to whole bars, crossfades the loop
# point and normalises to -1 dBTP. Output length is guaranteed exact.

CEILING = 0.891250938  # -1 dBTP as a linear peak


def _read_wav(data):
    """(sr, channels, interleaved float samples) from WAV bytes (8/16/24/32-bit PCM)."""
    with wave.open(io.BytesIO(data), "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width == 1:
        samples = [(b - 128) / 128.0 for b in raw]
    elif width == 2:
        samples = [v / 32768.0 for v in struct.unpack(f"<{len(raw)//2}h", raw)]
    elif width == 3:
        samples = []
        for i in range(0, len(raw) - 2, 3):
            v = int.from_bytes(raw[i:i+3], "little", signed=True)
            samples.append(v / 8388608.0)
    elif width == 4:
        samples = [v / 2147483648.0 for v in struct.unpack(f"<{len(raw)//4}i", raw)]
    else:
        raise ValueError(f"unsupported WAV sample width {width}")
    return sr, ch, samples


def _write_wav16(sr, ch, samples):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b"".join(
            struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples))
    return out.getvalue()


def grid_fit(wav_data, bpm, bars):
    """Exact-grid WAV bytes + exact seconds. See module comment above."""
    bpm = min(200.0, max(50.0, float(bpm)))
    bars = min(8, max(1, int(bars)))
    seconds = bars * 4 * 60.0 / bpm
    sr, ch, samples = _read_wav(wav_data)
    frames_in = len(samples) // ch
    if frames_in == 0:
        raise ValueError("model returned no audio")
    target = int(round(seconds * sr))
    if target == frames_in:
        out = list(samples)
    else:
        ratio = frames_in / target
        out = [0.0] * (target * ch)
        for i in range(target):
            pos = i * ratio
            lo = int(pos)
            frac = pos - lo
            hi = min(lo + 1, frames_in - 1)
            for c in range(ch):
                a, b = samples[lo * ch + c], samples[hi * ch + c]
                out[i * ch + c] = a + (b - a) * frac
    # Equal-power crossfade of the tail into the head (loop-point click fix).
    xf = max(1, min(sr // 20, target // 8))
    for i in range(xf):
        phase = (i / xf) * (math.pi / 2)
        s_, c_ = math.sin(phase), math.cos(phase)
        for c in range(ch):
            head = out[i * ch + c]
            tail = out[(target - xf + i) * ch + c]
            out[i * ch + c] = head * c_ + tail * s_
    peak = max((abs(s) for s in out), default=0.0)
    if peak > 1e-9:
        gain = CEILING / peak
        out = [s * gain for s in out]
    return _write_wav16(sr, ch, out), seconds


# ------------------------------------------------------- Aria ACE-Step engine
#
# Aria already runs ACE-Step 1.5 locally via acestep.cpp, supervised by its
# Tauri app on http://127.0.0.1:8422 (src-tauri/src/engine.rs PORT). The
# ace-step slot reuses that engine and its downloaded models — there is no
# second ACE-Step stack here. Override with ARIA_ENGINE_URL.

class EngineUnavailable(RuntimeError):
    pass


def aria_engine_url():
    return os.environ.get("ARIA_ENGINE_URL", "http://127.0.0.1:8422").rstrip("/")


def _engine(method, path, obj=None, timeout=30):
    import urllib.request
    data = json.dumps(obj).encode() if obj is not None else None
    req = urllib.request.Request(aria_engine_url() + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def engine_reachable():
    try:
        _engine("GET", "/health", timeout=1)
        return True
    except Exception:
        return False


def _collect_ggufs(node, found):
    if isinstance(node, str):
        if node.endswith(".gguf"):
            found.add(Path(node).name)
    elif isinstance(node, list):
        for x in node:
            _collect_ggufs(x, found)
    elif isinstance(node, dict):
        for x in node.values():
            _collect_ggufs(x, found)


def _quant_rank(name):
    for tag, rank in (("-BF16", 5), ("-Q8_0", 4), ("-Q6_K", 3), ("-Q5_K_M", 2), ("-Q4_K_M", 1)):
        if tag in name:
            return rank
    return 0


def discover_models():
    """(lm_model, synth_model) names the Aria engine can load, or (None, None).

    Asks the engine's /props first; falls back to scanning a models folder.
    Ranking mirrors Aria's engine.rs: biggest LM for planning, then the
    fastest turbo DiT (standard before XL) at the best quantisation present.
    """
    names = set()
    try:
        _collect_ggufs(json.loads(_engine("GET", "/props", timeout=3)), names)
    except Exception:
        pass
    if not names:
        candidates = [os.environ.get("ARIA_MODELS_DIR"),
                      str(HERE.parent.parent / "engine" / "acestep.cpp" / "models"),
                      str(Path(os.environ.get("APPDATA", "")) / "org.aria.music" / "models"),
                      str(Path.home() / ".local/share/org.aria.music/models")]
        for d in candidates:
            if d and Path(d).is_dir():
                names.update(p.name for p in Path(d).glob("*.gguf"))
                break

    def lm_rank(n):
        return 3 if "-4B-" in n else 2 if "-1.7B-" in n else 1 if "-0.6B-" in n else 0

    lms = [n for n in names if "-lm-" in n]
    # sftturbo50 is a turbo-paced merge: count it with the fast family.
    turbos = sorted((n for n in names if "turbo" in n and "-xl-" not in n),
                    key=_quant_rank, reverse=True)
    xl_turbos = sorted((n for n in names if "-xl-turbo" in n), key=_quant_rank, reverse=True)
    sfts = sorted((n for n in names if ("sft" in n or "base" in n) and "sftturbo" not in n),
                  key=_quant_rank, reverse=True)
    lm = max(lms, key=lm_rank) if lms else None
    synth = (turbos or xl_turbos or sfts or [None])[0]
    return lm, synth


def _poll(job_id):
    import time
    for _ in range(1800):  # ~15 min ceiling, engine jobs are normally seconds
        status = json.loads(_engine("GET", f"/job?id={job_id}", timeout=10))
        word = status.get("status")
        if word == "done":
            return
        if word in ("failed", "cancelled"):
            raise RuntimeError(f"engine job {word}")
        time.sleep(0.5)
    raise RuntimeError("engine job timed out")


def generate_ace_step(req):
    """prompt + BPM + key + bars in, grid-fitted WAV out, via Aria's engine."""
    if not engine_reachable():
        raise EngineUnavailable(
            f"no ACE-Step engine answering at {aria_engine_url()} — "
            "start Aria (it supervises the engine) or set ARIA_ENGINE_URL")
    lm_model, synth_model = discover_models()
    if not lm_model or not synth_model:
        raise EngineUnavailable(
            "the Aria engine is up but no ACE-Step models were found — "
            "finish Aria's first-run download (or set ARIA_MODELS_DIR)")
    bpm = min(200, max(50, int(req.get("bpm", 82))))
    bars = min(8, max(1, int(req.get("bars", 4))))
    seconds = bars * 4 * 60.0 / bpm
    seed = req.get("seed", 1523)
    caption = (f"{req.get('vibe', '')} loop, {req.get('prompt', '').strip()}. "
               f"Exactly {bars} bars at {bpm} BPM, instrumental, no vocals.")
    if req.get("negative"):
        caption += f" Avoid: {req['negative']}."
    steps = 8 if "turbo" in synth_model else 50
    shift = 1.0 if "shift1" in synth_model else 3.0 if "turbo" in synth_model else 1.0
    lm_req = {"lm_model": lm_model, "synth_model": synth_model, "caption": caption,
              "lyrics": "[Instrumental]", "duration": seconds,
              "inference_steps": steps, "guidance_scale": 1.0, "shift": shift,
              "peak_clip": 0, "lm_temperature": 0.45, "bpm": bpm,
              "use_cot_caption": False}
    key = req.get("keyscale") or req.get("key")
    if isinstance(key, str) and key.strip():
        lm_req["keyscale"] = key
    if isinstance(seed, int) and seed >= 0:
        lm_req["seed"] = seed
    lm_id = json.loads(_engine("POST", "/lm", lm_req, timeout=60))["id"]
    _poll(lm_id)
    enriched = json.loads(_engine("GET", f"/job?id={lm_id}&result=1", timeout=60))
    if isinstance(enriched, list):
        enriched = enriched[0]
    enriched["output_format"] = "wav24"
    enriched["peak_clip"] = 0
    synth_id = json.loads(_engine("POST", "/synth", enriched, timeout=60))["id"]
    _poll(synth_id)
    body = _engine("GET", f"/job?id={synth_id}&result=1", timeout=120)
    audio = None
    for part in body.split(b"--ace-batch-boundary"):
        head, _, payload = part.partition(b"\r\n\r\n")
        if b"audio/" in head.lower():
            audio = payload[:-2] if payload.endswith(b"\r\n") else payload
    if audio is None:
        raise RuntimeError("engine reply contained no audio")
    wav, exact = grid_fit(audio, bpm, bars)
    return wav, exact, {"lm_model": lm_model, "synth_model": synth_model}


def download_model(url, dest, sha256=None):
    """Resumable download with SHA256 verification. Licence/size must be
    shown to the user before this is ever called (registry-first rule)."""
    import urllib.request
    dest = Path(dest); dest.parent.mkdir(parents=True, exist_ok=True)
    have = dest.stat().st_size if dest.exists() else 0
    req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
    with urllib.request.urlopen(req) as r, open(dest, "ab" if have and r.status == 206 else "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    if sha256:
        h = hashlib.sha256(dest.read_bytes()).hexdigest()
        if h != sha256.lower():
            raise ValueError(f"SHA256 mismatch for {dest.name}: got {h}")
    return dest


class Handler(BaseHTTPRequestHandler):
    token = None

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def _authed(self):
        return not self.token or self.headers.get("X-LoopForge-Token") == self.token

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True, "version": VERSION})
        elif self.path == "/engines":
            payload = json.loads(json.dumps(REGISTRY))  # copy; never mutate the registry
            for e in payload["engines"]:
                if e["id"] == "ace-step":
                    e["available"] = engine_reachable()
                    e["aria_engine_url"] = aria_engine_url()
                    e["hint"] = ("served by Aria's local ACE-Step engine — "
                                 "start Aria, no extra download beyond its model set"
                                 if e["available"] else
                                 "start Aria (or set ARIA_ENGINE_URL); licence and size above")
            self._send(200, payload)
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/generate":
            return self._send(404, {"error": "not found"})
        if not self._authed():
            return self._send(401, {"error": "bad token"})
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except Exception:
            return self._send(400, {"error": "bad json"})
        engine = req.get("engine", "procedural")
        entry = next((e for e in REGISTRY["engines"] if e["id"] == engine), None)
        if entry is None:
            return self._send(400, {"error": f"unknown engine {engine}"})
        if engine == "ace-step":
            # Wired to Aria's engine; availability is runtime, not registry state.
            try:
                wav, exact, info = generate_ace_step(req)
            except EngineUnavailable as exc:
                return self._send(503, {"error": str(exc), "engine": entry,
                                        "hint": "licence and size above; the Aria engine serves this slot"})
            except Exception as exc:
                return self._send(502, {"error": f"ACE-Step engine failed: {exc}",
                                        "engine": entry})
            return self._send(200, {"wav_base64": base64.b64encode(wav).decode(),
                                    "bpm": int(req.get("bpm", 82)), "bars": int(req.get("bars", 4)),
                                    "seconds": round(exact, 3), "engine": engine,
                                    "grid_fit": info})
        if entry["status"] != "ready":
            return self._send(501, {"error": "engine slot not wired yet",
                                    "engine": entry,
                                    "hint": "licence and size above; model runner lands next"})
        wav, dur = render_procedural(
            vibe=req.get("vibe", "reggae"), bpm=int(req.get("bpm", 82)),
            key=int(req.get("key", 9)), bars=int(req.get("bars", 4)),
            seed=int(req.get("seed", 1523)), swing=int(req.get("swing", 12)),
            energy=int(req.get("energy", 60)))
        self._send(200, {"wav_base64": base64.b64encode(wav).decode(),
                         "bpm": req.get("bpm", 82), "bars": req.get("bars", 4),
                         "seconds": round(dur, 3), "engine": engine})


def main():
    port = int(os.environ.get("LOOPFORGE_PORT", "0"))
    token_file = HERE / ".token"
    Handler.token = secrets.token_hex(16)
    token_file.write_text(Handler.token)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"LoopForge runner {VERSION} on http://127.0.0.1:{srv.server_address[1]}")
    print(f"token file: {token_file}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
