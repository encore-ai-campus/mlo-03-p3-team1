# 전체 주문 조회 및 상태 관리 업무 규칙과 트랜잭션을 관리합니다.
from sqlalchemy import Engine

from ...core.config import get_settings
from ...core.exceptions import ConflictException, NotFoundException
from ...repositories import order_repository as repository
from ...schemas.admin.order import AdminOrderResponse, StageAdvanceResponse


class AdminOrderService:
    def __init__(self, engine: Engine):
        self._engine = engine

    def list_orders(self, stage: int | None, limit: int, offset: int) -> list[AdminOrderResponse]:
        with self._engine.begin() as conn:
            # 고객 화면과 같은 단계를 보도록 조회 전에 시간 경과분을 반영한다.
            repository.progress_by_elapsed_time(conn, get_settings().order_stage_interval_seconds)
            rows = repository.find_orders(conn, stage=stage, limit=limit, offset=offset)
        return [AdminOrderResponse.model_validate(row) for row in rows]

    def advance_stage(self, order_id: int, expected_stage: int) -> StageAdvanceResponse:
        with self._engine.begin() as conn:
            repository.progress_by_elapsed_time(conn, get_settings().order_stage_interval_seconds)
            state = repository.find_order_state(conn, order_id)
            if state is None:
                raise NotFoundException("주문을 찾을 수 없습니다.", "ORDER_NOT_FOUND")
            if state["claimed"]:
                raise ConflictException("취소·반품·교환 신청된 주문은 단계를 바꿀 수 없습니다.", "ORDER_CLAIMED")
            if state["stage"] >= repository.FINAL_STAGE:
                raise ConflictException("이미 배송 완료된 주문입니다.", "ORDER_COMPLETED")
            if state["stage"] != expected_stage or not repository.advance_one_stage(conn, order_id, expected_stage):
                raise ConflictException("주문 단계가 이미 변경되었습니다. 새로고침해 주세요.", "STAGE_CHANGED")
        return StageAdvanceResponse(order_id=order_id, stage=expected_stage + 1)
