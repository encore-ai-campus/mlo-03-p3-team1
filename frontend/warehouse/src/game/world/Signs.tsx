import { useEffect, useMemo } from 'react';
import * as THREE from 'three';
import { canvasTexture, FONT_STACK, plateTexture, zoneSignTexture } from '../core/textures';
import { blockId } from '../kit/custom';
import { Kit } from '../kit/KitModel';
import { C } from '../kit/palette';
import { BOUNDS, DOCKS, EMPLOYEE_DOOR, MAIN_AISLE, ZONES } from './layoutData';
import { PICK_SHELVES, STORAGE_RACKS, type RackDef } from './racks';

/**
 * Signage. Korean zone / rack / dock names are canvas-text boards in kit-style blue frames (the kit
 * has no Korean lettering); every other sign is one of the kit's own sign models (참고/glb/signs).
 */

const PI = Math.PI;

/** Board with a text texture on its +z face (and optionally its back), framed like the kit's signs. */
function Board({ texture, position, rotationY = 0, size, doubleSided = true }: { texture: THREE.Texture; position: [number, number, number]; rotationY?: number; size: [number, number]; doubleSided?: boolean }) {
  const material = useMemo(() => new THREE.MeshBasicMaterial({ map: texture, toneMapped: false }), [texture]);
  useEffect(() => () => material.dispose(), [material]);
  return (
    <group position={position} rotation={[0, rotationY, 0]}>
      <mesh material={material} position={[0, 0, 0.026]}>
        <planeGeometry args={size} />
      </mesh>
      {doubleSided && (
        <mesh material={material} rotation={[0, PI, 0]} position={[0, 0, -0.026]}>
          <planeGeometry args={size} />
        </mesh>
      )}
      <Kit id={blockId(size[0] + 0.14, size[1] + 0.14, 0.05, C.frame)} cast={false} />
    </group>
  );
}

/** Hanging zone signs over the operations zones (facing the main aisle) and over the staff rooms. */
export function zoneSignSpots() {
  return ZONES.map((z) => {
    const operational = z.rect.maxZ <= MAIN_AISLE.minZ + 0.01;
    const cx = (z.rect.minX + z.rect.maxX) / 2;
    const width = Math.min(operational ? 6 : 5, z.rect.maxX - z.rect.minX - 1.5);
    return {
      zone: z,
      x: cx,
      y: operational ? 6.3 : 4.2,
      z: operational ? z.rect.maxZ - 0.3 : z.rect.minZ + 0.35,
      rotationY: operational ? 0 : PI,
      size: [width, width / 4] as [number, number],
    };
  });
}

function ZoneSigns() {
  const signs = useMemo(() => zoneSignSpots().map((s) => ({ ...s, texture: zoneSignTexture(s.zone.code, s.zone.name, s.zone.nameEn, s.zone.accent) })), []);
  useEffect(() => () => signs.forEach((s) => s.texture.dispose()), [signs]);
  return (
    <group>
      {signs.map((s) => {
        const top = s.y + s.size[1] / 2 + 0.07;
        const rod = 7.4 - top;
        return (
          <group key={s.zone.id}>
            <Board texture={s.texture} position={[s.x, s.y, s.z]} rotationY={s.rotationY} size={s.size} />
            {[-1, 1].map((side) => (
              <Kit key={side} id={blockId(0.04, rod, 0.04, C.dark)} position={[s.x + side * s.size[0] * 0.4, top + rod / 2, s.z]} cast={false} />
            ))}
          </group>
        );
      })}
    </group>
  );
}

function RackLabels({ racks, y, color }: { racks: RackDef[]; y: number; color: string }) {
  const textures = useMemo(() => racks.map((r) => plateTexture(r.id, color)), [racks, color]);
  useEffect(() => () => textures.forEach((t) => t.dispose()), [textures]);
  return (
    <group>
      {racks.map((r, i) => (
        <group key={r.id}>
          <Board texture={textures[i]} position={[r.x, y, r.z - r.length / 2 - 0.1]} rotationY={PI} size={[0.8, 0.4]} doubleSided={false} />
          <Board texture={textures[i]} position={[r.x, y, r.z + r.length / 2 + 0.1]} size={[0.8, 0.4]} doubleSided={false} />
        </group>
      ))}
    </group>
  );
}

const NUM = ['num1', 'num2', 'num3'];

function DockSigns() {
  const textures = useMemo(() => DOCKS.items.map((d) => plateTexture(d.id, d.side === 'west' ? '#1b5aa6' : '#bf4d3c', '#ffffff', d.side === 'west' ? '입고 도크' : '출고 도크')), []);
  useEffect(() => () => textures.forEach((t) => t.dispose()), [textures]);
  return (
    <group>
      {DOCKS.items.map((d, i) => {
        const sign = d.side === 'west' ? -1 : 1;
        const ry = -sign * (PI / 2);
        const wallX = sign * (BOUNDS.maxX - 0.02);
        const n = DOCKS.items.filter((o) => o.side === d.side).indexOf(d);
        return (
          <group key={d.id}>
            <Board texture={textures[i]} position={[wallX - sign * 0.03, DOCKS.doorHeight + 0.45, d.z]} rotationY={ry} size={[1.4, 0.7]} doubleSided={false} />
            {/* Big kit dock number beside the gate, and the kit's no-entry / caution signs. */}
            <Kit id={NUM[n % NUM.length]} position={[wallX, 2.4, d.z + 2.15]} rotationY={ry} scale={3} cast={false} />
            <Kit id={d.side === 'west' ? 'signWarn' : 'signNo'} position={[wallX, 1.3, d.z - 2.15]} rotationY={ry} cast={false} />
          </group>
        );
      })}
    </group>
  );
}

function EntranceSign() {
  const texture = useMemo(
    () =>
      canvasTexture({
        width: 1024,
        height: 256,
        background: '#1d3f73',
        draw: (ctx, w, h) => {
          ctx.fillStyle = '#f3dc12';
          ctx.fillRect(0, h - 16, w, 16);
          ctx.fillStyle = '#ffffff';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.font = `800 84px ${FONT_STACK}`;
          ctx.fillText('VIRTUAL WAREHOUSE', w / 2, 92);
          ctx.font = `600 46px ${FONT_STACK}`;
          ctx.fillStyle = '#dfe2e6';
          ctx.fillText('안전 제일 · 오늘도 무사고 출근을 환영합니다', w / 2, 182);
        },
      }),
    [],
  );
  useEffect(() => () => texture.dispose(), [texture]);
  return <Board texture={texture} position={[EMPLOYEE_DOOR.x - 6, 3.6, BOUNDS.maxZ - 0.05]} rotationY={PI} size={[4.8, 1.2]} doubleSided={false} />;
}

/** Kit wall signs: [model, x, y, z, facing] on the inner wall faces. */
const N = BOUNDS.minZ + 0.012;
const S = BOUNDS.maxZ - 0.012;
const W = BOUNDS.minX + 0.012;
const E = BOUNDS.maxX - 0.012;
const WALL_SIGNS: [string, number, number, number, number][] = [
  ['signRules', -23, 1.4, N, 0],
  ['signEmergency', -17, 1.4, N, 0],
  ['signWarn', -5.5, 3.4, N, 0],
  ['signPerson', 2.8, 3.6, N, 0],
  ['signHands', 8, 1.5, N, 0],
  ['signInfo', 14, 1.4, N, 0],
  ['signFire', 24, 1.6, N, 0],
  ['signPower', E, 1.7, 5.2, -PI / 2],
  ['signArrow', E, 2.4, 9, -PI / 2],
  ['signFire', W, 1.6, -26, PI / 2],
  ['signArrow', W, 2.4, 14.5, PI / 2],
  ['signExit', EMPLOYEE_DOOR.x, 2.45, S, PI],
  ['signEmergency', EMPLOYEE_DOOR.x - 2.2, 1.3, S, PI],
  ['signHands', 7.3, 1.4, S, PI],
  ['signNo', -10.4, 1.9, S, PI],
];

export function Signs() {
  return (
    <group>
      <ZoneSigns />
      <RackLabels racks={STORAGE_RACKS} y={2.0} color="#1b5aa6" />
      <RackLabels racks={PICK_SHELVES} y={2.15} color="#9a5a2f" />
      <DockSigns />
      <EntranceSign />
      {WALL_SIGNS.map(([id, x, y, z, ry], i) => (
        <Kit key={i} id={id} position={[x, y, z]} rotationY={ry} cast={false} />
      ))}
    </group>
  );
}
