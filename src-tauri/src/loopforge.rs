//! LoopForge: tempo-locked loop generation inside Aria.
//!
//! Two engines, one output contract — a WAV that is exactly `bars` bars long
//! at exactly `bpm`, so it loops seamlessly in any DAW:
//!
//! - **ACE-Step** (the engine Aria already runs): the model is asked for the
//!   loop at its exact duration, then grid-fit.
//! - **Procedural**: rendered sample-by-sample here, instantly, with nothing
//!   to download. The fallback that always works.
//!
//! Grid-fit is the part that earns the name. Models drift — a "74 BPM, 4 bar"
//! request comes back a few percent long or short — so the render is
//! stretched onto the exact target grid, trimmed to whole bars, crossfaded
//! at the loop point and normalised to −1 dBTP. Drift is a bug here.

use anyhow::{anyhow, Result};

/// −1 dBTP as a linear peak ceiling.
const CEILING: f64 = 0.891_250_938;

/// Exact duration of `bars` bars of 4/4 at `bpm`, in seconds.
pub fn loop_seconds(bpm: f64, bars: u32) -> f64 {
    bars as f64 * 4.0 * 60.0 / bpm
}

// --------------------------------------------------------------- WAV plumbing

struct Wav {
    sr: u32,
    channels: u16,
    /// Interleaved samples, −1.0..1.0.
    samples: Vec<f64>,
}

fn parse_wav(bytes: &[u8]) -> Result<Wav> {
    if bytes.len() < 44 || &bytes[0..4] != b"RIFF" || &bytes[8..12] != b"WAVE" {
        return Err(anyhow!("not a WAV file"));
    }
    let mut fmt: Option<(u16, u16, u32, u16)> = None; // tag, channels, sr, bits
    let mut data: Option<&[u8]> = None;
    let mut off = 12usize;
    while off + 8 <= bytes.len() {
        let kind = &bytes[off..off + 4];
        let size = u32::from_le_bytes([
            bytes[off + 4],
            bytes[off + 5],
            bytes[off + 6],
            bytes[off + 7],
        ]) as usize;
        let body_start = off + 8;
        let body_end = (body_start + size).min(bytes.len());
        match kind {
            b"fmt " if body_end - body_start >= 16 => {
                let b = &bytes[body_start..body_end];
                fmt = Some((
                    u16::from_le_bytes([b[0], b[1]]),
                    u16::from_le_bytes([b[2], b[3]]),
                    u32::from_le_bytes([b[4], b[5], b[6], b[7]]),
                    u16::from_le_bytes([b[14], b[15]]),
                ));
            }
            b"data" => data = Some(&bytes[body_start..body_end]),
            _ => {}
        }
        // Chunks are word-aligned.
        off = body_start + size + (size % 2);
    }
    let (tag, channels, sr, bits) = fmt.ok_or_else(|| anyhow!("WAV has no fmt chunk"))?;
    let data = data.ok_or_else(|| anyhow!("WAV has no data chunk"))?;
    if sr == 0 || channels == 0 {
        return Err(anyhow!("WAV declares no sample rate or channels"));
    }
    let mut samples = Vec::with_capacity(data.len() * 8 / bits.max(8) as usize);
    match (tag, bits) {
        (1, 16) => {
            for c in data.chunks_exact(2) {
                let v = i16::from_le_bytes([c[0], c[1]]) as f64 / 32768.0;
                samples.push(v);
            }
        }
        (1, 24) => {
            for c in data.chunks_exact(3) {
                let raw = i32::from_le_bytes([c[0], c[1], c[2], 0]);
                let v = (raw << 8) as i32 as f64 / 2_147_483_648.0;
                samples.push(v);
            }
        }
        (1, 32) => {
            for c in data.chunks_exact(4) {
                let v = i32::from_le_bytes([c[0], c[1], c[2], c[3]]) as f64 / 2_147_483_648.0;
                samples.push(v);
            }
        }
        (3, 32) => {
            for c in data.chunks_exact(4) {
                samples.push(f32::from_le_bytes([c[0], c[1], c[2], c[3]]) as f64);
            }
        }
        _ => {
            return Err(anyhow!(
                "unsupported WAV format (tag {tag}, {bits}-bit); grid-fit needs PCM"
            ))
        }
    }
    Ok(Wav {
        sr,
        channels,
        samples,
    })
}

fn write_wav16(sr: u32, channels: u16, samples: &[f64]) -> Vec<u8> {
    let data_bytes = (samples.len() * 2) as u32;
    let mut out = Vec::with_capacity(44 + data_bytes as usize);
    out.extend_from_slice(b"RIFF");
    out.extend_from_slice(&(36 + data_bytes).to_le_bytes());
    out.extend_from_slice(b"WAVEfmt ");
    out.extend_from_slice(&16u32.to_le_bytes());
    out.extend_from_slice(&1u16.to_le_bytes()); // PCM
    out.extend_from_slice(&channels.to_le_bytes());
    out.extend_from_slice(&sr.to_le_bytes());
    out.extend_from_slice(&(sr * u32::from(channels) * 2).to_le_bytes());
    out.extend_from_slice(&(channels * 2).to_le_bytes());
    out.extend_from_slice(&16u16.to_le_bytes());
    out.extend_from_slice(b"data");
    out.extend_from_slice(&data_bytes.to_le_bytes());
    for s in samples {
        let v = (s.clamp(-1.0, 1.0) * 32767.0).round() as i16;
        out.extend_from_slice(&v.to_le_bytes());
    }
    out
}

// ------------------------------------------------------------------ grid-fit

/// Stretch `wav` onto the exact `bars`-at-`bpm` grid, crossfade the loop
/// point and normalise to −1 dBTP. Returns 16-bit WAV bytes, the exact
/// duration in seconds and the sample rate.
///
/// The stretch is a linear-interpolation resample by the ratio
/// target/actual — a few percent either way on real model output, which is
/// inaudible as a pitch shift and exact as a grid. Output length is
/// guaranteed: `round(seconds * sr)` frames, whatever went in.
pub fn grid_fit(wav: &[u8], bpm: f64, bars: u32) -> Result<(Vec<u8>, f64, u32)> {
    if bpm <= 0.0 || bars == 0 {
        return Err(anyhow!("a loop needs a tempo and at least one bar"));
    }
    let src = parse_wav(wav)?;
    let ch = src.channels as usize;
    let frames_in = src.samples.len() / ch;
    if frames_in == 0 {
        return Err(anyhow!("the model sent back no audio"));
    }
    let seconds = loop_seconds(bpm, bars);
    let target = (seconds * src.sr as f64).round() as usize;

    // Resample each channel onto the target frame count.
    let mut out = vec![0f64; target * ch];
    if target == frames_in {
        out.copy_from_slice(&src.samples[..target * ch]);
    } else {
        let ratio = frames_in as f64 / target as f64;
        for i in 0..target {
            let pos = i as f64 * ratio;
            let lo = pos.floor() as usize;
            let frac = pos - lo as f64;
            let hi = (lo + 1).min(frames_in - 1);
            for c in 0..ch {
                let a = src.samples[lo * ch + c];
                let b = src.samples[hi * ch + c];
                out[i * ch + c] = a + (b - a) * frac;
            }
        }
    }

    // Crossfade the tail into the head so the loop point doesn't click:
    // the first xf frames become a blend of the head and the last xf
    // frames, equal-power. When the loop repeats, the ear hears the tail
    // arriving at a head that already contains it.
    let xf = (src.sr as usize / 20).min(target / 8).max(1);
    for chan in 0..ch {
        for i in 0..xf {
            let phase = i as f64 / xf as f64 * std::f64::consts::FRAC_PI_2;
            let (s, c) = phase.sin_cos();
            let head = out[i * ch + chan];
            let tail = out[(target - xf + i) * ch + chan];
            out[i * ch + chan] = head * c + tail * s;
        }
    }

    // Normalise to a −1 dBTP peak ceiling (only ever turns it down past
    // silence; a quiet render is lifted to the ceiling so loops sit at a
    // consistent level in a DAW).
    let peak = out.iter().fold(0f64, |m, s| m.max(s.abs()));
    if peak > 1e-9 {
        let gain = CEILING / peak;
        for s in &mut out {
            *s *= gain;
        }
    }

    Ok((write_wav16(src.sr, src.channels, &out), seconds, src.sr))
}

// --------------------------------------------------------------- procedural
//
// A small deterministic groove renderer: instant, no download, and — unlike
// the model — sample-exact by construction. Layer mutes are gains applied
// per layer before summing, which is why the panel can mute drums on this
// engine but not on ACE-Step's finished mix.

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Layer {
    Drums,
    Hats,
    Bass,
    Chords,
}

/// Tiny deterministic PRNG (splitmix64) so a seed always renders the same
/// loop on every machine.
struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }
    /// −1.0..1.0
    fn noise(&mut self) -> f64 {
        (self.next() % 200_000) as f64 / 100_000.0 - 1.0
    }
}

fn mf(midi: i32) -> f64 {
    440.0 * 2f64.powf((midi - 69) as f64 / 12.0)
}

pub struct ProceduralOptions {
    pub vibe: String,
    pub bpm: f64,
    /// Root note offset 0..11 (0 = A).
    pub key_index: i64,
    pub bars: u32,
    pub seed: i64,
    /// 0..40 — delays off-beat 16ths, as a percentage of a 16th.
    pub swing: f64,
    /// 0..100 — overall intensity of the percussive parts.
    pub energy: f64,
    pub muted: Vec<Layer>,
}

/// Render a procedural loop as 16-bit mono WAV at 44.1 kHz, exactly
/// `bars` bars long. Mirrors the pattern logic of the standalone
/// LoopForge prototype (loopforge/runner/runner.py).
pub fn render_procedural(opts: &ProceduralOptions) -> (Vec<u8>, f64) {
    const SR: u32 = 44_100;
    let bpm = opts.bpm.clamp(50.0, 200.0);
    let bars = opts.bars.clamp(1, 8);
    let seconds = loop_seconds(bpm, bars);
    let n = (seconds * SR as f64).round() as usize;
    let mut rng = Rng(opts.seed as u64 ^ 0x51F7_15E);
    let energy = (opts.energy / 100.0).clamp(0.0, 1.0);

    let gain = |l: Layer| if opts.muted.contains(&l) { 0.0 } else { 1.0 };
    let (g_drums, g_hats, g_bass, g_chords) = (
        gain(Layer::Drums),
        gain(Layer::Hats),
        gain(Layer::Bass),
        gain(Layer::Chords),
    );

    let prog: [i32; 4] = match opts.vibe.as_str() {
        "dub" => [0, 0, -4, -2],
        "metalcore" => [0, 0, 1, 0],
        "ambient" => [0, -4, 8, 3],
        _ => [0, -4, 3, -2], // reggae (and anything unknown)
    };
    let root = 45 + (opts.key_index.rem_euclid(12) as i32);
    let spb = 60.0 / bpm;
    let step = spb / 4.0;

    // Per-layer buffers so mutes are exact gains on a sum, not re-renders.
    let mut layers: [Vec<f64>; 4] = [
        vec![0.0; n],
        vec![0.0; n],
        vec![0.0; n],
        vec![0.0; n],
    ];

    let total_steps = (bars * 16) as usize;
    for i in 0..total_steps {
        let bar = i / 16;
        let s16 = i % 16;
        let swung = if s16 % 2 == 1 {
            step * opts.swing.clamp(0.0, 40.0) / 100.0
        } else {
            0.0
        };
        let t = i as f64 * step + swung;
        let chord = root + prog[bar % 4];

        match opts.vibe.as_str() {
            "metalcore" => {
                if s16 % 4 == 0 || s16 == 10 || s16 == 11 {
                    add_kick(&mut layers[0], t);
                }
                if s16 == 4 || s16 == 12 {
                    add_noise(&mut layers[0], &mut rng, t, 0.8, 16.0, false);
                }
                if s16 % 2 == 0 {
                    add_noise(&mut layers[1], &mut rng, t, 0.2, 50.0, true);
                    tone(
                        &mut layers[2],
                        t,
                        chord - 12,
                        step * 1.8,
                        0.28,
                        true,
                    );
                }
                if s16 == 0 {
                    for nn in [0, 7, 12] {
                        tone(
                            &mut layers[3],
                                t,
                            chord + nn,
                            spb * 4.0,
                            0.07,
                            true,
                        );
                    }
                }
            }
            "ambient" => {
                if s16 == 0 {
                    for nn in [0, 3, 7, 14] {
                        tone(
                            &mut layers[3],
                                t,
                            chord + 12 + nn,
                            spb * 4.0,
                            0.09,
                            false,
                        );
                    }
                }
                if s16 % 4 == 0 {
                    tone(&mut layers[2], t, chord - 12, spb * 2.0, 0.35, false);
                }
            }
            _ => {
                // reggae / dub: one-drop feel.
                if s16 == 8 {
                    add_kick(&mut layers[0], t);
                    add_noise(&mut layers[0], &mut rng, t, 0.5, 18.0, false);
                }
                if s16 % 4 == 2 {
                    add_noise(&mut layers[1], &mut rng, t, 0.1 + 0.14 * energy, 60.0, true);
                }
                if s16 == 0 || s16 == 6 || s16 == 10 {
                    tone(&mut layers[2], t, chord - 12, step * 3.0, 0.5, false);
                }
                if s16 % 4 == 2 {
                    for nn in [0, 3, 7] {
                        tone(
                            &mut layers[3],
                                t,
                            chord + 12 + nn,
                            step * 1.5,
                            0.12,
                            false,
                        );
                    }
                }
            }
        }
    }

    let gains = [g_drums, g_hats, g_bass, g_chords];
    let mut mix = vec![0f64; n];
    for (buf, g) in layers.iter().zip(gains) {
        if g == 0.0 {
            continue;
        }
        for (m, s) in mix.iter_mut().zip(buf.iter()) {
            *m += s * g;
        }
    }

    // The procedural render is already on-grid; grid-fit only normalises
    // and crossfades. Run it through the same door as model output so every
    // LoopForge export has identical guarantees.
    let raw = write_wav16(SR, 1, &mix);
    let (fitted, secs, _) = grid_fit(&raw, bpm, bars).expect("procedural grid-fit");
    (fitted, secs)
}

fn add(buf: &mut [f64], t: f64, sr: u32, len: f64, f: &mut dyn FnMut(f64) -> f64) {
    let start = (t * sr as f64) as usize;
    let count = (len * sr as f64) as usize;
    for i in 0..count {
        if start + i < buf.len() {
            buf[start + i] += f(i as f64 / sr as f64);
        }
    }
}

fn add_kick(buf: &mut [f64], t: f64) {
    add(buf, t, 44_100, 0.3, &mut |x| {
        (2.0 * std::f64::consts::PI * (45.0 + 105.0 * (-x * 30.0).exp()) * x).sin()
            * 0.9
            * (-x * 14.0).exp()
    });
}

fn add_noise(buf: &mut [f64], rng: &mut Rng, t: f64, v: f64, decay: f64, hp: bool) {
    let mut prev = 0.0f64;
    add(buf, t, 44_100, 0.35, &mut |x| {
        let w = rng.noise();
        let y = if hp {
            let out = (w - prev) * v * (-x * decay).exp();
            prev = w;
            out
        } else {
            w * v * (-x * decay).exp()
        };
        y
    });
}

fn tone(buf: &mut [f64], t: f64, midi: i32, dur: f64, v: f64, saw: bool) {
    let f = mf(midi);
    if saw {
        add(buf, t, 44_100, dur, &mut |x| {
            (2.0 * ((f * x) % 1.0) - 1.0) * v * (-x * 3.0).exp()
        });
    } else {
        add(buf, t, 44_100, dur, &mut |x| {
            (2.0 * std::f64::consts::PI * f * x).sin() * v * (-x * 3.0).exp()
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sine_wav(sr: u32, ch: u16, frames: usize, freq: f64) -> Vec<u8> {
        let mut s = Vec::with_capacity(frames * ch as usize);
        for i in 0..frames {
            let v = (2.0 * std::f64::consts::PI * freq * i as f64 / sr as f64).sin() * 0.5;
            for _ in 0..ch {
                s.push(v);
            }
        }
        write_wav16(sr, ch, &s)
    }

    #[test]
    fn grid_fit_lands_on_exact_frames() {
        // 7% too long, stereo 48 kHz, asked for 4 bars at 74 BPM.
        let want_secs = loop_seconds(74.0, 4);
        let src = sine_wav(48_000, 2, (want_secs * 48_000.0 * 1.07) as usize, 220.0);
        let (out, secs, sr) = grid_fit(&src, 74.0, 4).unwrap();
        assert_eq!(sr, 48_000);
        assert!((secs - want_secs).abs() < 1e-9);
        let parsed = parse_wav(&out).unwrap();
        assert_eq!(parsed.samples.len(), (want_secs * 48_000.0).round() as usize * 2);
    }

    #[test]
    fn grid_fit_ceilings_the_peak_at_minus_1_dbtp() {
        // Unity sine in, peak out at the ceiling — never above it.
        let mut s = Vec::new();
        for i in 0..48_000 {
            s.push((2.0 * std::f64::consts::PI * 440.0 * i as f64 / 48_000.0).sin());
        }
        let src = write_wav16(48_000, 1, &s);
        let (out, _, _) = grid_fit(&src, 120.0, 2).unwrap(); // 4 s target, 1 s in
        let parsed = parse_wav(&out).unwrap();
        let peak = parsed.samples.iter().fold(0f64, |m, v| m.max(v.abs()));
        assert!(peak <= CEILING + 1e-4, "peak {peak} above −1 dBTP");
        assert!(peak > CEILING * 0.99, "peak {peak} should sit at the ceiling");
    }

    #[test]
    fn grid_fit_crossfades_the_loop_point() {
        // A ramp: head starts at 0, tail ends near 1. After the crossfade the
        // first samples must contain some of the tail, or the loop clicks.
        let frames = 48_000usize;
        let ramp: Vec<f64> = (0..frames).map(|i| i as f64 / frames as f64).collect();
        let src = write_wav16(48_000, 1, &ramp);
        let (out, _, _) = grid_fit(&src, 60.0, 4).unwrap(); // 16 s target
        let parsed = parse_wav(&out).unwrap();
        // First sample blends head(0) with the tail's start (~1.0) at sin(0)=0
        // for sample 0, but by a few ms in the tail must be audible.
        let mid = parsed.samples[48_000 / 100]; // 10 ms in
        assert!(mid > 0.05, "loop crossfade put no tail into the head: {mid}");
    }

    #[test]
    fn procedural_is_exact_and_deterministic() {
        let opts = ProceduralOptions {
            vibe: "reggae".into(),
            bpm: 82.0,
            key_index: 9,
            bars: 4,
            seed: 1523,
            swing: 12.0,
            energy: 60.0,
            muted: vec![],
        };
        let (a, secs_a) = render_procedural(&opts);
        let (b, secs_b) = render_procedural(&opts);
        assert_eq!(a, b, "same seed must render the same loop");
        assert!((secs_a - secs_b).abs() < 1e-9);
        let parsed = parse_wav(&a).unwrap();
        let want = (loop_seconds(82.0, 4) * 44_100.0).round() as usize;
        assert_eq!(parsed.samples.len(), want);
        assert!((secs_a - loop_seconds(82.0, 4)).abs() < 1e-9);
    }

    #[test]
    fn procedural_muting_drums_quietens_the_kick_beat() {
        let base = ProceduralOptions {
            vibe: "metalcore".into(),
            bpm: 140.0,
            key_index: 0,
            bars: 2,
            seed: 7,
            swing: 0.0,
            energy: 80.0,
            muted: vec![],
        };
        let energy_of = |wav: &[u8]| -> f64 {
            let p = parse_wav(wav).unwrap();
            // First beat region (kick territory) energy.
            p.samples[..4_410].iter().map(|s| s * s).sum()
        };
        let loud = render_procedural(&base);
        let muted_opts = ProceduralOptions {
            muted: vec![Layer::Drums],
            ..ProceduralOptions {
                vibe: "metalcore".into(),
                bpm: 140.0,
                key_index: 0,
                bars: 2,
                seed: 7,
                swing: 0.0,
                energy: 80.0,
                muted: vec![],
            }
        };
        let quiet = render_procedural(&muted_opts);
        assert!(
            energy_of(&quiet.0) < energy_of(&loud.0),
            "muting drums must reduce energy where the kick hits"
        );
    }
}
