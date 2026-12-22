import * as THREE from 'three';

export const FONT_STACK = "'Pretendard', 'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', system-ui, sans-serif";

export interface SignSpec {
  width: number;
  height: number;
  background: string;
  draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void;
}

/** Canvas-drawn texture (system fonts → Korean text works offline, no font download needed). */
export function canvasTexture(spec: SignSpec): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = spec.width;
  canvas.height = spec.height;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = spec.background;
  ctx.fillRect(0, 0, spec.width, spec.height);
  spec.draw(ctx, spec.width, spec.height);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

export function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

/** Hanging zone banner: colored code badge + Korean / English zone name. */
export function zoneSignTexture(code: string, name: string, nameEn: string, accent: string): THREE.CanvasTexture {
  return canvasTexture({
    width: 1024,
    height: 256,
    background: '#ffffff',
    draw: (ctx, w, h) => {
      ctx.fillStyle = accent;
      ctx.fillRect(0, h - 18, w, 18);
      ctx.beginPath();
      ctx.arc(128, h / 2 - 8, 82, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#ffffff';
      ctx.font = `800 110px ${FONT_STACK}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(code, 128, h / 2 - 2);
      ctx.textAlign = 'left';
      ctx.fillStyle = '#1f2937';
      ctx.font = `800 96px ${FONT_STACK}`;
      ctx.fillText(name, 250, 100);
      ctx.fillStyle = accent;
      ctx.font = `700 52px ${FONT_STACK}`;
      ctx.fillText(nameEn.toUpperCase(), 254, 188);
    },
  });
}

export function plateTexture(text: string, background: string, color = '#ffffff', sub?: string): THREE.CanvasTexture {
  return canvasTexture({
    width: 256,
    height: 128,
    background,
    draw: (ctx, w, h) => {
      ctx.fillStyle = color;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.font = `800 ${sub ? 64 : 76}px ${FONT_STACK}`;
      ctx.fillText(text, w / 2, sub ? h / 2 - 14 : h / 2 + 2);
      if (sub) {
        ctx.font = `600 28px ${FONT_STACK}`;
        ctx.fillText(sub, w / 2, h - 22);
      }
    },
  });
}

/** Name tag above NPC heads: name + job pill. */
export function nameTagTexture(name: string, job: string, color: string): THREE.CanvasTexture {
  const tex = canvasTexture({
    width: 512,
    height: 128,
    background: 'rgba(0,0,0,0)',
    draw: (ctx, w, h) => {
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = 'rgba(17,24,39,0.78)';
      roundRect(ctx, 16, 14, w - 32, h - 28, 40);
      ctx.fill();
      ctx.fillStyle = color;
      roundRect(ctx, 34, 32, 150, h - 64, 30);
      ctx.fill();
      ctx.fillStyle = '#ffffff';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.font = `800 38px ${FONT_STACK}`;
      ctx.fillText(job, 109, h / 2 + 1);
      ctx.textAlign = 'left';
      ctx.font = `700 50px ${FONT_STACK}`;
      ctx.fillText(name, 206, h / 2 + 2);
    },
  });
  return tex;
}
