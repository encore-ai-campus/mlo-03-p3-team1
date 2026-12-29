import { useEffect, useRef, useState, type RefObject } from 'react';
import { playClock } from '../../game/core/playClock';
import { miniGames } from '../../game/minigames/controller';
import type { MiniGameResult, ProductCard } from '../../game/minigames/types';

/** Longest step of one frame (s): the browser draws none while the tab is hidden. */
const MAX_FRAME = 0.25;

export interface GameProps<S> {
  spec: S;
  /** Called once when the game is over. */
  onDone(result: MiniGameResult): void;
}

/**
 * Calls `fn(t, dt)` every animation frame (t: seconds played) and re-renders the game. Time in another
 * tab or behind the lock does not count.
 * `active: false` freezes it (the result is shown).
 */
export function useGameLoop(fn: (t: number, dt: number) => void, active = true): number {
  const ref = useRef(fn);
  ref.current = fn;
  const [t, setT] = useState(0);
  useEffect(() => {
    if (!active) return;
    let raf = 0;
    let time = t;
    let last = performance.now();
    const tick = (now: number) => {
      const passed = Math.max(0, (now - last) / 1000);
      last = now;
      if (!playClock.paused) {
        time += Math.min(MAX_FRAME, passed);
        ref.current(time, Math.min(0.05, passed));
        setT(time);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);
  return t;
}

/** Registers what an automated player needs to know about the game right now (E2E with real input). */
export function useProbe(probe: () => unknown): void {
  const ref = useRef(probe);
  ref.current = probe;
  useEffect(() => {
    miniGames.probe = () => ref.current();
    return () => {
      miniGames.probe = null;
    };
  }, []);
}

/** Space (or the left mouse button on the play area): edge-triggered press for timing games. */
export function useSpace(onPress: () => void, active: boolean): void {
  const ref = useRef(onPress);
  ref.current = onPress;
  useEffect(() => {
    if (!active) return;
    const down = (e: KeyboardEvent) => {
      if (e.code !== 'Space' || e.repeat) return;
      e.preventDefault();
      ref.current();
    };
    window.addEventListener('keydown', down);
    return () => window.removeEventListener('keydown', down);
  }, [active]);
}

/** Space held down (the scanner trigger): `onChange(true)` on press, `onChange(false)` on release. */
export function useSpaceHold(onChange: (down: boolean) => void, active: boolean): void {
  const ref = useRef(onChange);
  ref.current = onChange;
  useEffect(() => {
    if (!active) return;
    const down = (e: KeyboardEvent) => {
      if (e.code !== 'Space') return;
      e.preventDefault();
      if (!e.repeat) ref.current(true);
    };
    const up = (e: KeyboardEvent) => {
      if (e.code === 'Space') ref.current(false);
    };
    window.addEventListener('keydown', down);
    window.addEventListener('keyup', up);
    return () => {
      window.removeEventListener('keydown', down);
      window.removeEventListener('keyup', up);
    };
  }, [active]);
}

/** Maps between client (page) pixels and the play area's own units (an SVG viewBox or a fixed box). */
export function areaMapper(ref: RefObject<Element | null>, width: number, height: number) {
  return {
    toArea(clientX: number, clientY: number) {
      const r = ref.current?.getBoundingClientRect();
      if (!r) return { x: 0, y: 0 };
      return { x: ((clientX - r.left) * width) / r.width, y: ((clientY - r.top) * height) / r.height };
    },
    toClient(x: number, y: number) {
      const r = ref.current?.getBoundingClientRect();
      if (!r) return { x: 0, y: 0 };
      return { x: r.left + (x * r.width) / width, y: r.top + (y * r.height) / height };
    },
  };
}

/** Remaining time of a limited step. */
export function TimeBar({ left, total }: { left: number; total: number }) {
  const pct = Math.max(0, Math.min(100, (left / total) * 100));
  return (
    <div className="mg-timebar" title={`남은 시간 ${Math.max(0, left).toFixed(1)}초`}>
      <div className={pct < 25 ? 'mg-timebar-fill low' : 'mg-timebar-fill'} style={{ width: `${pct}%` }} />
    </div>
  );
}

/** A product as drawn in the mini-games: a colored package with the start of its name. */
export function ProductBadge({ card, size = 40 }: { card: ProductCard; size?: number }) {
  return (
    <span className="mg-product" style={{ width: size, height: size, background: card.color }}>
      <span>{card.name.replace(/\s+/g, '').slice(0, 2)}</span>
    </span>
  );
}
