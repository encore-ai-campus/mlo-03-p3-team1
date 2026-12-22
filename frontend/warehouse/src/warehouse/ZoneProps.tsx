import { useMemo } from 'react';
import { config } from '../config';
import type { ZoneId } from '../domain/types';
import { PropView } from '../game/objects/PropView';
import { PROPS, type Prop } from '../game/world/layout';

/** Connected mode: DockTrucks draws the trucks and the boxes on the inbound pallets; their way out stays clear. */
function connectedScenery(props: Prop[]): Prop[] {
  return props.filter((p) => p.kind !== 'truck' && !p.id.startsWith('yard-jersey')).map((p) => (p.id.startsWith('inbound-pallet-') ? { ...p, loaded: false } : p));
}

/** All static props of one zone (layout.ts is the single source of placement). */
export function ZoneProps({ zone }: { zone: ZoneId }) {
  const props = useMemo(() => {
    const own = PROPS.filter((p) => p.zone === zone);
    return config.center ? connectedScenery(own) : own;
  }, [zone]);
  return (
    <group>
      {props.map((p) => (
        <PropView key={p.id} prop={p} />
      ))}
    </group>
  );
}
