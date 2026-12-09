import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT_DIR = path.dirname(fileURLToPath(import.meta.url));

const SR = 48000;
const DURATION = 13.50;
const N = Math.round(SR * DURATION);
const L = new Float32Array(N);
const R = new Float32Array(N);

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const rand = mulberry32(911120);
const noiseBuf = new Float32Array(N);
for (let i = 0; i < N; i++) noiseBuf[i] = rand() * 2 - 1;

function addFilteredNoise(startSec, durSec, fc0, fc1, gain, pan = 0, shape = "bell") {
  const s0 = Math.max(0, Math.floor(startSec * SR));
  const len = Math.floor(durSec * SR);
  const s1 = Math.min(N, s0 + len);
  let y = 0;
  const gL = Math.cos((pan + 1) * Math.PI * 0.25) * gain;
  const gR = Math.sin((pan + 1) * Math.PI * 0.25) * gain;
  for (let i = s0; i < s1; i++) {
    const p = (i - s0) / Math.max(1, len);
    const fc = fc0 + (fc1 - fc0) * p;
    const alpha = Math.min(0.95, (2 * Math.PI * fc) / SR);
    y += alpha * (noiseBuf[i] - y);
    let env = Math.sin(p * Math.PI);
    if (shape === "swell") env = Math.pow(p, 1.6) * Math.sin(Math.min(1, (1 - p) * 6) * Math.PI * 0.5);
    else if (shape === "decay") env = Math.pow(1 - p, 2.3) * Math.min(1, p * 45);
    else if (shape === "plateau") {
      const a = Math.min(1, p / 0.14);
      const b = Math.min(1, (1 - p) / 0.18);
      env = a * a * (3 - 2 * a) * b * b * (3 - 2 * b);
    }
    L[i] += y * env * gL;
    R[i] += y * env * gR;
  }
}

function addTone(startSec, durSec, f0, f1, gain, pan = 0, attack = 0.008, decayPow = 2.4, harm2 = 0.22) {
  const s0 = Math.max(0, Math.floor(startSec * SR));
  const len = Math.floor(durSec * SR);
  const s1 = Math.min(N, s0 + len);
  const gL = Math.cos((pan + 1) * Math.PI * 0.25) * gain;
  const gR = Math.sin((pan + 1) * Math.PI * 0.25) * gain;
  let ph = 0, ph2 = 0;
  for (let i = s0; i < s1; i++) {
    const t = (i - s0) / SR;
    const p = (i - s0) / Math.max(1, len);
    const freq = f0 * Math.pow(f1 / f0, p);
    ph += (2 * Math.PI * freq) / SR;
    ph2 += (2 * Math.PI * freq * 2.0) / SR;
    const att = Math.min(1, t / Math.max(0.001, attack));
    const rel = Math.pow(1 - p, decayPow);
    const sig = (Math.sin(ph) + Math.sin(ph2) * harm2) * att * rel;
    L[i] += sig * gL;
    R[i] += sig * gR;
  }
}

function addClick(startSec, pitch, gain, pan = 0) {
  addTone(startSec, 0.048, pitch, pitch * 0.60, gain, pan, 0.0012, 3.6, 0.28);
  addFilteredNoise(startSec, 0.020, 3400, 1200, gain * 0.42, pan, "decay");
}

// Tight 120 BPM electronic-cinematic sub kick / pulse
function addKick(startSec, gain = 0.24, subEnd = 42) {
  addTone(startSec, 0.26, 138, subEnd, gain, 0, 0.0025, 2.7, 0.14);
  addFilteredNoise(startSec, 0.014, 2400, 900, gain * 0.24, 0, "decay");
}

function addHiHat(startSec, gain = 0.055, pan = 0.12) {
  const s0 = Math.max(0, Math.floor(startSec * SR));
  const len = Math.floor(0.032 * SR);
  const s1 = Math.min(N, s0 + len);
  let prev = 0;
  const gL = Math.cos((pan + 1) * Math.PI * 0.25) * gain;
  const gR = Math.sin((pan + 1) * Math.PI * 0.25) * gain;
  for (let i = s0; i < s1; i++) {
    const p = (i - s0) / Math.max(1, len);
    const hp = noiseBuf[i] - prev * 0.92;
    prev = noiseBuf[i];
    const env = Math.pow(1 - p, 3.2);
    L[i] += hp * env * gL;
    R[i] += hp * env * gR;
  }
}

// ============================================================
// DRIVING 120 BPM MINIMALIST PORSCHE COMMERCIAL SCORE (13.50s)
// ============================================================

// 1) ACT I (0.00s -> 1.35s): Warm opening breath + lens settle
addTone(0.00, 1.25, 73.42, 73.42, 0.16, 0, 0.03, 1.7, 0.14);
addFilteredNoise(0.00, 1.10, 480, 180, 0.10, 0, "decay");

// 2) ACT II (1.35s -> 3.55s): Pullback + Crisp Folio Deal + 3-Beat Spotlight Wave
addFilteredNoise(1.35, 0.42, 1100, 320, 0.15, 0, "bell");
addFilteredNoise(1.56, 0.56, 1900, 440, 0.24, 0, "decay");
addKick(1.56, 0.18, 52);

// 3 ascending Swiss mechanical ticks + muted rhythmic bass pops (2.15, 2.50, 2.88)
addClick(2.15, 1174.66, 0.16, -0.35);
addTone(2.15, 0.34, 146.83, 146.83, 0.14, -0.25, 0.004, 2.6, 0.20); // D3

addClick(2.50, 1479.98, 0.17, 0.0);
addTone(2.50, 0.34, 164.81, 164.81, 0.14, 0.0, 0.004, 2.6, 0.20);   // E3

addClick(2.88, 1760.00, 0.18, 0.35);
addTone(2.88, 0.40, 220.00, 220.00, 0.15, 0.25, 0.004, 2.5, 0.22);  // A3

// 3) ACT III RE-ASSEMBLY (3.55s -> 5.65s): Energetic Commercial Build
addFilteredNoise(3.68, 0.62, 320, 1300, 0.22, 0, "bell");
addKick(4.00, 0.28, 44); // Bar 3 downbeat impact!

// Monumental "911" rise (4.15s)
addFilteredNoise(4.15, 0.80, 280, 1400, 0.20, -0.1, "bell");
addTone(4.15, 0.85, 73.42, 110.0, 0.18, -0.1, 0.05, 1.9, 0.22);

// Porsche reveal (4.75s) + authentic suspension thud (5.25s) + taillight relay click (5.28s)
addFilteredNoise(4.75, 0.50, 2100, 720, 0.18, 0.15, "bell");
addKick(5.25, 0.36, 38); // Grounded chassis suspension thud!
addClick(5.28, 2093.0, 0.15, 0.22); // Taillight relay snap

// 4) STAGE A (5.65s -> 7.55s): Signal Red Paint Sweep + Z-Plane Swiss Ribbon + 120 BPM Groove!
addFilteredNoise(5.65, 0.92, 520, 2500, 0.20, 0, "bell");
addTone(5.65, 1.05, 293.66, 440.00, 0.10, 0, 0.04, 2.2, 0.20);
addClick(5.85, 1567.98, 0.12, -0.2);

// Tight driving 120 BPM rhythmic pulse from 5.50s -> 11.50s (every 0.50s beat + crisp off-beat hats!)
for (let beatSec = 5.50; beatSec <= 11.50; beatSec += 0.50) {
  const isDusk = beatSec >= 7.50;
  const isDownbeat = Math.abs((beatSec - 5.50) % 2.0) < 0.01;
  addKick(beatSec, isDusk ? (isDownbeat ? 0.34 : 0.25) : 0.19, isDusk ? 40 : 48);
  // Crisp off-beat metallic micro-hat
  if (beatSec + 0.25 < 11.65) {
    addHiHat(beatSec + 0.25, isDusk ? 0.068 : 0.042, ((Math.round(beatSec * 2) % 2) ? 0.22 : -0.22));
  }
  // Subtle pulsing saw-warmth analog bass notes (D2 -> Bb1 -> C2 -> A1 progression across dusk climax!)
  const bassFreq = beatSec < 7.50 ? 73.42 : beatSec < 9.50 ? 58.27 : beatSec < 10.50 ? 65.41 : 55.0;
  addTone(beatSec + 0.02, 0.42, bassFreq, bassFreq, isDusk ? 0.17 : 0.12, 0, 0.015, 1.8, 0.32);
}

// 5) STAGE B (7.55s -> 9.80s): BAR 5 MAJOR DROP — Daylight -> Alpine Rain Dusk Split-Wipe!
addFilteredNoise(7.55, 1.25, 2600, 380, 0.30, 0, "bell"); // Crisp curtain slice!
addTone(7.55, 1.80, 98.0, 44.0, 0.34, 0, 0.010, 1.9, 0.18); // Storm sub drop!
// Stereo Alpine rain bed strictly inside Dusk window (7.60s -> 12.65s)
addFilteredNoise(7.60, 5.05, 3600, 3200, 0.11, -0.45, "plateau");
addFilteredNoise(7.65, 5.00, 4200, 3800, 0.10, +0.45, "plateau");
// Taillight flare bloom (8.20s)
addTone(8.20, 0.90, 587.33, 587.33, 0.085, 0.20, 0.02, 2.4, 0.14);

// 6) STAGE C (9.45s -> 11.65s): Lush Volumetric Light Shaft + Cinematic Chord Pad!
addFilteredNoise(9.60, 1.80, 420, 2100, 0.16, 0.15, "bell");
const padNotes = [
  { f: 73.42,  g: 0.13,  pan:  0.00 },
  { f: 110.00, g: 0.095, pan: -0.25 },
  { f: 164.81, g: 0.068, pan:  0.28 },
  { f: 220.00, g: 0.058, pan: -0.32 },
  { f: 293.66, g: 0.050, pan:  0.20 },
  { f: 329.63, g: 0.036, pan: -0.14 },
];
const padStart = Math.floor(7.55 * SR);
const padEnd = Math.floor(12.60 * SR);
const padLen = padEnd - padStart;
for (const n of padNotes) {
  const gL = Math.cos((n.pan + 1) * Math.PI * 0.25) * n.g;
  const gR = Math.sin((n.pan + 1) * Math.PI * 0.25) * n.g;
  let p1 = rand() * Math.PI * 2;
  let p2 = rand() * Math.PI * 2;
  for (let i = padStart; i < padEnd; i++) {
    const u = (i - padStart) / padLen;
    const envIn = Math.min(1, u / 0.16);
    const envOut = Math.min(1, (1 - u) / 0.24);
    const env = envIn * envIn * (3 - 2 * envIn) * envOut * envOut * (3 - 2 * envOut);
    p1 += (2 * Math.PI * n.f) / SR;
    p2 += (2 * Math.PI * (n.f * 1.003)) / SR;
    const sig = (Math.sin(p1) * 0.65 + Math.sin(p2) * 0.35) * env;
    L[i] += sig * gL;
    R[i] += sig * gR;
  }
}

// 7) ACT IV (11.65s -> 13.50s): Snappy Reverse Curtain Slice -> Clean Daylight Loop Tail
addFilteredNoise(11.65, 1.05, 2200, 320, 0.24, 0, "bell");
addTone(11.65, 1.25, 110.0, 73.42, 0.15, 0, 0.02, 2.1, 0.12);

// Soft mastering saturation + 15ms loop-safe edge fade
let peak = 0;
for (let i = 0; i < N; i++) {
  L[i] = Math.tanh(L[i] * 1.18);
  R[i] = Math.tanh(R[i] * 1.18);
  const fadeSamples = Math.floor(0.015 * SR);
  if (i < fadeSamples) {
    const f = i / fadeSamples;
    L[i] *= f; R[i] *= f;
  } else if (i > N - fadeSamples) {
    const f = (N - i) / fadeSamples;
    L[i] *= f; R[i] *= f;
  }
  peak = Math.max(peak, Math.abs(L[i]), Math.abs(R[i]));
}
const norm = peak > 0.001 ? 0.88 / peak : 1;

const dataBytes = N * 4;
const buf = Buffer.alloc(44 + dataBytes);
buf.write("RIFF", 0);
buf.writeUInt32LE(36 + dataBytes, 4);
buf.write("WAVE", 8);
buf.write("fmt ", 12);
buf.writeUInt32LE(16, 16);
buf.writeUInt16LE(1, 20);
buf.writeUInt16LE(2, 22);
buf.writeUInt32LE(SR, 24);
buf.writeUInt32LE(SR * 4, 28);
buf.writeUInt16LE(4, 32);
buf.writeUInt16LE(16, 34);
buf.write("data", 36);
buf.writeUInt32LE(dataBytes, 40);

for (let i = 0; i < N; i++) {
  const sL = Math.max(-32767, Math.min(32767, Math.round(L[i] * norm * 32767)));
  const sR = Math.max(-32767, Math.min(32767, Math.round(R[i] * norm * 32767)));
  buf.writeInt16LE(sL, 44 + i * 4);
  buf.writeInt16LE(sR, 44 + i * 4 + 2);
}

const outPath = path.join(ROOT_DIR, "audio_13_5s.wav");
fs.writeFileSync(outPath, buf);
console.log(`Generated driving 120 BPM 13.50s stereo score: ${outPath} (${(buf.length / 1024 / 1024).toFixed(2)} MB)`);
