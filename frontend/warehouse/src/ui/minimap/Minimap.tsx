import { useEffect, useRef } from 'react';
import { JOB_META } from '../../domain/types';
import { playerRuntime } from '../../game/core/runtime';
import { hasGameServices, getGameServices } from '../../game/services';
import { boxRect } from '../../game/world/geometry';
import { OBSTACLES } from '../../game/world/layout';
import { BOUNDS, MAIN_AISLE, ZONES } from '../../game/world/layoutData';
import { useGameStore } from '../../state/gameStore';

const SCALE = 3; // px per meter
const WIDTH = Math.round((BOUNDS.maxX - BOUNDS.minX) * SCALE);
const HEIGHT = Math.round((BOUNDS.maxZ - BOUNDS.minZ) * SCALE);
const px = (x: number) => (x - BOUNDS.minX) * SCALE;
const pz = (z: number) => (z - BOUNDS.minZ) * SCALE;

function drawStatic(): HTMLCanvasElement {
  const c = document.createElement('canvas');
  c.width = WIDTH;
  c.height = HEIGHT;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#cfd5dc';
  ctx.fillRect(0, 0, WIDTH, HEIGHT);
  for (const z of ZONES) {
    ctx.fillStyle = z.color;
    ctx.fillRect(px(z.rect.minX), pz(z.rect.minZ), (z.rect.maxX - z.rect.minX) * SCALE, (z.rect.maxZ - z.rect.minZ) * SCALE);
  }
  ctx.fillStyle = '#b8c1cc';
  ctx.fillRect(0, pz(MAIN_AISLE.minZ), WIDTH, (MAIN_AISLE.maxZ - MAIN_AISLE.minZ) * SCALE);
  for (const o of OBSTACLES) {
    const r = boxRect(o.box);
    ctx.fillStyle = o.kind === 'rack' ? '#2f6db5' : o.kind === 'prop' ? '#8792a0' : '#475569';
    ctx.fillRect(px(r.minX), pz(r.minZ), Math.max(1, (r.maxX - r.minX) * SCALE), Math.max(1, (r.maxZ - r.minZ) * SCALE));
  }
  ctx.font = '700 11px Malgun Gothic, sans-serif';
  ctx.textAlign = 'center';
  for (const z of ZONES) {
    ctx.fillStyle = z.accent;
    const full = `${z.code} ${z.name}`;
    const width = (z.rect.maxX - z.rect.minX) * SCALE;
    ctx.fillText(ctx.measureText(full).width + 6 < width ? full : z.code, px((z.rect.minX + z.rect.maxX) / 2), pz(z.rect.minZ) + 14);
  }
  return c;
}

/** PRD M: minimap with zones, racks, NPCs (job colors) and the player arrow. */
export function Minimap() {
  const open = useGameStore((s) => s.minimapOpen);
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (!open) return;
    const base = drawStatic();
    let raf = 0;
    let last = 0;
    const loop = (t: number) => {
      raf = requestAnimationFrame(loop);
      if (t - last < 100) return;
      last = t;
      const ctx = canvas.current?.getContext('2d');
      if (!ctx) return;
      ctx.drawImage(base, 0, 0);
      if (hasGameServices()) {
        for (const b of getGameServices().npcManager.brains) {
          ctx.fillStyle = JOB_META[b.profile.job].vest;
          ctx.beginPath();
          ctx.arc(px(b.pos.x), pz(b.pos.z), 3.4, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = '#ffffff';
          ctx.lineWidth = 1;
          ctx.stroke();
        }
      }
      const goal = useGameStore.getState().work?.target;
      if (goal) {
        const pulse = 5 + ((t / 120) % 6);
        ctx.strokeStyle = '#ff8a1f';
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.arc(px(goal.x), pz(goal.z), pulse, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillStyle = '#ff8a1f';
        ctx.beginPath();
        ctx.arc(px(goal.x), pz(goal.z), 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
      const x = px(playerRuntime.x);
      const y = pz(playerRuntime.z);
      const h = playerRuntime.heading;
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(-h);
      ctx.fillStyle = '#16a34a';
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(0, 8);
      ctx.lineTo(5.5, -5);
      ctx.lineTo(0, -2.5);
      ctx.lineTo(-5.5, -5);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [open]);

  if (!open) return null;
  return (
    <div className="panel minimap">
      <div className="row between small">
        <strong>미니맵</strong>
        <span className="muted">M 닫기</span>
      </div>
      <canvas ref={canvas} width={WIDTH} height={HEIGHT} />
    </div>
  );
}
