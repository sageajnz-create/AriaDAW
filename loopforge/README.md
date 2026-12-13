# LoopForge (working title)

Sage's own local, tempo-locked loop generator. Prompt in, bar-locked loop out,
drag/export WAV into your DAW. No cloud, no account, no subscription.

Inspired by the idea behind Music by DSK, built clean-room: no DSK code,
no DSK assets. This is Sage's project to steer.

## What works today (v0.2)

Open `index.html` in any browser:

- Pick a vibe: **Reggae / Dub / Metalcore / Ambient**
- Set BPM, key, bars (1/2/4/8), seed
- Generate: drums, bass, chords/skank, lead texture, all locked to the grid
- Play looped, then **Export WAV** (16-bit, exact bar length) for your DAW

The prototype engine is procedural Web Audio, so it runs anywhere with zero
install and zero model download. It proves the workflow end to end.

## Roadmap

1. **v0.2 — AI engine slot**: plug in a local model (ACE-Step / Stable Audio
   via audio.cpp or ONNX) behind the same prompt UI. Model choice, download
   folder and licence shown before any download.
2. **v0.3 — VST3 plugin**: JUCE wrapper so BPM/time signature come from the
   DAW host and loops drag straight onto a track.
3. **v0.4 — AriaDAW tie-in**: native panel inside AriaDAW, shared prompt
   library and stem export.
4. **Later**: SFX mode, stem split, MIDI export of bass/chords/drums.

## Design rules

- Local-first. Anything that phones home is opt-in and labelled.
- Smallest complete thing: one screen, prompt to loop in under a minute.
- Cassette Futurism / Cyber-Noir look: dark, neon, chunky type. No generic
  brush fonts, no yellow-tinted layouts.
- Every export is exact bars at exact BPM. If it drifts, it's a bug.

## Layout

- `index.html` — the whole v0.2 (UI + engine)
- `docs/ARCHITECTURE.md` — engine/plugin plan
- `docs/PROMPTS.md` — starter prompt pack in Sage's styles

## v0.2 additions
- Prompt box steers vibe/BPM/key ("deep dub 74 bpm in G")
- Engine selector with licence/size shown first: procedural built in,
  ACE-Step / Stable Audio / Magenta slots ready for the model runner
- Waveform view, layer mutes (drums/bass/chords/lead), Variation button

## v0.3 additions
- Polish: swing, humanise and energy controls; master compressor and
  generated-impulse reverb (wetter for dub/ambient); energy adds ghost hats
- `docs/MODEL-RUNNER-SPEC.md`: the AI engine build spec (runner contract,
  licence-first registry, inference routes, grid-fit post-processing)

## Runner (v0.4)
`python3 runner/runner.py` — localhost-only, stdlib-only, token in
`runner/.token`. Endpoints: `/health`, `/engines` (licence-first registry),
`/generate`. Procedural engine is live behind the contract. The `ace-step`
slot is wired to Aria's own ACE-Step engine (`ARIA_ENGINE_URL`, default
`http://127.0.0.1:8422` — no second model stack; models come from Aria's
downloaded set), with grid-fit post-processing: exact BPM, exact bars,
loop crossfade, −1 dBTP. With no Aria engine answering it returns 503 with
the licence entry. Magenta / Stable Audio slots still return 501.
Tests: `python3 tests/test_runner.py` (includes a mock Aria engine
end-to-end run of the ace-step slot)

## Inside Aria (v0.4)
The **Loops** tab in AriaDAW is LoopForge's panel: ACE-Step loops through
Aria's engine (+ the same grid-fit, in Rust), or the procedural renderer
with layer mutes — instant, no download. Loops land in the library as
ordinary tracks.
