# LoopForge model runner spec (v0.3 build target)

Goal: an AI engine actually generates, locally, behind the existing prompt UI.
Procedural stays as the instant/no-download fallback forever.

## Shape

```
UI (index.html / later JUCE) --HTTP localhost--> runner (Python or Rust)
                                                    |-- model registry
                                                    |-- downloader (resumable, SHA256)
                                                    |-- inference (per model)
                                                    `-- post: grid-fit, trim, crossfade
```

- Runner is a separate process: a model crash never kills the DAW/UI.
- Binds localhost only, random port, token in a local file. No telemetry.
- Same JSON contract for every model, so engines are swappable:

```json
POST /generate
{"engine":"ace-step","prompt":"deep dub, heavy sub, 74 bpm","bpm":74,
 "key":"G minor","bars":4,"seed":1523,"negative":"vocals"}
-> {"wav":"<path or base64>","bpm":74,"bars":4,"seconds":12.97,"engine":"ace-step"}
```

## Model registry (licence shown BEFORE download, always)

| Engine | Licence | Size | RAM/VRAM | Best at |
|---|---|---|---|---|
| ACE-Step 1.5 Turbo q8 | MIT | 6.2 GB | 12 GB / 8 GB | full tracks, optional vocals |
| Stable Audio 3 Small | Stability Community | 1.6 GB | 4 GB / any | loops, samples, SFX |
| Magenta RealTime 2 Small | CC-BY-4.0 | 1.3 GB | 4 GB / CPU ok | light, fast drafts |

Registry is a JSON file in-repo; adding a model is data, not code.
Downloads: user picks folder, resumable, SHA256 verified, size shown first.

## Inference routes (pick per model, test on Sage's AMD desktop)

1. **audio.cpp** (Apache-2.0) — already runs these model families, GGUF-style
   quantised weights, CPU fallback. First choice: least new code.
2. **ONNX Runtime** — good ROCm/DirectML story on Windows + Bazzite.
3. **PyTorch ROCm** — heaviest, only if 1/2 can't run a model.
   CUDA-only code paths: use the moat-cuda-to-rocm skill to port to HIP.

## Post-processing (where LoopForge earns its name)

1. Analyse generated audio: onset/tempo estimate.
2. Stretch onto the exact BPM grid (models drift 6–17% if left alone).
3. Trim to whole bars, crossfade loop point, normalise to -1 dBTP.
4. Export 24-bit WAV named `loopforge-<engine>-<bpm>bpm-<bars>bars-seed<n>.wav`.

## Build order

1. Runner skeleton + registry + downloader, procedural engine behind the
   same /generate contract (proves the pipe with zero model risk).
2. Magenta Small first (smallest, CPU-friendly) end to end.
3. Stable Audio Small (loops/SFX), then ACE-Step q8 (full tracks).
4. Grid-fit post-processing + A/B against procedural at same BPM/seed.
5. JUCE VST3 wrapper (v0.4) reusing the runner contract.

## Acceptance tests

- Fresh machine: pick engine, see licence+size, download, generate 4 bars,
  export, drop in DAW, loop is seamless and on-grid.
- Kill the runner mid-generate: UI reports it, procedural still works.
- No network after model download: everything still generates.
