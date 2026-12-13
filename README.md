# Aria

**Your music. Your machine. No limits.**

Aria makes complete songs — with real sung vocals — entirely on your own computer.

No account. No credits. No daily cap. No subscription. No queue.
Everything you make is yours, including for commercial use.

> Aria exists because music creation shouldn't be rationed. If you can't play an
> instrument, can't afford a studio, or can't afford a subscription, you should still
> be able to make the song in your head.

## How it's free

Aria isn't a service with a free tier — there's no server to meter. It runs an
MIT-licensed music model ([ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5))
locally through [acestep.cpp](https://github.com/ServeurpersoCom/acestep.cpp).
Your computer does the work, so nobody can put a price on it later.

After the one-time model download, Aria works completely offline.

## What it does

- **Describe a song, get a song** — full track with sung lyrics, 50+ languages
- **Write your own lyrics** with structure tags (`[verse]`, `[chorus]`, `[bridge]`)
- **Control the music** — style, BPM, key, duration, seed
- **Rework what you made** — regenerate a section, extend a track, make a cover
- **Add an instrument** — a new part played over the song as it is
- **Split into stems** — vocals, drums, bass, other
- **Follow the words** — lyrics scroll with the song while it plays
- **Make exact-grid loops** — the Loops tab fits a generation onto an exact
  tempo and bar count (LoopForge), or renders one procedurally, instantly
- **Keep everything** — plain audio files in a folder you control

## Lyrics need a small language model

Aria writes lyrics with a local instruct model through
[Ollama](https://ollama.com) — separate from the music model, and worth the
five minutes it takes to set up:

```bash
ollama pull qwen3:4b-instruct-2507-q4_K_M     # about 2.5 GB, never leaves your computer
```

(Any small local instruct model works — Aria prefers that one, then
`llama3.2:3b`.)

Without it Aria still makes songs, but the music model writes the words from
its own description of the sound, so they usually aren't about what you asked
for. Measured on one prompt — *"an uplifting indie electronic song about Sage
and his computer, and how he loves making music with AI"*:

| | With a writer | Without |
|---|---|---|
| Lyrics about the subject | yes — named it four times | no, an unrelated subject |
| Distinct lines | 12 of 16 | 24 of 36, then drifted into another language |

It costs about three seconds per song and runs on the CPU, so it never competes
with the music model for graphics memory. Cloud-hosted models are deliberately
ignored: your words never leave your machine.

Aria tells you in the app when it can't find one, rather than letting a finished
song be the first hint.

## Requirements

Any reasonably modern GPU works — AMD, Intel, or NVIDIA — via **Vulkan**, so there's
no vendor runtime (ROCm/CUDA) to install. CPU-only also works, just slower.

| | Minimum | Recommended |
|---|---|---|
| GPU VRAM | 4 GB (or CPU-only) | 8 GB+ |
| RAM | 8 GB | 16 GB |
| Disk | ~5 GB for models | ~10 GB |

Model tiers are downloaded once, pinned to an exact upstream revision and
SHA256-verified, with licence and size shown before anything downloads:

| Tier | Songwriter LM | Sound model | Disk | Needs |
|---|---|---|---|---|
| Light | 0.6B Q8 | Turbo Q6_K | ~3.9 GB | any GPU / CPU |
| Standard | 1.7B Q8 | Turbo Q8 + SFT Q8 | ~8.2 GB | ~6 GB VRAM |
| Best | 4B Q8 | Turbo Q8 + SFT Q8 | ~10.7 GB | ~8 GB VRAM |
| XL | 4B Q6_K | XL Turbo Q4_K_M + XL SFT Q4_K_M | ~10.5 GB | ~8 GB VRAM |
| Quality | 4B Q8 | XL Turbo Q8 + XL SFT Q8 | ~16.2 GB | ~12 GB VRAM |

The XL tier puts the larger 4B-parameter sound model on an 8 GB card:
acestep.cpp keeps one module resident at a time, so the Q4_K_M XL
weights (~3 GB) fit where ACE-Step's PyTorch guidance would say no.
See [docs/HARDWARE-OPTIMIZATION.md](docs/HARDWARE-OPTIMIZATION.md).

All weights are MIT-licensed (ACE-Step 1.5). Timings measured on an RX
6650 XT (PLAN.md phase 0): a 60-second song takes ~17 s on the fast path
and ~55 s at best quality. Quality-tier (XL) timings are not published
yet — they need a run on a 12 GB+ card.

**Linux audio note:** playback inside the app goes through WebKitGTK, which needs
GStreamer's `autodetect` plugin to find your speakers. Without it songs still
generate correctly and the files are fine — they just play silently in the window.
Aria detects this and tells you, but you can install it up front:

```bash
sudo pacman -S gst-plugins-good      # Arch / CachyOS
sudo apt install gstreamer1.0-plugins-good   # Debian / Ubuntu
```

## Status

In active development. See [PLAN.md](PLAN.md) for the architecture and roadmap.

## Linux packages

Aria on Linux is an **AppImage**, a **.deb**, and (if you have the tools) a **Flatpak**. The music model is not inside any of them — several gigabytes, downloaded the first time you open the app.

One command, from a Linux checkout:

```bash
./scripts/package.sh
```

That builds the real engine (not the placeholder `scripts/setup.sh` writes for development), then the packages. They land in:

- `src-tauri/target/release/bundle/deb/*.deb`
- `src-tauri/target/release/bundle/appimage/*.AppImage`
- `packaging/aria-0.1.0.flatpak`  — only if `flatpak-builder` and GNOME Platform 48 are installed

Install / run:

```bash
# Debian / Ubuntu
sudo apt install ./src-tauri/target/release/bundle/deb/*.deb

# AppImage (any distro)
chmod +x src-tauri/target/release/bundle/appimage/*.AppImage
./src-tauri/target/release/bundle/appimage/*.AppImage

# Flatpak (after package.sh built one)
flatpak install --user packaging/aria-0.1.0.flatpak
flatpak run org.aria.music
```

If Flatpak was skipped, the script prints the exact packages to install and you can wrap an existing .deb with `./scripts/package.sh --flatpak-only`. Tauri cannot produce a Flatpak itself; the Flatpak is that .deb, unpacked into the sandbox.

Debian/Ubuntu build dependencies are listed at the top of `scripts/package.sh`. CI on GitHub runs `./scripts/package.sh --layout-check`, which uses a dummy engine to prove the .deb *layout* is right without compiling acestep.cpp.

## License

Aria is MIT licensed. It builds on ACE-Step 1.5 (MIT) and acestep.cpp (MIT).

Music you generate is yours. Aria claims no rights to your output.
