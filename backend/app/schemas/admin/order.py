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
    claim_type: Literal["취소", "반품", "교환"] | None = None


class StageAdvanceRequest(BaseModel):
    # 관리자가 화면에서 확인한 현재 단계. 서버의 현재 단계와 다르면 변경하지 않는다.
    expected_stage: int = Field(ge=0, le=2)


class StageAdvanceResponse(BaseModel):
    order_id: int
    stage: int
