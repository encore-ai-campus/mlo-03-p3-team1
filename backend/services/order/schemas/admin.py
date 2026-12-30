# 전체 주문 조회 및 상태 관리 요청과 응답의 Pydantic 모델을 정의합니다.
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AdminOrderResponse(BaseModel):
    order_id: int
    user_id: int
    email: str
    created_at: datetime
    stage: int = Field(ge=0, le=3)
    amount: int
    recipient: str
    item_count: int
    fulfillment_center_id: str | None = None
    fulfillment_center_name: str | None = None
    claim_type: Literal["취소", "반품", "교환"] | None = None
    claim_status: Literal["신청", "완료", "거절"] | None = None
    # 출고 작업이 없는 주문은 비어 있다. 값이 있으면 단계를 직접 바꿀 수 없다.
    shipment_status: Literal["REQUESTED", "PICKING", "PICKED", "PACKING", "PACKED", "SHIPPED", "DELIVERED",
                             "CANCELED"] | None = None


class StageAdvanceRequest(BaseModel):
    # 관리자가 화면에서 확인한 현재 단계. 서버의 현재 단계와 다르면 변경하지 않는다.
    expected_stage: int = Field(ge=0, le=2)


class StageAdvanceResponse(BaseModel):
    order_id: int
    stage: int


class ClaimResolveRequest(BaseModel):
    # 반품·교환 신청을 완료(회수 확인) 또는 거절로 처리한다. 취소는 신청 즉시 완료된다.
    decision: Literal["완료", "거절"]


class ClaimResolveResponse(BaseModel):
    order_id: int
    claim_type: Literal["반품", "교환"]
    claim_status: Literal["완료", "거절"]
