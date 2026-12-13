# Aria update plan (Dec 2026 audit)

Audited 2026-12-13. Last commit before this branch: 2026-09-01.
Verdict: the bones are good. Tauri 2 + React + Rust + acestep.cpp is still
the right stack. What's stale is versions, model choices, and polish.

## Current state
- Tauri 2 shell, React 18.3, Vite 6, TypeScript 5.6, Rust edition 2021
- ACE-Step 1.5 via acestep.cpp, Standard tier GGUF set (~5.6 GB):
  vae-BF16, Qwen3-Embedding-0.6B-Q8, 5Hz-lm-1.7B-Q8, v15-turbo-Q8
- Lyrics via Ollama llama3.2:3b
- ~12k lines across frontend and Rust backend; setup/package scripts exist

## 1. Dependencies (do first, low risk)
- React 18.3 -> 19.x, Vite 6 -> current, TypeScript 5.6 -> current
- Tauri 2.x -> latest 2.x (pin exact versions; api/cli/build drift apart)
- Rust edition 2021 -> 2024, refresh Cargo.lock, reqwest current
- Add tauri-plugin-updater with signed releases + static latest.json
- CI: build + test on Windows and Linux on every push (none visible now)

## 2. Models (the big win)
Current Standard tier is fine but no longer the best menu:
- **XL DiT variants** now exist (xl-turbo/sft/base, 4B): Q4_K_M ~3.0 GB,
  Q8_0 ~5.3 GB. Offer as "Quality" tier for bigger GPUs.
- **SFT / sftturbo50 DiT** variants: higher quality than turbo at more steps.
- **5Hz LM 4B** (Q5/Q6/Q8) for best planning/lyrics; 0.6B for light tier.
- **Lyrics writer**: llama3.2:3b -> Qwen3-4B-Instruct-2507 (GGUF available,
  pairs with the ACE-Step stack) or current small instruct via Ollama.
- Model manager UI: tiers (Light/Standard/Quality), licence and size shown
  before download, resumable, SHA256 verified, pinned revisions so a
  re-upload upstream never silently changes weights.
- Keep vae-BF16 always; it's quality-critical and small.

## 3. Engine
- Rebuild acestep.cpp at current upstream; check ROCm/Vulkan path on
  Sage's AMD desktop, CUDA path for NVIDIA users, CPU fallback intact.
- Pin the engine commit in-repo; record it in release notes.
- Benchmark: time-to-first-audio and full-track time per tier, publish in README.

## 4. LoopForge integration (this branch)
- `loopforge/` folder + `loopforge/AGENT-BRIEF.md` is the brief.
- Reuse Aria's acestep.cpp path for LoopForge's ace-step slot.
- Grid-fit post-processing is the differentiator: exact BPM, exact bars.

## 5. Polish / clunk
- First-run experience: one screen, hardware check, tier recommendation,
  download with progress, first song in under 5 minutes.
- Error states: engine missing, model missing, Ollama missing — each with
  a fix button, not a dead end.
- Accessibility pass already started (phase 4 PR); finish it.
- README refresh: current screenshots, tier table, benchmark numbers.

## Order of work
1. Dependency bump + CI (half a day, unblocks everything)
2. Model tiers + manager (the user-visible win)
3. Engine rebuild + benchmarks
4. LoopForge panel
5. First-run polish + README

Rules stay: local-first, no account, no subscription, licence-first
downloads, Sage steers.
