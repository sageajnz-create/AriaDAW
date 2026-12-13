# Architecture

## v0.1 (now): procedural prototype
Single `index.html`. Web Audio oscillators/noise scheduled on a 16th-note
grid. OfflineAudioContext renders the exact same graph for WAV export, so
what you hear is what you export, sample-exact bar length.

## v0.2: local AI engine
- Engine process separate from UI (crash isolation, GPU fallback to CPU)
- Candidate models, licence checked before download:
  - ACE-Step 1.5 Turbo (MIT) — full tracks, optional vocals
  - Stable Audio 3 Small (Stability Community) — loops, samples, SFX
  - Magenta RealTime 2 Small (CC-BY-4.0) — light, CPU-friendly
- Runtime options: audio.cpp, ONNX Runtime, ROCm on Sage's AMD desktop
  (see the moat-cuda-to-rocm skill if a CUDA-only path needs porting)
- Post-process: analyse, stretch to grid, trim to whole bars, crossfade loops

## v0.3: VST3
- JUCE 8, CMake, Windows first (Sage's tested platform), then Bazzite/Linux
- Host BPM/time signature, drag-and-drop WAV to DAW, state saved in project

## Non-goals
- Cloud generation, accounts, subscriptions, telemetry
- Copying any existing plugin's code or UI (clean-room)
