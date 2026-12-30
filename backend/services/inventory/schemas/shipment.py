# 출고 작업 조회·맡기·상태 변경과 스위치의 요청·응답 형식입니다. 시각은 모두 UTC입니다.
from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel

from .inventory import WarehouseId

Status = Literal["REQUESTED", "PICKING", "PICKED", "PACKING", "PACKED", "SHIPPED", "DELIVERED", "CANCELED"]
# 배송 완료는 창고 작업이 아니므로 자동 작업자만 기록한다.
WarehouseEvent = Literal["PICKING_STARTED", "PICKING_COMPLETED", "PACKING_STARTED", "PACKING_COMPLETED",
                         "SHIPPING_COMPLETED"]
# DB에는 시간대 없이 UTC로 저장한다. 화면이 현지 시각으로 오해하지 않게 시간대를 붙여 보낸다.
UtcTime = Annotated[datetime, AfterValidator(lambda value: value.replace(tzinfo=timezone.utc))]


class ShipmentItem(BaseModel):
    product_id: int
    product_name: str | None
    quantity: int
    lot_id: int | None
    lot_code: str | None
    expires_on: date | None


class Shipment(BaseModel):
    shipment_id: int
    order_id: int
    warehouse_id: str
    warehouse_name: str | None
    status: Status
    status_changed_at: UtcTime
    item_count: int
    total_quantity: int
    promised_ship_at: UtcTime
    created_at: UtcTime
    claimed_by: int | None
    claimed_until: UtcTime | None
    items: list[ShipmentItem]


class ClaimRequest(BaseModel):
    warehouse_id: WarehouseId


class EventRequest(BaseModel):
    event_type: WarehouseEvent


class EventResult(BaseModel):
    shipment_id: int
    status: Status
    changed: bool  # 이미 처리된 작업을 다시 보냈으면 false


class SwitchRequest(BaseModel):
    enabled: bool


class ShipmentSettings(BaseModel):
    enabled: bool
    updated_at: UtcTime | None
    updated_by: str | None
    worker_running: bool
    worker_seen_at: UtcTime | None
    minutes: dict[str, int]
