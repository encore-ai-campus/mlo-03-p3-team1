/** Seeded PRNG (mulberry32): a mini-game layout is reproducible from its seed (tests, replays). */
export function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Standard normal sample (Box–Muller). */
export function gaussian(random: () => number): number {
  const u = Math.max(1e-9, random());
  const v = random();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

export const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export const between = (random: () => number, min: number, max: number) => min + (max - min) * random();

export function shuffle<T>(items: readonly T[], random: () => number): T[] {
  const out = [...items];
  for (let i = out.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/** Speed score: 1 up to `par` seconds, falling to 0 at `par + span`. */
export const speedScore = (seconds: number, par: number, span: number) => clamp01(1 - Math.max(0, seconds - par) / span);
