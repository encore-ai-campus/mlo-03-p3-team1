import { config } from '../config';
import { StaticMerge } from '../game/core/StaticMerge';
import { ConveyorItems } from '../game/objects/Conveyor';
import { OpsMonitorWall } from './facilities/OpsMonitorWall';
import { PickingZone } from './picking/PickingZone';
import { DockTrucks } from './DockTrucks';
import { QueueLoads } from './QueueLoads';
import { StorageZone } from './storage/StorageZone';
import { ZoneProps } from './ZoneProps';

/** Every business zone of the warehouse (PRD §3.2, zones A–H + lobby). */
export function WarehouseZones() {
  return (
    <group>
      {/* Static props are merged into a few draw calls; instanced racks/cartons stay live inside. */}
      <StaticMerge>
        <ZoneProps zone="RECEIVING" />
        <ZoneProps zone="INSPECTION" />
        <StorageZone />
        <PickingZone />
        <ZoneProps zone="PACKING" />
        <ZoneProps zone="SHIPPING" />
        <ZoneProps zone="OFFICE" />
        <ZoneProps zone="REST" />
        <ZoneProps zone="LOBBY" />
        <OpsMonitorWall />
      </StaticMerge>
      {/* Dynamic: driven by the WMS state. */}
      <QueueLoads />
      {config.center && <DockTrucks />}
      <ConveyorItems />
    </group>
  );
}
