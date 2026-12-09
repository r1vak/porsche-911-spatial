import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT_DIR = path.dirname(fileURLToPath(import.meta.url));

const SR = 48000;

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function createTrack(duration, seed) {
  const N = Math.round(SR * duration);
  const L = new Float32Array(N);
  const R = new Float32Array(N);
  const rand = mulberry32(seed);
  const noise = new Float32Array(N);
  for (let i = 0; i < N; i++) noise[i] = rand() * 2 - 1;

  function addNoise(s, d, fc0, fc1, gain, pan = 0, shape = "bell") {
    const s0 = Math.max(0, Math.floor(s * SR));
    const len = Math.floor(d * SR);
    const s1 = Math.min(N, s0 + len);
    let y = 0;
    const gL = Math.cos((pan + 1) * Math.PI * 0.25) * gain;
    const gR = Math.sin((pan + 1) * Math.PI * 0.25) * gain;
    for (let i = s0; i < s1; i++) {
      const p = (i - s0) / Math.max(1, len);
      const fc = fc0 + (fc1 - fc0) * p;
      const a = Math.min(0.95, (2 * Math.PI * fc) / SR);
      y += a * (noise[i] - y);
      let env = Math.sin(p * Math.PI);
      if (shape === "decay") env = Math.pow(1 - p, 2.3) * Math.min(1, p * 50);
      else if (shape === "swell") env = Math.pow(p, 1.6) * Math.sin(Math.min(1, (1 - p) * 6) * Math.PI * 0.5);
      L[i] += y * env * gL;
      R[i] += y * env * gR;
    }
  }

  function addTone(s, d, f0, f1, gain, pan = 0, att = 0.008, pow = 2.4, h2 = 0.20) {
    const s0 = Math.max(0, Math.floor(s * SR));
    const len = Math.floor(d * SR);
    const s1 = Math.min(N, s0 + len);
    const gL = Math.cos((pan + 1) * Math.PI * 0.25) * gain;
    const gR = Math.sin((pan + 1) * Math.PI * 0.25) * gain;
    let ph = 0, ph2 = 0;
    for (let i = s0; i < s1; i++) {
      const t = (i - s0) / SR;
      const p = (i - s0) / Math.max(1, len);
      const f = f0 * Math.pow(f1 / f0, p);
      ph += (2 * Math.PI * f) / SR;
      ph2 += (2 * Math.PI * f * 2) / SR;
      const e = Math.min(1, t / Math.max(0.001, att)) * Math.pow(1 - p, pow);
      const sig = (Math.sin(ph) + Math.sin(ph2) * h2) * e;
      L[i] += sig * gL;
      R[i] += sig * gR;
    }
  }

  function addClick(s, pitch, gain, pan = 0) {
    addTone(s, 0.042, pitch, pitch * 0.58, gain, pan, 0.0012, 3.8, 0.26);
    addNoise(s, 0.018, 3200, 1200, gain * 0.36, pan, "decay");
  }

  function addPad(s, d, notes) {
    const s0 = Math.max(0, Math.floor(s * SR));
    const s1 = Math.min(N, Math.floor((s + d) * SR));
    const len = Math.max(1, s1 - s0);
    for (const n of notes) {
      const gL = Math.cos((n.pan + 1) * Math.PI * 0.25) * n.g;
      const gR = Math.sin((n.pan + 1) * Math.PI * 0.25) * n.g;
      let p1 = rand() * Math.PI * 2;
      let p2 = rand() * Math.PI * 2;
      for (let i = s0; i < s1; i++) {
        const u = (i - s0) / len;
        const a = Math.min(1, u / 0.18);
        const b = Math.min(1, (1 - u) / 0.24);
        const env = a * a * (3 - 2 * a) * b * b * (3 - 2 * b);
        p1 += (2 * Math.PI * n.f) / SR;
        p2 += (2 * Math.PI * (n.f * 1.003)) / SR;
        const sig = (Math.sin(p1) * 0.65 + Math.sin(p2) * 0.35) * env;
        L[i] += sig * gL;
        R[i] += sig * gR;
      }
    }
  }

  function save(outPath) {
    let peak = 0;
    const fade = Math.floor(0.015 * SR);
    for (let i = 0; i < N; i++) {
      L[i] = Math.tanh(L[i] * 1.15);
      R[i] = Math.tanh(R[i] * 1.15);
      if (i < fade) { const f = i / fade; L[i] *= f; R[i] *= f; }
      else if (i > N - fade) { const f = (N - i) / fade; L[i] *= f; R[i] *= f; }
      peak = Math.max(peak, Math.abs(L[i]), Math.abs(R[i]));
    }
    const norm = peak > 0.001 ? 0.86 / peak : 1;
    const dataBytes = N * 4;
    const buf = Buffer.alloc(44 + dataBytes);
    buf.write("RIFF", 0); buf.writeUInt32LE(36 + dataBytes, 4); buf.write("WAVE", 8);
    buf.write("fmt ", 12); buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20);
    buf.writeUInt16LE(2, 22); buf.writeUInt32LE(SR, 24); buf.writeUInt32LE(SR * 4, 28);
    buf.writeUInt16LE(4, 32); buf.writeUInt16LE(16, 34); buf.write("data", 36);
    buf.writeUInt32LE(dataBytes, 40);
    for (let i = 0; i < N; i++) {
      buf.writeInt16LE(Math.max(-32767, Math.min(32767, Math.round(L[i] * norm * 32767))), 44 + i * 4);
      buf.writeInt16LE(Math.max(-32767, Math.min(32767, Math.round(R[i] * norm * 32767))), 44 + i * 4 + 2);
    }
    fs.writeFileSync(outPath, buf);
    console.log(`Saved ${outPath} (${(buf.length / 1024 / 1024).toFixed(2)} MB)`);
  }

  return { addNoise, addTone, addClick, addPad, save };
}

// ============================================================
// 1. VARIANT A (12.0s) — Tactile Apple/Linear UI Inspector Foley
// ============================================================
{
  const tr = createTrack(12.0, 1001);
  // Subtle warm minimalist UI bed
  tr.addPad(0.15, 11.7, [
    { f: 110.0, g: 0.09, pan: 0 },
    { f: 164.81, g: 0.06, pan: -0.25 },
    { f: 220.0, g: 0.05, pan: 0.25 },
    { f: 329.63, g: 0.035, pan: -0.15 },
  ]);
  // 0.90 -> 2.90s: Grab Depth slider & scrub 0 -> 260mm (delicate haptic detents!)
  tr.addClick(0.90, 1480, 0.16, -0.15);
  tr.addNoise(0.95, 1.90, 620, 1850, 0.14, 0, "bell");
  for (let i = 0; i < 8; i++) {
    const t = 1.05 + i * 0.22;
    tr.addClick(t, 920 + i * 95, 0.065, -0.25 + i * 0.07);
  }
  // 3.20s: Click Porsche eye OFF -> soft glass lift
  tr.addClick(3.20, 1680, 0.20, 0.25);
  tr.addTone(3.20, 0.35, 520, 340, 0.10, 0.2, 0.004, 2.5, 0.12);
  // 4.25s: Click Porsche eye ON -> crisp tactile settle
  tr.addClick(4.25, 1980, 0.20, 0.25);
  tr.addTone(4.25, 0.40, 380, 587.33, 0.11, 0.2, 0.005, 2.4, 0.15);
  // 5.35s: Click Signal Red swatch -> lush warm harmonic sweep across orbit
  tr.addClick(5.35, 1760, 0.22, -0.15);
  tr.addTone(5.35, 1.25, 293.66, 440.0, 0.12, 0, 0.025, 2.0, 0.22);
  tr.addNoise(5.40, 1.60, 480, 1900, 0.13, 0, "bell");
  // 7.60 -> 9.80s: Drag Depth back 260 -> 0mm + magnetic snap lock!
  tr.addClick(7.60, 1320, 0.15, 0.15);
  tr.addNoise(7.65, 1.95, 1650, 480, 0.15, 0, "bell");
  for (let i = 0; i < 6; i++) {
    tr.addClick(7.80 + i * 0.28, 1520 - i * 110, 0.06, 0.2 - i * 0.08);
  }
  tr.addTone(9.65, 0.45, 98, 55, 0.22, 0, 0.006, 2.6, 0.14); // Magnetic lock thump
  // 10.65s: Click Charcoal swatch back
  tr.addClick(10.65, 1480, 0.18, -0.2);
  tr.addTone(10.65, 0.55, 440, 293.66, 0.08, -0.1, 0.015, 2.3, 0.14);
  tr.save(path.join(ROOT_DIR, "variant_a_inspector", "audio_a.wav"));
}

// ============================================================
// 2. VARIANT B (12.0s) — Spatial 3D Bullet-Time Cinematic Score
// ============================================================
{
  const tr = createTrack(12.0, 2002);
  // Deep spatial atmospheric chord pad (entire 12s arc)
  tr.addPad(0.05, 11.9, [
    { f: 73.42,  g: 0.16, pan:  0.00 },
    { f: 110.00, g: 0.11, pan: -0.28 },
    { f: 164.81, g: 0.075, pan: 0.30 },
    { f: 220.00, g: 0.065, pan: -0.35 },
    { f: 293.66, g: 0.052, pan: 0.22 },
    { f: 369.99, g: 0.036, pan: -0.18 },
  ]);
  // 1.20s: Spatial liftoff sub-bloom & airy stereo arc whoosh
  tr.addTone(1.20, 2.40, 65.41, 73.42, 0.22, 0, 0.18, 1.8, 0.18);
  tr.addNoise(1.25, 2.60, 260, 1450, 0.20, 0.35, "bell");
  // 4.60s: Low-angle bullet-time pass across center + Signal Red ignition (5.15s)
  tr.addNoise(4.60, 2.40, 420, 2100, 0.22, -0.30, "bell");
  tr.addTone(5.15, 2.20, 146.83, 220.0, 0.15, 0.15, 0.08, 1.9, 0.24);
  tr.addTone(5.15, 1.60, 55.0, 44.0, 0.26, 0, 0.04, 2.0, 0.16);
  // 8.20 -> 10.80s: Sweeping return arc back into flat photograph
  tr.addNoise(8.20, 2.40, 1400, 320, 0.19, 0.20, "bell");
  tr.addTone(10.65, 0.90, 92, 55, 0.18, 0, 0.015, 2.4, 0.12);
  tr.save(path.join(ROOT_DIR, "variant_b_spatial", "audio_b.wav"));
}

// ============================================================
// 3. VARIANT C (10.0s) — Blender 5.2 Physical Sculpture Studio Score
// ============================================================
{
  const tr = createTrack(10.0, 3003);
  // Sculptural museum studio drone (D minor open fifth + luminous glass overtone)
  tr.addPad(0.05, 9.9, [
    { f: 73.42,  g: 0.17, pan:  0.00 },
    { f: 110.00, g: 0.11, pan: -0.25 },
    { f: 146.83, g: 0.08, pan:  0.25 },
    { f: 220.00, g: 0.06, pan: -0.30 },
    { f: 329.63, g: 0.04, pan:  0.25 },
    { f: 440.00, g: 0.028, pan: -0.20 },
  ]);
  // 1.40s: Physical glass slabs glide apart over wet slate floor
  tr.addNoise(1.40, 2.40, 340, 1280, 0.19, 0.30, "bell");
  tr.addTone(1.45, 1.90, 82.41, 73.42, 0.20, 0, 0.12, 1.9, 0.18);
  // 4.20s: Signal Red crimson bloom + rack focus sweep
  tr.addTone(4.20, 2.50, 293.66, 369.99, 0.11, -0.20, 0.15, 2.0, 0.20);
  tr.addTone(4.20, 1.80, 58.27, 55.0, 0.24, 0, 0.05, 2.0, 0.15);
  tr.addNoise(4.30, 2.20, 520, 1800, 0.17, -0.30, "bell");
  // 7.60s: Slabs glide seamlessly back together
  tr.addNoise(7.60, 1.80, 1250, 320, 0.16, 0.15, "bell");
  tr.addTone(9.10, 0.70, 92, 55, 0.16, 0, 0.015, 2.5, 0.10);
  tr.save(path.join(ROOT_DIR, "variant_c_blender", "audio_c.wav"));
}
