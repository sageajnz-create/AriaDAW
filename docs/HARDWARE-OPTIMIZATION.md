# Running Aria well on Sage's machine (RX 6650 XT, 8 GB, RADV/Vulkan)

Researched 2026-12-13 against ACE-Step's own model cards/GPU guide and
acestep.cpp's architecture doc. Target hardware: Radeon RX 6650 XT
(8176 MB, ~6.9 GB usable), 12 cores, 15 GB RAM, Vulkan/RADV.

## The short version

Your card is an **8–12 GB tier** in ACE-Step's official table: 2B
turbo/sft territory, XL "not supported". But that table describes the
PyTorch stack, where LM + DiT + VAE stay resident together. acestep.cpp
evicts between modules (one resident at a time), so **peak VRAM ≈ the
largest single module + its activations**. That changes the maths:

- XL DiT at Q4_K_M is 3.0 GB of weights — barely more than the 2B Q8
  (2.55 GB) you already run. The XL architecture (32 layers, hidden
  2560 vs 24/2048) costs ~1.7× the compute per step, not 2× the memory.
- So an **XL tier tuned for 8 GB cards** is now offered: 5Hz-LM 4B at
  Q6_K (3.44 GB, ~1 GB lighter than Q8 — peak headroom where the old
  Best tier measured 7048 MB) + XL turbo Q4_K_M + XL sft Q4_K_M.
  Disk ~10.5 GB. It is auto-suggested at ≥7.8 GB VRAM.
- Caveat, honestly: activation memory grows with song duration, and
  nobody has benchmarked XL-Q4 on a 6650 XT yet. Short songs first; if a
  long one ever fails, Best is the safer set. The Quality (XL Q8) tier
  still wants a 12 GB+ card.

## What changed in code

- **Per-model presets** (`engine.rs::dit_preset`): steps/shift now follow
  the chosen model's family instead of the UI's fast/best toggle —
  turbo family 8 steps @ shift 3.0 (shift1/shift3 filenames override),
  base/SFT 50 @ 1.0. This matters most for `sftturbo50`: despite the
  name it is a turbo-paced merge (8 steps), and Aria previously would
  have run it at 50 steps as if it were plain SFT.
- **Classification fixes**: `sftturbo50` (2B and XL) gets its own bucket;
  `xl-base` is tracked separately because ACE-Step's cards list only
  base variants for extract/lego/complete at XL size. Stem work now
  prefers xl-base → standard sft/base → xl-sft (acestep.cpp's own
  compatibility table accepts Base/SFT for those tasks, and Aria has
  separated stems with the 2B sft in practice) and never uses a
  turbo-paced merge for stems.
- **LM ranking** tie-breaks by quantisation, so a manually installed
  Q6_K 4B is usable headroom without displacing a Q8_0.

## Engine/backend: stay Vulkan on this card

- `gfx1032` (Navi 23) is outside ROCm's supported list; HIP builds need
  `HSA_OVERRIDE_GFX_VERSION` fights. Newer ROCm-via-TheRock builds do
  list gfx103x for acestep.cpp (via Lemonade), so HIP is worth an
  *experiment* someday — but Vulkan/RADV is proven here, the VAE-chunk
  ladder already handles its watchdog, and it works on any vendor's GPU
  with no runtime install. Don't switch the default.
- `--keep-loaded` stays off: measured phase-0 behaviour says resident
  LM+DiT+VAE is what actually wedges RADV, not the chunk size.
- VAE chunk default 128 with auto-step-down is already the right
  trade (decode time was flat 64–256 in `engine/bench-vae-chunk.sh`).

## Worth testing on the real card (not enabled blindly)

1. **XL tier smoke test**: 30 s and 60 s songs, fast + best, watch peak
   VRAM (engine logs / `radeontop`). This is the benchmark the README
   is missing for XL.
2. **Higher-order solvers**: acestep.cpp accepts `solver: dpm3m|stork4|sde`
   in the synth request (default euler). DPM++ 3M at 8 steps often beats
   Euler at 8 steps noticeably in diffusion audio/image work — a
   same-seed A/B on turbo is the cheapest possible quality experiment.
   Not enabled by default until listened to.
3. **`cover-nofsq`**: upstream added a cover mode that skips the lossy
   FSQ roundtrip (clean 25 Hz latents, remixes stay closer to the
   source; strength 0.2–0.5 works better than cover's range). Candidate
   Derive upgrade, needs an ear test against current `cover`.
4. **LM Q6_K everywhere**: if the XL smoke test is memory-tight, Best
   tier's 4B Q8_0 → Q6_K buys ~1 GB of peak for effectively no planning
   quality loss. Left as a manual install option for now.

## Not recommended

- XL Q8_0 on 8 GB: 5.3 GB weights + activations on top of a 6.9 GB
  usable budget is asking for a device-lost crash on long songs.
- `--keep-loaded`, bigger VAE chunks, or ROCm-default: all measured or
  documented to make this exact card less reliable.
- BF16 anything except the VAE: 2–4× the disk/VRAM for quality the
  DiT can't use at these step counts.
