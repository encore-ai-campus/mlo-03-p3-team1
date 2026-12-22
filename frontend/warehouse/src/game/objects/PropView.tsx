import type { ReactNode } from 'react';
import { KitAt, Kit } from '../kit/KitModel';
import { PICK_CART } from '../kit/custom';
import type { Prop } from '../world/layout';
import { ConveyorModel } from './ConveyorModel';

/** Loads (kit pallet loads, pallet included) shown on the inbound / waiting pallets, picked per pallet. */
const PALLET_LOADS = ['cartonsStrapped', 'cartons', 'cartonsBig', 'cartonsWhite', 'cartonsFood', 'cartonsBand'];
const PALLET_H = 0.17;

function hash(text: string): number {
  let h = 0;
  for (let i = 0; i < text.length; i += 1) h = (h * 31 + text.charCodeAt(i)) >>> 0;
  return h;
}

/** Prop-local frame: origin at the footprint center (on the prop's base height), turned by prop.rot. */
function Local({ prop, children }: { prop: Prop; children: ReactNode }) {
  return (
    <group position={[prop.x, prop.y ?? 0, prop.z]} rotation-y={prop.rot}>
      {children}
    </group>
  );
}

/** Kit pallets are 1.5 m along their local x: turn them when the footprint is longer along z. */
const palletRot = (prop: Prop) => prop.rot + (prop.d > prop.w ? Math.PI / 2 : 0);

const SAME_ID: Partial<Record<Prop['kind'], string>> = {
  desk: 'desk',
  managerDesk: 'managerDesk',
  meetingTable: 'meetingTable',
  restTable: 'restTable',
  sofa: 'sofa',
  coffeeTable: 'coffeeTable',
  locker: 'locker',
  bench: 'bench',
  plant: 'plant',
  printer: 'printer',
  waterCooler: 'waterCooler',
  toteRack: 'toteRack',
  boxShelf: 'boxShelf',
};

/** Every static prop of the layout, drawn with the low-poly kit (or kit-style models from custom.ts). */
export function PropView({ prop }: { prop: Prop }) {
  const y = prop.y ?? 0;
  const same = SAME_ID[prop.kind];
  if (same) {
    return (
      <Local prop={prop}>
        <Kit id={same} />
      </Local>
    );
  }
  switch (prop.kind) {
    case 'kit':
      return <KitAt id={prop.asset!} x={prop.x} z={prop.z} y={y} rot={prop.rot} />;
    case 'truck':
      return <KitAt id={prop.variant === 'inbound' ? 'truckOpen' : 'truck'} x={prop.x} z={prop.z} y={y} rot={prop.rot} />;
    case 'forklift':
      return <KitAt id="forklift" x={prop.x} z={prop.z} y={y} rot={prop.rot} />;
    case 'palletJack':
      return <KitAt id="palletJack" x={prop.x} z={prop.z} y={y} rot={prop.rot} />;
    case 'pallet': {
      const id = prop.loaded ? PALLET_LOADS[hash(prop.variant ?? prop.id) % PALLET_LOADS.length] : 'pallet';
      return <KitAt id={id} x={prop.x} z={prop.z} y={y} rot={palletRot(prop)} />;
    }
    case 'palletStack': {
      const n = Math.max(1, Math.round(prop.h / PALLET_H));
      return (
        <group>
          {Array.from({ length: n }, (_, i) => (
            <KitAt key={i} id="pallet" x={prop.x} z={prop.z} y={y + i * PALLET_H} rot={palletRot(prop) + (i % 2 ? 0.04 : -0.03)} />
          ))}
        </group>
      );
    }
    case 'conveyor':
      return <ConveyorModel prop={prop} />;
    case 'workTable':
      return (
        <Local prop={prop}>
          <Kit id={prop.variant === 'inspection' ? 'inspectionTable' : prop.variant === 'shipping' ? 'shippingDesk' : 'workTable'} />
          {prop.variant === 'inspection' && <Kit id="cartonFood" position={[-0.2, 0.9, 0.12]} rotationY={0.3} scale={0.9} />}
          {prop.variant === 'receiving' || !prop.variant ? <Kit id="cartonOpen" position={[0.25, 0.9, -0.05]} rotationY={0.2} scale={0.7} /> : null}
          {prop.variant === 'shipping' && <Kit id="cartonLong" position={[0.1, 0.9, 0.12]} rotationY={0.08} scale={0.7} />}
        </Local>
      );
    case 'packingTable':
      return (
        <Local prop={prop}>
          <Kit id="packingTable" />
          <Kit id="cartonOpen" position={[-0.65, 0.9, 0.05]} rotationY={0.1} scale={0.75} />
          <Kit id="packSmall" position={[0.95, 0.9, 0.2]} rotationY={0.5} />
          <Kit id="packSmall" position={[0.98, 0.98, 0.18]} rotationY={-0.3} />
        </Local>
      );
    case 'pickCart':
      return (
        <Local prop={prop}>
          <Kit id="pickCart" />
          {PICK_CART.decks.map((deck) => (
            <Kit key={deck} id="binGreen" position={[0, deck + 0.015, 0.05]} rotationY={Math.PI / 2} scale={0.45} />
          ))}
        </Local>
      );
    case 'chair':
      return (
        <Local prop={prop}>
          <Kit id={prop.variant === 'office' ? 'officeChair' : 'restChair'} />
        </Local>
      );
    case 'vending':
      return (
        <Local prop={prop}>
          <Kit id={prop.variant === 'snack' ? 'vendingSnack' : 'vendingDrink'} />
        </Local>
      );
    case 'timeClock':
      return (
        <Local prop={prop}>
          <Kit id="controlPanel" />
        </Local>
      );
    case 'gearRack':
      return (
        <Local prop={prop}>
          <Kit id="gearRack" />
          {[-0.6, 0, 0.6].map((x) => (
            <Kit key={x} id="helmet" position={[x, 1.47, -0.02]} rotationY={0.2 * x} scale={0.55} />
          ))}
        </Local>
      );
    case 'noticeBoard':
      return (
        <Local prop={prop}>
          <Kit id="noticeBoard" />
          <Kit id="signNotice" position={[-0.65, 0.78, 0.03]} />
          <Kit id="signPaper" position={[0.4, 0.82, 0.03]} rotationZ={0.04} />
          <Kit id="signPicture" position={[-0.55, 0.3, 0.03]} rotationZ={-0.03} />
          <Kit id="signRules" position={[0.85, 0.42, 0.03]} scale={0.7} />
        </Local>
      );
    case 'monitorWall':
      return null; // drawn live by OpsMonitorWall
    case 'containerOffice':
      return (
        <Local prop={prop}>
          <Kit id="container" />
          <Kit id="containerOffice" position={[0, 2.63, 0]} />
        </Local>
      );
    default:
      return null;
  }
}
