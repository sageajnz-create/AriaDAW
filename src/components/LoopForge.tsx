import { useEffect, useState } from "react";
import { api, onEvent } from "../api";
import { isDesktop } from "../preview";
import type { LoopOptions } from "../types";

const VIBES = ["reggae", "dub", "metalcore", "ambient"] as const;

// Same key list the Studio mode offers, so a loop and a song speak the same
// musical language.
const KEYSCALES = [
  "C major", "G major", "D major", "A major", "E major", "F major",
  "B♭ major", "E♭ major", "A minor", "E minor", "B minor", "D minor",
  "G minor", "C minor", "F# minor",
] as const;

const LAYERS = ["drums", "hats", "bass", "chords"] as const;
type Layer = (typeof LAYERS)[number];

/** Chromatic offset from A, for the procedural renderer's root note. */
function keyIndexOf(keyscale: string): number {
  const root = keyscale.split(" ")[0];
  const base: Record<string, number> = {
    A: 0, B: 2, C: 3, D: 5, E: 7, F: 8, G: 10,
  };
  let v = base[root[0]] ?? 0;
  if (root.includes("#")) v += 1;
  if (root.includes("♭")) v -= 1;
  return ((v % 12) + 12) % 12;
}

interface Props {
  engineReady: boolean;
}

export default function LoopForge({ engineReady }: Props) {
  const [engine, setEngine] = useState<LoopOptions["engine"]>("ace-step");
  const [vibe, setVibe] = useState<string>("reggae");
  const [prompt, setPrompt] = useState("");
  const [bpm, setBpm] = useState(82);
  const [keyscale, setKeyscale] = useState<string>("A minor");
  const [bars, setBars] = useState(4);
  const [seed, setSeed] = useState("");
  const [swing, setSwing] = useState(12);
  const [energy, setEnergy] = useState(60);
  const [negative, setNegative] = useState("");
  const [muted, setMuted] = useState<Record<Layer, boolean>>({
    drums: false, hats: false, bass: false, chords: false,
  });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const procedural = engine === "procedural";

  useEffect(() => {
    const offs = [
      onEvent("gen:done", () => {
        setBusy(false);
        setMessage("Loop made — it's in My songs, on the exact grid you asked for.");
      }),
      onEvent<{ message: string }>("gen:error", (p) => {
        setBusy(false);
        setMessage(`That loop didn't come out: ${p.message}`);
      }),
    ];
    return () => { offs.forEach((o) => o.then((f) => f())); };
  }, []);

  async function make() {
    setBusy(true);
    setMessage(null);
    const seedNum = seed.trim() === "" ? null : Number(seed);
    try {
      await api.generateLoop({
        engine,
        prompt: prompt.trim(),
        vibe,
        bpm,
        keyscale,
        key_index: keyIndexOf(keyscale),
        bars,
        seed: seedNum !== null && Number.isFinite(seedNum) ? Math.trunc(seedNum) : null,
        swing,
        energy,
        negative: negative.trim() || null,
        muted: LAYERS.filter((l) => muted[l]),
      });
      if (!isDesktop) {
        setBusy(false);
        setMessage("Design preview — loops render in the real app.");
      }
    } catch (e) {
      setBusy(false);
      setMessage(`That loop didn't come out: ${e}`);
    }
  }

  const seconds = (bars * 4 * 60) / Math.max(1, bpm);

  return (
    <div className="loopforge">
      <h2>Loops</h2>
      <p className="setup-lead">
        A short loop at an exact tempo and an exact number of bars, so it drops
        into your music app and repeats without drifting. Models wander a few
        percent; LoopForge fits the result back onto the grid before saving.
      </p>

      <fieldset className="field">
        <legend>Which engine?</legend>
        <label className="check">
          <input
            type="radio" name="lf-engine" value="ace-step"
            checked={engine === "ace-step"}
            onChange={() => setEngine("ace-step")}
            disabled={busy}
          />
          ACE-Step loop (grid-fit)
        </label>
        <label className="check">
          <input
            type="radio" name="lf-engine" value="procedural"
            checked={procedural}
            onChange={() => setEngine("procedural")}
            disabled={busy}
          />
          Procedural loop (built in, instant)
        </label>
        <p className="hint">
          {procedural
            ? "Rendered by Aria itself — no download, no waiting, and the layer mutes below apply."
            : "Uses the ACE-Step models Aria already downloaded (MIT licence). Nothing extra to fetch; layer mutes don't apply to a finished mix, so they're off here."}
        </p>
      </fieldset>

      <div className="field">
        <label htmlFor="lf-prompt">Describe the loop</label>
        <input
          id="lf-prompt" type="text" value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="deep dub, heavy sub, sparse drums"
          disabled={busy}
          aria-describedby="lf-prompt-hint"
        />
        <p className="hint" id="lf-prompt-hint">
          {procedural
            ? "The procedural engine plays its pattern; the words name the saved file."
            : "Steers the model. The vibe below is added to this."}
        </p>
      </div>

      <div className="field">
        <label htmlFor="lf-vibe">Vibe</label>
        <select id="lf-vibe" value={vibe} onChange={(e) => setVibe(e.target.value)} disabled={busy}>
          {VIBES.map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
      </div>

      <div className="field">
        <label htmlFor="lf-bpm">Tempo (BPM)</label>
        <input
          id="lf-bpm" type="number" min={50} max={200} step={1} value={bpm}
          onChange={(e) => setBpm(Number(e.target.value))}
          disabled={busy}
        />
      </div>

      <div className="field">
        <label htmlFor="lf-key">Key</label>
        <select id="lf-key" value={keyscale} onChange={(e) => setKeyscale(e.target.value)} disabled={busy}>
          {KEYSCALES.map((k) => <option key={k} value={k}>{k}</option>)}
        </select>
      </div>

      <div className="field">
        <label htmlFor="lf-bars">Bars</label>
        <select id="lf-bars" value={bars} onChange={(e) => setBars(Number(e.target.value))} disabled={busy}>
          {[1, 2, 4, 8].map((b) => (
            <option key={b} value={b}>{b} bar{b === 1 ? "" : "s"}</option>
          ))}
        </select>
        <p className="hint">
          {bars} bars at {bpm || 0} BPM is {seconds.toFixed(2)} seconds — the saved file is exactly that long.
        </p>
      </div>

      <div className="field">
        <label htmlFor="lf-seed">Seed (optional)</label>
        <input
          id="lf-seed" type="number" min={0} step={1} value={seed}
          onChange={(e) => setSeed(e.target.value)}
          placeholder="Leave empty for a surprise"
          disabled={busy}
        />
      </div>

      <div className="field">
        <label htmlFor="lf-swing">Swing: {swing}%</label>
        <input
          id="lf-swing" type="range" min={0} max={40} value={swing}
          onChange={(e) => setSwing(Number(e.target.value))}
          disabled={busy}
        />
      </div>

      <div className="field">
        <label htmlFor="lf-energy">Energy: {energy}%</label>
        <input
          id="lf-energy" type="range" min={0} max={100} value={energy}
          onChange={(e) => setEnergy(Number(e.target.value))}
          disabled={busy}
        />
        <p className="hint">
          {procedural
            ? "How hard the percussive parts hit."
            : "Passed to the model as part of the description."}
        </p>
      </div>

      {!procedural && (
        <div className="field">
          <label htmlFor="lf-negative">Avoid (optional)</label>
          <input
            id="lf-negative" type="text" value={negative}
            onChange={(e) => setNegative(e.target.value)}
            placeholder="vocals, busy lead guitar"
            disabled={busy}
          />
        </div>
      )}

      <fieldset className="field" disabled={!procedural || busy}>
        <legend>Layers (procedural only)</legend>
        <div className="loop-mutes">
          {LAYERS.map((l) => (
            <label key={l} className="check">
              <input
                type="checkbox"
                checked={muted[l]}
                onChange={(e) => setMuted((m) => ({ ...m, [l]: e.target.checked }))}
              />
              Mute {l}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="btn-row">
        <button
          type="button" className="btn btn-primary"
          onClick={make}
          disabled={busy || (!procedural && !engineReady)}
        >
          {busy ? "Making the loop…" : "Make loop"}
        </button>
        {!procedural && !engineReady && (
          <span className="hint">The engine is still starting — one moment.</span>
        )}
      </div>

      {message && (
        <div className="notice notice-info" role="status">
          <p>{message}</p>
        </div>
      )}
    </div>
  );
}
