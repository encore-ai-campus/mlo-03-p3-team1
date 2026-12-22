import { useMemo } from 'react';
import { Kit } from '../kit/KitModel';
import type { Prop } from '../world/layout';

const MODULE = 2;

/**
 * Conveyor drawn with the kit's roller modules (2 m `conveyor`, 1 m `conveyorShort`, both running
 * along their local z), laid end to end along the prop's flow direction.
 */
export function ConveyorModel({ prop }: { prop: Prop }) {
  const alongX = Math.abs(prop.dir?.x ?? 0) > Math.abs(prop.dir?.z ?? 0);
  const length = alongX ? prop.w : prop.d;
  const pieces = useMemo(() => {
    const out: { id: string; at: number }[] = [];
    const full = Math.floor(length / MODULE);
    const rest = length - full * MODULE;
    let cursor = -length / 2;
    for (let i = 0; i < full; i += 1) {
      out.push({ id: 'conveyor', at: cursor + MODULE / 2 });
      cursor += MODULE;
    }
    if (rest > 0.25) out.push({ id: 'conveyorShort', at: length / 2 - 0.5 });
    return out;
  }, [length]);
  return (
    <group position={[prop.x, prop.y ?? 0, prop.z]} rotation-y={alongX ? Math.PI / 2 : 0}>
      {pieces.map((p, i) => (
        <Kit key={i} id={p.id} position={[0, 0, p.at]} />
      ))}
    </group>
  );
}
