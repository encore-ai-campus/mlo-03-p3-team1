/**
 * Stand-in for the shipment API with the rules of backend/common/shipment/workflow.py.
 * Used by the tests and by tools/fake_api.mjs; the app never imports it.
 */
import { LedgerError, type Shipment, type ShipmentApi, type ShipmentEvent, type ShipmentItem, type ShipmentSettings, type ShipmentStatus } from './ledgerApi';

const CLAIM_SECONDS = 120;
const FLOW: ShipmentStatus[] = ['REQUESTED', 'PICKING', 'PICKED', 'PACKING', 'PACKED', 'SHIPPED', 'DELIVERED'];
const TARGET: Record<ShipmentEvent, ShipmentStatus> = {
  PICKING_STARTED: 'PICKING',
  PICKING_COMPLETED: 'PICKED',
  PACKING_STARTED: 'PACKING',
  PACKING_COMPLETED: 'PACKED',
  SHIPPING_COMPLETED: 'SHIPPED',
};

interface Row extends Shipment {
  claimedUntil: number;
}

export class FakeShipments implements ShipmentApi {
  /** Every request that arrived: 'list', 'claim', 'settings' or the event. */
  readonly calls: string[] = [];
  /** Steps that really changed something. */
  readonly recorded: ShipmentEvent[] = [];
  /** Throw here: the request never reached the server. */
  before: (call: string) => void = () => {};
  /** Throw here: the change was made but its answer got lost. */
  after: (call: string) => void = () => {};
  settings: ShipmentSettings;
  private readonly rows: Row[] = [];

  constructor(
    private readonly now: () => number,
    waitMinutes = 10,
  ) {
    this.settings = { enabled: true, workerRunning: true, waitMinutes };
  }

  add(orderId: number, items: ShipmentItem[], status: ShipmentStatus = 'REQUESTED'): Shipment {
    const row: Row = { id: this.rows.length + 1, orderId, status, statusChangedAt: this.now(), items, claimedUntil: 0 };
    this.rows.push(row);
    return view(row);
  }

  status(id: number): ShipmentStatus {
    return this.row(id).status;
  }

  cancel(id: number): void {
    this.row(id).status = 'CANCELED';
  }

  /** Ends the time the order is held. */
  expire(id: number): void {
    this.row(id).claimedUntil = 0;
  }

  shipments(_centerId: string): Promise<Shipment[]> {
    return this.answer('list', () => this.rows.filter((r) => FLOW.indexOf(r.status) >= 0 && FLOW.indexOf(r.status) < FLOW.indexOf('SHIPPED')).map(view));
  }

  claimShipment(_centerId: string): Promise<Shipment | null> {
    return this.answer('claim', () => {
      const now = this.now();
      const open = this.rows.filter((r) => r.status !== 'CANCELED' && FLOW.indexOf(r.status) < FLOW.indexOf('SHIPPED'));
      const row =
        open.find((r) => r.claimedUntil > now) ??
        // A step that is running belongs to the automatic worker once the claim is over.
        open.find((r) => r.status === 'PICKED' || r.status === 'PACKED' || (r.status === 'REQUESTED' && r.statusChangedAt + this.settings.waitMinutes * 60 <= now));
      if (!row) return null;
      row.claimedUntil = now + CLAIM_SECONDS;
      return view(row);
    });
  }

  recordShipment(id: number, event: ShipmentEvent): Promise<{ status: ShipmentStatus; changed: boolean }> {
    return this.answer(event, () => {
      const row = this.row(id);
      if (row.status === 'CANCELED') throw new LedgerError('취소된 출고 작업입니다.', false, 'SHIPMENT_CANCELED');
      const [current, target] = [FLOW.indexOf(row.status), FLOW.indexOf(TARGET[event])];
      if (current >= target) return { status: row.status, changed: false };
      if (current !== target - 1) throw new LedgerError('앞 단계의 작업을 먼저 끝내야 합니다.', false, 'SHIPMENT_STEP_INVALID');
      if (row.claimedUntil <= this.now()) throw new LedgerError('맡은 시간이 지났거나 맡지 않은 출고 작업입니다. 다시 맡아 주세요.', false, 'SHIPMENT_NOT_CLAIMED');
      row.status = TARGET[event];
      row.statusChangedAt = this.now();
      row.claimedUntil = row.status === 'SHIPPED' ? 0 : this.now() + CLAIM_SECONDS;
      this.recorded.push(event);
      return { status: row.status, changed: true };
    });
  }

  shipmentSettings(): Promise<ShipmentSettings> {
    return this.answer('settings', () => ({ ...this.settings }));
  }

  private row(id: number): Row {
    const row = this.rows.find((r) => r.id === id);
    if (!row) throw new LedgerError('출고 작업을 찾을 수 없습니다.', false, 'SHIPMENT_NOT_FOUND');
    return row;
  }

  private async answer<T>(call: string, act: () => T): Promise<T> {
    this.calls.push(call);
    this.before(call);
    const result = act();
    this.after(call);
    return result;
  }
}

const view = ({ id, orderId, status, statusChangedAt, items }: Row): Shipment => ({ id, orderId, status, statusChangedAt, items });
