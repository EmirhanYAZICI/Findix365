import fs from "node:fs";
import path from "node:path";

const SR = 44100;
const OUT_DIR = path.resolve(process.cwd(), "public", "sfx");
fs.mkdirSync(OUT_DIR, { recursive: true });

function writeWav(filename, samples) {
  const numSamples = samples.length;
  const buf = Buffer.alloc(44 + numSamples * 2);
  buf.write("RIFF", 0);
  buf.writeUInt32LE(36 + numSamples * 2, 4);
  buf.write("WAVE", 8);
  buf.write("fmt ", 12);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20); // PCM
  buf.writeUInt16LE(1, 22); // mono
  buf.writeUInt32LE(SR, 24);
  buf.writeUInt32LE(SR * 2, 28);
  buf.writeUInt16LE(2, 32);
  buf.writeUInt16LE(16, 34);
  buf.write("data", 36);
  buf.writeUInt32LE(numSamples * 2, 40);

  for (let i = 0; i < numSamples; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    buf.writeInt16LE(Math.round(s * 32767), 44 + i * 2);
  }
  fs.writeFileSync(path.join(OUT_DIR, filename), buf);
}

// 1. Deterministic PRNG noise-burst whoosh (filtered)
function makeWhoosh(dur = 0.72) {
  const n = Math.floor(SR * dur);
  const out = new Float32Array(n);
  let seed = 133791;
  let lp = 0;
  for (let i = 0; i < n; i++) {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    const white = (seed / 4294967296) * 2 - 1;
    const u = i / n;
    const env = Math.sin(Math.PI * Math.pow(u, 0.7)) * Math.pow(1 - u, 0.45);
    const cutoff = 0.03 + 0.14 * Math.sin(Math.PI * u);
    lp += cutoff * (white - lp);
    out[i] = lp * env * 1.65;
  }
  return out;
}

// 2. Clean sub-bass settle thump
function makeSubHit(dur = 0.55) {
  const n = Math.floor(SR * dur);
  const out = new Float32Array(n);
  let phase = 0;
  for (let i = 0; i < n; i++) {
    const t = i / SR;
    const freq = 48 + 78 * Math.exp(-t * 14);
    phase += (2 * Math.PI * freq) / SR;
    const env = Math.min(1, t / 0.008) * Math.exp(-t * 6.5);
    out[i] = Math.sin(phase) * env * 0.78;
  }
  return out;
}

// 3. Glassy modern corporate chime (D5 + A5 + F#6 shimmer)
function makeChime(dur = 1.4) {
  const n = Math.floor(SR * dur);
  const out = new Float32Array(n);
  const freqs = [587.33, 880.0, 1479.98];
  const amps = [0.36, 0.24, 0.12];
  for (let i = 0; i < n; i++) {
    const t = i / SR;
    const env = Math.min(1, t / 0.01) * Math.exp(-t * 2.8);
    let val = 0;
    for (let k = 0; k < freqs.length; k++) {
      val += Math.sin(2 * Math.PI * freqs[k] * t) * amps[k] * Math.exp(-t * (0.8 * k));
    }
    out[i] = val * env;
  }
  return out;
}

// 4. Subtle dark harmonic ambient pad bed (5.0s)
function makeBed(dur = 5.0) {
  const n = Math.floor(SR * dur);
  const out = new Float32Array(n);
  const chord = [73.42, 110.0, 146.83, 220.0]; // D2, A2, D3, A3
  for (let i = 0; i < n; i++) {
    const t = i / SR;
    const fadeIn = Math.min(1, t / 0.6);
    const fadeOut = Math.min(1, (dur - t) / 0.55);
    const env = fadeIn * fadeOut;
    let val = 0;
    for (let k = 0; k < chord.length; k++) {
      const detune = (k % 2 === 0 ? 1 : -1) * 0.3;
      val += Math.sin(2 * Math.PI * (chord[k] + detune) * t) * (0.14 / (k + 1));
    }
    out[i] = val * env * 0.72;
  }
  return out;
}

writeWav("whoosh.wav", makeWhoosh());
writeWav("sub_hit.wav", makeSubHit());
writeWav("chime.wav", makeChime());
writeWav("bed.wav", makeBed());

console.log("Generated SFX kit in", OUT_DIR, fs.readdirSync(OUT_DIR));
