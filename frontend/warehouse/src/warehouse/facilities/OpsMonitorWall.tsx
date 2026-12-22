import { useFrame } from '@react-three/fiber';
import { useEffect, useMemo, useRef } from 'react';
import * as THREE from 'three';
import { NPC_STATE_LABEL } from '../../game/npc/types';
import { FONT_STACK, roundRect } from '../../game/core/textures';
import { blockId } from '../../game/kit/custom';
import { Kit } from '../../game/kit/KitModel';
import { C } from '../../game/kit/palette';
import { PROPS } from '../../game/world/layout';
import { localWms } from '../../mock/localWms';
import { useGameStore } from '../../state/gameStore';

const W = 1024;
const H = 384;

function draw(ctx: CanvasRenderingContext2D) {
  const wms = localWms.getState();
  const npcs = useGameStore.getState().npcs;
  ctx.fillStyle = '#0f1b2a';
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = '#e2e8f0';
  ctx.font = `800 34px ${FONT_STACK}`;
  ctx.fillText('VW-01 물류센터 실시간 현황', 32, 52);
  ctx.fillStyle = '#4ade80';
  ctx.font = `700 22px ${FONT_STACK}`;
  ctx.fillText(`● LIVE  ${new Date().toLocaleTimeString('ko-KR')}`, W - 250, 50);
  const kpis: [string, number, string][] = [
    ['입고 검수', wms.counters.receivedCartons, '#60a5fa'],
    ['적치 완료', wms.counters.putawayCartons, '#4ade80'],
    ['피킹 완료', wms.counters.pickedOrders, '#fbbf24'],
    ['포장 완료', wms.counters.packedOrders, '#c084fc'],
    ['출고 완료', wms.counters.shippedOrders, '#f87171'],
  ];
  kpis.forEach(([label, value, color], i) => {
    const x = 32 + i * 196;
    ctx.fillStyle = '#18293d';
    roundRect(ctx, x, 80, 180, 120, 14);
    ctx.fill();
    ctx.fillStyle = color;
    ctx.fillRect(x, 80, 180, 6);
    ctx.fillStyle = '#94a3b8';
    ctx.font = `600 22px ${FONT_STACK}`;
    ctx.fillText(label, x + 16, 118);
    ctx.fillStyle = '#ffffff';
    ctx.font = `800 54px ${FONT_STACK}`;
    ctx.fillText(String(value), x + 16, 180);
  });
  ctx.font = `600 20px ${FONT_STACK}`;
  npcs.slice(0, 6).forEach((n, i) => {
    const y = 240 + i * 24;
    ctx.fillStyle = '#cbd5e1';
    ctx.fillText(`${n.name}`, 40, y);
    ctx.fillStyle = n.state === 'ERROR' ? '#f87171' : n.state === 'RESTING' ? '#fbbf24' : '#4ade80';
    ctx.fillText(NPC_STATE_LABEL[n.state], 150, y);
    ctx.fillStyle = '#94a3b8';
    ctx.fillText((n.stepLabel ?? n.taskTitle ?? '-').slice(0, 40), 260, y);
  });
}

/** Big office screen with live KPIs (manager's view of the floor). */
export function OpsMonitorWall() {
  const prop = PROPS.find((p) => p.kind === 'monitorWall');
  const { canvas, texture } = useMemo(() => {
    const c = document.createElement('canvas');
    c.width = W;
    c.height = H;
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return { canvas: c, texture: t };
  }, []);
  useEffect(() => () => texture.dispose(), [texture]);
  const acc = useRef(10);
  useFrame((_, dt) => {
    acc.current += dt;
    if (acc.current < 2) return;
    acc.current = 0;
    draw(canvas.getContext('2d')!);
    texture.needsUpdate = true;
  });
  if (!prop) return null;
  const y = (prop.y ?? 0) + prop.h / 2;
  return (
    <group position={[prop.x, y, prop.z]} rotation={[0, prop.rot, 0]}>
      <Kit id={blockId(prop.w + 0.2, prop.h + 0.2, 0.12, C.black)} />
      <Kit id={blockId(1.2, 0.5, 0.08, C.dark)} position={[0, prop.h / 2 + 0.35, -0.02]} />
      <mesh position={[0, 0, 0.07]}>
        <planeGeometry args={[prop.w, prop.h]} />
        <meshBasicMaterial map={texture} toneMapped={false} />
      </mesh>
    </group>
  );
}
