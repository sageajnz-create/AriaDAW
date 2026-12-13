# Agent brief: wire LoopForge into Aria

For Sage's local agent (OpenCode / Claude Code / Hermes / whoever pulls this).

## What LoopForge is
Sage's clean-room, local, tempo-locked loop generator. Prompt in, exact-bar
loop out, export WAV. No cloud, no account, no subscription. Started
2026-12-13, inspired by Music by DSK's idea, no DSK code.

## What's already here (in this folder)
- `index.html` — working prototype: Reggae/Dub/Metalcore/Ambient, prompt
  steering (vibe/BPM/key), swing/humanise/energy, waveform, layer mutes,
  exact-bar WAV export
- `runner/runner.py` — localhost-only engine server, stdlib Python.
  `/health`, `/engines` (licence-first registry), `/generate`.
  Procedural engine live; AI engines return 501 with licence/size.
- `runner/registry.json` — engines: procedural (ready), magenta,
  stable-audio, ace-step (slots)
- `docs/MODEL-RUNNER-SPEC.md` — the build spec. Read this first.
- `tests/test_runner.py` — passing; keep it passing.

## The key insight for Aria
Aria already runs ACE-Step 1.5 locally via acestep.cpp (CPU/CUDA/ROCm/
Metal/Vulkan, GGUF weights). LoopForge's `ace-step` slot should reuse
Aria's existing engine path and model download — do NOT build a second
ACE-Step stack. Same model, loop-shaped output.

## Your job, in order
1. Read `docs/MODEL-RUNNER-SPEC.md` and Aria's `PLAN.md` / engine code.
2. Wire the runner's `ace-step` engine to Aria's acestep.cpp path:
   prompt + BPM + key + bars in, WAV out, behind the existing
   `/generate` contract. Licence (MIT) and size shown before any download.
3. Grid-fit post-processing: analyse tempo, stretch to exact BPM,
   trim to whole bars, crossfade loop point, -1 dBTP normalise.
   Models drift; LoopForge loops must not.
4. Add a LoopForge panel in Aria's UI reusing the prototype's controls
   (vibe, prompt, BPM, key, bars, seed, swing, energy, layer mutes).
   Match Aria's look; Cassette Futurism/Cyber-Noir, no yellow layouts,
   no generic brush fonts.
5. Then Magenta Small (CC-BY-4.0, 1.3 GB) and Stable Audio 3 Small
   (Stability Community licence, 1.6 GB) as extra engines, licence-first.
6. CUDA-only code paths on Sage's AMD desktop: port with the
   moat-cuda-to-rocm skill (AMD's, in amd/skills) rather than hacking.

## Rules
- Local-first. Anything that phones home is opt-in and labelled.
- Licence and download size shown BEFORE any model download, always.
- Procedural engine stays as the instant no-download fallback.
- Exact bars at exact BPM on every export. Drift is a bug.
- Sage steers, agent is the engine. Small commits, tests green.
