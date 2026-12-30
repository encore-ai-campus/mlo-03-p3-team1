# 전체 주문 조회 및 상태 관리 업무 규칙과 트랜잭션을 관리합니다.
from sqlalchemy import Engine

from common import order_progress
from common.core.config import get_settings
from common.core.exceptions import ConflictException, NotFoundException

from ..repositories import order_repository as repository
from ..schemas.admin import AdminOrderResponse, ClaimResolveResponse, StageAdvanceResponse


class AdminOrderService:
    def __init__(self, engine: Engine):
        self._engine = engine

    def list_orders(self, stage: int | None, limit: int, offset: int,
                    claim_status: str | None = None) -> list[AdminOrderResponse]:
        with self._engine.begin() as conn:
            # 고객 화면과 같은 단계를 보도록 조회 전에 시간 경과분을 반영한다.
            order_progress.progress_by_elapsed_time(conn, get_settings().order_stage_interval_seconds)
            rows = repository.find_orders(conn, stage=stage, limit=limit, offset=offset,
                                          claim_status=claim_status)
        return [AdminOrderResponse.model_validate(row) for row in rows]

    def advance_stage(self, order_id: int, expected_stage: int) -> StageAdvanceResponse:
        with self._engine.begin() as conn:
            order_progress.progress_by_elapsed_time(conn, get_settings().order_stage_interval_seconds)
            state = repository.find_order_state(conn, order_id)
            if state is None:
                raise NotFoundException("주문을 찾을 수 없습니다.", "ORDER_NOT_FOUND")
            if state["claimed"]:
                raise ConflictException("취소·반품·교환 신청된 주문은 단계를 바꿀 수 없습니다.", "ORDER_CLAIMED")
            if state["has_shipment"]:
                raise ConflictException("출고 작업이 있는 주문은 피킹·포장·출고 작업으로만 단계가 바뀝니다.",
                                        "ORDER_HAS_SHIPMENT")
            if state["stage"] >= order_progress.FINAL_STAGE:
                raise ConflictException("이미 배송 완료된 주문입니다.", "ORDER_COMPLETED")
            if state["stage"] != expected_stage or not repository.advance_one_stage(conn, order_id, expected_stage):
                raise ConflictException("주문 단계가 이미 변경되었습니다. 새로고침해 주세요.", "STAGE_CHANGED")
        return StageAdvanceResponse(order_id=order_id, stage=expected_stage + 1)

    def resolve_claim(self, order_id: int, decision: str) -> ClaimResolveResponse:
        with self._engine.begin() as conn:
            claim = repository.find_claim(conn, order_id)
            if claim is None:
                raise NotFoundException("취소·반품·교환 신청이 없는 주문입니다.", "CLAIM_NOT_FOUND")
            if claim["claim_type"] == "취소":
                raise ConflictException("주문 취소는 신청 즉시 완료되어 처리할 수 없습니다.", "CLAIM_NOT_RESOLVABLE")
            if claim["status"] != "신청" or not repository.resolve_claim(conn, order_id, decision):
                raise ConflictException("이미 처리된 신청입니다. 새로고침해 주세요.", "CLAIM_ALREADY_RESOLVED")
            if claim["claim_type"] == "반품" and decision == "완료":
                # 회수 확인 후 재고를 되돌리고 모의 결제를 환불한다.
                # 교환 완료는 회수한 상품을 다시 넣고 같은 상품을 내보내므로 재고가 그대로다.
                repository.restore_stock(conn, order_id, "반품 복구")
                repository.refund_payment(conn, order_id)
        return ClaimResolveResponse(order_id=order_id, claim_type=claim["claim_type"], claim_status=decision)
