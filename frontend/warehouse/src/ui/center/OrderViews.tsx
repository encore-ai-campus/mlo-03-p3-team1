import { useStore } from 'zustand';
import { getCenter, getLiveOrders } from '../../center';
import type { CenterOperations } from '../../center/CenterOperations';
import type { Shipment } from '../../center/ledgerApi';
import type { LiveOrders } from '../../center/liveOrders';
import { localWms } from '../../mock/localWms';

const WARNING = '이 센터의 실제 주문이 출고되고 재고가 줄어듭니다. 피킹을 시작하면 고객이 직접 취소할 수 없습니다.';

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

/** HUD card: starts and stops shipping real orders, and shows the one in progress. */
export function OrderCard() {
  const ops = getCenter();
  const orders = getLiveOrders();
  return ops && orders ? <Card ops={ops} orders={orders} /> : null;
}

function Card({ ops, orders }: { ops: CenterOperations; orders: LiveOrders }) {
  const { on, stopping, current, notice } = useStore(orders.store);
  useStore(ops.store); // renewed on every tick: the truck and the countdown follow
  return (
    <div className="panel panel-dark tasks-card order-card">
      <div className="row between">
        <strong>📦 실제 주문</strong>
        <span className={`badge ${on ? 'badge-live' : 'badge-muted'}`}>{on ? '처리 중' : '꺼짐'}</span>
      </div>
      {notice && (
        <div className="small warn-text" role="status">
          ⚠ {notice}
        </div>
      )}
      {on && (current ? <Progress shipment={current.shipment} orderNumber={current.orderNumber} /> : !ops.parcelTruckReady() && <div className="small">택배 트럭을 기다리고 있어요.</div>)}
      {on && (stopping ? <div className="small">이 주문까지만 처리하고 멈춰요.</div> : <Waiting orders={orders} />)}
      {!on && <div className="small muted">Esc로 커서를 풀고 누르세요. 누르기 전에는 주문을 처리하지 않아요.</div>}
      <button
        className="pda-button"
        type="button"
        onClick={(e) => {
          e.currentTarget.blur(); // the game's keys must not press it again
          if (on && !stopping) orders.stop();
          else if (on || window.confirm(WARNING)) orders.start();
        }}
      >
        {!on ? '실제 주문 처리 시작' : stopping ? '계속 처리' : '처리 중지'}
      </button>
    </div>
  );
}

function Progress({ shipment, orderNumber }: { shipment: Shipment; orderNumber: string | null }) {
  const onTruck = useStore(localWms, (s) => orderNumber !== null && s.orderStatus[orderNumber] === 'SHIPPED');
  const done = ['PICKED', 'PACKING'].includes(shipment.status) ? 1 : shipment.status === 'PACKED' ? 2 : 0;
  const kinds = new Set(shipment.items.map((i) => i.sku)).size;
  const units = shipment.items.reduce((sum, i) => sum + i.quantity, 0);
  return (
    <div className="center-row">
      <div>
        주문 {shipment.orderId} · 상품 {kinds}종 {units}개
      </div>
      <strong>{['피킹', '포장', '출고'].map((name, i) => `${name} ${i < done ? '✔' : i === done ? '●' : '○'}`).join(' → ')}</strong>
      {onTruck && <div className="small">출고 확정 중</div>}
    </div>
  );
}

function Waiting({ orders }: { orders: LiveOrders }) {
  const { current, waiting, nextAt } = useStore(orders.store);
  if (waiting === 0) return current ? null : <div className="small muted">기다리는 주문이 없어요.</div>;
  const left = nextAt === null ? null : nextAt - Date.now() / 1000;
  return (
    <div className="small muted">
      대기 {waiting}건{left !== null && ` · 다음 주문 ${left > 0 ? `${clock(left)} 후 시작` : '바로 시작 가능'}`}
    </div>
  );
}
