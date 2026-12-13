# Model runner spec (v0.3 build target)

Goal: an AI engine actually generates the loop, behind the same prompt UI
that v0.2 ships. Procedural stays as the zero-download fallback, always.

## Shape

- **UI** stays `index.html` (later the JUCE panel). It never loads a model.
- **Runner** is a separate local process the UI talks to over
  `localhost` HTTP/JSON. Crash isolation: if the runner dies, the UI
  falls back to procedural and says so plainly.
- **No cloud, no account, no telemetry.** The only network moment is an
  explicit, user-approved model download, with licence + size shown first
  (the v0.2 engine selector already does this part).

## Request / response contract

Request:

```json
{
  "prompt": "deep dub, heavy sub bass, echoing rimshots, 74 BPM",
  "vibe": "dub",
  "bpm": 74,
  "key": "G minor",
  "bars": 4,
  "seed": 12345,
  "engine": "ace-step | stable-audio | magenta"
}
```

Response: a WAV file (or path) plus metadata — engine, model version,
seed, generation seconds, device used (ROCm GPU / CPU). Same seed +
same settings should reproduce the same take wherever the model allows.

## Tempo-lock post-process (the non-negotiable bit)

Models don't naturally land on exact bars, so the runner owns the grid:

1. Generate slightly longer than needed (target bars + 1 bar of tail).
2. Analyse: onset/beat detection to find the first strong downbeat.
3. Trim to whole bars at the requested BPM:
   `samples = bars * 4 beats * 60 / bpm * sampleRate` — exact, no drift.
4. If the model's implied tempo is off-grid, time-stretch to the grid
   rather than pitch-shifting; if it's way off (>6%), regenerate with a
   new seed instead of mangling it.
5. Short crossfade at the loop seam (5–10 ms) so it loops click-free.
6. Export 16-bit WAV at exact bar length, same as procedural export.

If any step fails, return the raw generation labelled "not grid-locked"
rather than silently shipping a drifting loop.

## Engine order

1. **Magenta RealTime 2 Small (CC-BY-4.0, ~1.3 GB)** — lightest,
   CPU-friendly; proves the runner end-to-end before GPU faff.
2. **Stable Audio 3 Small (Stability Community, ~1.6 GB)** — loops/SFX.
3. **ACE-Step 1.5 Turbo (MIT, ~6.2 GB)** — fullest quality, heaviest;
   this is the one that wants the AMD desktop + ROCm. If a CUDA-only
   path shows up, the moat-cuda-to-rocm skill is the porting route.

Each engine is a slot behind the same contract; adding one must not
change the UI.

## Testing on Sage's AMD desktop

- [ ] Runner starts, `/health` answers, UI shows engine ready
- [ ] Magenta generates a 4-bar dub loop on CPU in reasonable time
- [ ] Exported WAV is sample-exact: `4 * 4 * 60 / bpm * 44100` frames
- [ ] Loop plays 8 repeats in a DAW with no drift against a click
- [ ] Kill the runner mid-generation: UI falls back to procedural
- [ ] ROCm path timed vs CPU for Stable Audio / ACE-Step

## Open choices for Sage

- First engine to wire: Magenta (fast proof) vs ACE-Step (best sound)?
- Runner language: Python (model ecosystem) vs C++/ONNX (VST3 future)?
- Keep generated takes in a local library folder, or export-only?
