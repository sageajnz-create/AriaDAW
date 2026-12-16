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

VERSION = "0.6.0"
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
            self._send(200, REGISTRY)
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
        if entry["status"] != "ready" or engine == "magenta":
            if engine == "magenta" and not req.get("dry_run"):
                import magenta_adapter as mag
                miss = mag.missing_piece()
                if miss:
                    return self._send(501, {
                        "error": miss, "engine": entry,
                        "licence_gate": mag.LICENCE_GATE})
                try:
                    raw, ginfo = mag.generate(
                        prompt=req.get("prompt", ""),
                        vibe=req.get("vibe", "dub"),
                        bpm=int(req.get("bpm", 90)),
                        key=int(req.get("key", 9)),
                        bars=int(req.get("bars", 4)),
                        seed=int(req.get("seed", 1523)),
                        temperature=float(req.get("temperature", 1.3)),
                        top_k=int(req.get("top_k", 40)),
                        guidance_scale=float(req.get("guidance_scale", 3.0)))
                except NotImplementedError as e:
                    return self._send(501, {
                        "error": str(e), "engine": entry,
                        "licence_gate": mag.LICENCE_GATE})
                except Exception as e:
                    return self._send(500, {
                        "error": f"magenta generation failed: {e}",
                        "engine": entry})
                from gridfit import grid_fit
                wav, gf = grid_fit(raw, bpm=int(req.get("bpm", 90)),
                                   bars=int(req.get("bars", 4)))
                return self._send(200, {
                    "wav_base64": base64.b64encode(wav).decode(),
                    "bpm": ginfo["plan"]["bpm"],
                    "bars": ginfo["plan"]["bars"],
                    "seconds": gf["seconds"], "engine": engine,
                    "dry_run": False, "plan": ginfo["plan"],
                    "grid_fit": gf, "generation": ginfo})
            if engine == "magenta" and req.get("dry_run"):
                import magenta_adapter as mag
                plan = mag.plan_loop(
                    prompt=req.get("prompt", ""), vibe=req.get("vibe", "dub"),
                    bpm=int(req.get("bpm", 90)), key=int(req.get("key", 9)),
                    bars=int(req.get("bars", 4)), seed=int(req.get("seed", 1523)))
                wav = mag.silent_wav(plan["seconds"])
                return self._send(200, {
                    "wav_base64": base64.b64encode(wav).decode(),
                    "bpm": plan["bpm"], "bars": plan["bars"],
                    "seconds": plan["seconds"], "engine": engine,
                    "dry_run": True, "plan": plan})
            if engine == "ace-step" and req.get("dry_run"):
                import ace_step_adapter as ace
                plan = ace.plan_loop(
                    prompt=req.get("prompt", ""), vibe=req.get("vibe", "dub"),
                    bpm=int(req.get("bpm", 90)), key=int(req.get("key", 9)),
                    bars=int(req.get("bars", 4)), seed=int(req.get("seed", 1523)))
                wav = ace.silent_wav(plan["seconds"])
                return self._send(200, {
                    "wav_base64": base64.b64encode(wav).decode(),
                    "bpm": plan["bpm"], "bars": plan["bars"],
                    "seconds": plan["seconds"], "engine": engine,
                    "dry_run": True, "plan": plan})
            return self._send(501, {"error": "engine slot not wired yet",
                                    "engine": entry,
                                    "hint": "licence and size above; model runner lands next"})
        wav, dur = render_procedural(
            vibe=req.get("vibe", "reggae"), bpm=int(req.get("bpm", 82)),
            key=int(req.get("key", 9)), bars=int(req.get("bars", 4)),
            seed=int(req.get("seed", 1523)), swing=int(req.get("swing", 12)),
            energy=int(req.get("energy", 60)))
        from gridfit import grid_fit
        wav, gf = grid_fit(wav, bpm=int(req.get("bpm", 82)),
                           bars=int(req.get("bars", 4)))
        self._send(200, {"wav_base64": base64.b64encode(wav).decode(),
                         "bpm": req.get("bpm", 82), "bars": req.get("bars", 4),
                         "seconds": round(dur, 3), "engine": engine,
                         "grid_fit": gf})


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
