# 관리자 재고 입고·조정·이동 요청과 재고 이동 이력 응답 형식입니다.
from datetime import datetime
from uuid import UUID
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

WarehouseId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,32}$")]
ProductId = Annotated[int, Field(gt=0, le=2**63 - 1)]
# 한 번에 바꾸는 수량 한도. 잘못 입력한 큰 수가 원장에 들어가지 않게 막는다.
MAX_QUANTITY = 1_000_000


class InItem(BaseModel):
    product_id: ProductId
    quantity: Annotated[int, Field(ge=1, le=MAX_QUANTITY)]


class AdjustItem(BaseModel):
    product_id: ProductId
    # 실사 결과와 맞추는 증감 수량. 늘리면 양수, 줄이면 음수다.
    quantity: Annotated[int, Field(ge=-MAX_QUANTITY, le=MAX_QUANTITY)]

    @model_validator(mode="after")
    def nonzero(self):
        if self.quantity == 0:
            raise ValueError("조정 수량은 0일 수 없습니다.")
        return self


class ReceiptRequest(BaseModel):
    warehouse_id: WarehouseId
    items: Annotated[list[InItem], Field(min_length=1, max_length=100)]


class AdjustmentRequest(BaseModel):
    warehouse_id: WarehouseId
    items: Annotated[list[AdjustItem], Field(min_length=1, max_length=100)]


class TransferRequest(BaseModel):
    from_warehouse_id: WarehouseId
    to_warehouse_id: WarehouseId
    items: Annotated[list[InItem], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def different(self):
        if self.from_warehouse_id == self.to_warehouse_id:
            raise ValueError("보내는 거점과 받는 거점이 같습니다.")
        return self


class StockChange(BaseModel):
    warehouse_id: str
    product_id: int
    quantity: int
    stock: int


class StockChangeResult(BaseModel):
    reason: str
    changes: list[StockChange]


class Movement(BaseModel):
    movement_id: int
    created_at: datetime
    warehouse_id: str
    warehouse_name: str | None
    product_id: int
    product_name: str | None
    quantity: int
    reason: str
    order_id: int | None
    transfer_id: str | None = None


class LotOperationRequest(InItem):
    request_id: UUID
    action: Literal["receipt", "issue", "transfer"]
    warehouse_id: WarehouseId
    to_warehouse_id: WarehouseId | None = None

    @model_validator(mode="after")
    def validate_destination(self):
        if self.action == "transfer":
            if not self.to_warehouse_id or self.to_warehouse_id == self.warehouse_id:
                raise ValueError("출발지와 다른 도착지를 선택하세요.")
        elif self.to_warehouse_id is not None:
            raise ValueError("이동에만 도착지를 지정할 수 있습니다.")
        return self


class LotOperationLine(StockChange):
    movement_id: int
    lots: dict[int, int]


class LotOperationResult(BaseModel):
    request_id: UUID
    reason: str
    changes: list[LotOperationLine]
