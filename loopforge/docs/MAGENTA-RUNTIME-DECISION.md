# Magenta RealTime 2 Small — runtime decision (2026-12-17)

Researched from primary sources before any download, per Sage's
licence-first rule. **No weights were downloaded in this pass** —
see the size finding below.

## Licence: verified ✅

- Weights: **CC-BY-4.0** (Creative Commons Attribution 4.0
  International). Code: Apache-2.0.
- GitHub README (github.com/magenta/magenta-realtime): "The code is
  licensed under Apache 2.0 and the model weights under Creative
  Commons Attribution 4.0 International."
- HF model card (huggingface.co/google/magenta-realtime-2) states
  the same split, and that Google claims no rights in generated
  outputs. LoopForge's attribution string satisfies the requirement.

## Size: registry figure corrected ❌ → decision needed

The registry's "1.3 GB" does **not** match the official download:

| Route | What you actually download | Size |
|---|---|---|
| Official JAX (google/magenta-realtime-2) | `checkpoints/mrt2_small.safetensors` 1.05 GB + MusicCoCa resources ~0.91 GB + SpectroStream resources ~0.30 GB | **~2.26 GB total** |
| Official MLX export | `mrt2_small.mlxfn` 433.9 MB + state 8.3 MB (+ shared resources) | smaller, but **Apple Silicon only — unusable here** |
| audio.cpp GGUF (third-party conversion, HF `audio-cpp/Magenta-RealTime-2-GGUF`) | single file `magenta-rt2-small-q8_0.gguf` (F16 is 1.42 GiB) | **1.24 GiB** |

Sage's go-ahead covered a 1.3 GB CC-BY-4.0 download. The licence
matches; the official-route size does not (materially larger), so
per his standing rule the download was **stopped, not made**, and
the registry now shows the corrected official figure. The only
artefact that honestly matches ~1.3 GB is the third-party audio.cpp
GGUF conversion — a different trust/support proposition.

## Architecture facts that shape the wiring

- Magenta RT2 is a **stateful streaming model** (SpectroStream codec
  + MusicCoCa style embedder + decoder-only Transformer), built for
  low-latency live generation, not a prompt→clip batch generator.
- Output is **48 kHz stereo** (LoopForge's contract is 44.1 kHz;
  grid-fit handles exact length at the file's own rate, resampling
  is a separate explicit step when wiring lands).
- Conditioning is a MusicCoCa style embedding (text or audio) +
  MIDI multihot. **There is no BPM/key conditioning** in the model:
  tempo lock comes from LoopForge's grid-fit, as the spec intends.
- Official package: `magenta-rt` on PyPI (Python 3.12, via `uv`),
  backends **JAX and MLX only**. No official ONNX/PyTorch/GGUF.

## Runtime decision

1. **Real-time streaming: Apple Silicon / MLX only** (official
   docs). Not available on Sage's Windows/ROCm PC or this VM.
2. **Offline generation on Linux: JAX on CPU is officially
   supported** (`mrt jax generate ...`), slow — the one third-party
   CPU benchmark found online ran ~10x slower than real time on a
   Ryzen 5 PRO 7540U with ~4.2 GB peak RSS. Fine for short offline
   loop renders; not benchmarked on Sage's 5600X yet.
3. **AMD GPU: no ROCm route exists in any primary source.** Linux
   JAX acceleration is CUDA/TPU only. The plausible AMD path is
   **audio.cpp GGUF with its Vulkan backend** (the spec's first
   choice route, Apache-2.0 code) — unverified on an RX 6650 XT.
4. **Chosen path, pending Sage's size decision:** audio.cpp GGUF
   Q8_0 (1.24 GiB, single file, no Python runtime, CPU + Vulkan
   backends) as the primary wiring target, with official JAX-CPU
   as the reference/correctness fallback. This also matches the
   spec's inference-route order (audio.cpp first, ONNX second,
   PyTorch ROCm last) and LoopForge's other GGUF engine (ACE-Step).

## What Sage needs to decide

- **A.** Approve the audio.cpp GGUF Q8_0 download (1.24 GiB,
  third-party conversion of CC-BY-4.0 weights, Apache-2.0 runtime)
  → wiring proceeds on the spec's preferred route.
- **B.** Approve the official JAX set (~2.26 GB) instead →
  wiring proceeds via `magenta-rt`, CPU-offline only.
- **C.** Defer Magenta; ACE-Step (already GO via Aria's
  acestep.cpp/Vulkan path) goes first.

Until then the adapter stays honest: dry-run plans work, real
`/generate` returns 501 with the corrected licence/size gate.

## Addendum — Route A executed (2026-12-17)

Sage chose **Route A** on 2026-12-17 and explicitly approved
running the official prebuilt audio.cpp binary in the VM
(prebuilt route only; no source build). Magenta is now LIVE.

- **Artefact:** `magenta-rt2-small-q8_0.gguf`, 1,326,277,984 bytes
  (1.235 GiB), SHA256
  `0b09d7a32bbb0e389fc204dd7be996a5c908699db34fbf0b3eb42f27ae2d3d99`
  (matches the HF LFS oid), from
  https://huggingface.co/audio-cpp/Magenta-RealTime-2-GGUF
  (rev 16ebc99233e394fdb673ca1de94f1c81b560b5a0), a conversion of
  google/magenta-realtime-2. Licence CC-BY-4.0, Google attribution
  retained. Stored at `loopforge/runner/models/` (git-ignored,
  never committed). Self-contained: no companion files.
- **Runtime:** audio.cpp **v0.9.8-mr3-acemusic** (Apache-2.0),
  official prebuilt asset
  `audio-v0.9.8-mr3-acemusic-bin-ubuntu-x64-cpu-portable.tar.gz`,
  79,780,055 bytes, SHA256 (published in the GitHub release asset
  digest, verified on download)
  `297a5177a19edf9345af5409877c0c91f0b239650959b23fb4ca5ffb6be33b9e`.
  Extracted to `loopforge/runner/bin/audiocpp/` (git-ignored).
- **How to run:** the Magenta adapter shells
  `audiocpp_cli --model models/magenta-rt2-small-q8_0.gguf
  --family magenta_realtime_2 --task gen --backend cpu
  --text "<style prompt>" --request-option duration_sec=<plan
  seconds> --request-option seed=<seed> --request-option
  temperature=1.3 --request-option top_k=40 --request-option
  guidance_scale=3 --out out.wav --metrics`
  and the runner grid-fits the 48 kHz stereo output to exact bars
  at the requested BPM. Overrides: `LOOPFORGE_MAGENTA_MODEL`,
  `LOOPFORGE_AUDIOCPP_CLI`. Missing weights or binary produce a
  precise 501 naming the missing piece.
- **Proof (VM, CPU only — no GPU claims):** smoke test 4 s dub
  prompt: 48 kHz stereo WAV, RMS 0.0716, peak 0.6340, 45.5 s wall
  (RTF ~11.2, model load included). End-to-end via the runner:
  2 bars @ 120 BPM, key B minor, seed 1523, dub prompt → measured
  **4.0000 s exactly** (192,000 frames @ 48 kHz), RMS 0.0614,
  peak 0.8910 (grid-fit −1 dBTP), generation 45.3 s wall.
- **Follow-up:** Vulkan benchmark on Sage's RX 6650 XT (Windows
  or Ubuntu Vulkan-portable build) — not yet run; no GPU figures
  are claimed anywhere in this doc.

## Sources

- https://github.com/magenta/magenta-realtime
- https://huggingface.co/google/magenta-realtime-2 (+ /tree/main)
- https://magenta.github.io/magenta-realtime/installation.html
- https://magenta.github.io/magenta-realtime/models.html
- https://magenta.github.io/magenta-realtime/inference.html
- https://huggingface.co/audio-cpp/Magenta-RealTime-2-GGUF
  (third-party conversion, cited for the GGUF figures only)
