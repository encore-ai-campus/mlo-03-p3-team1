# [기능 A 소유] Level 1. 전국 물류 네트워크 업무 규칙과 트랜잭션을 처리합니다.
# 데이터 분석(analytics) 모듈의 서비스·Repository를 import하지 않습니다.
from sqlalchemy import Engine

from ...core.exceptions import NotFoundException
from ...repositories import logistics_network_repository
from ...schemas.admin.logistics_network import CenterResponse


class LogisticsNetworkService:
    def __init__(self, engine: Engine):
        self._engine = engine

    def list_centers(self, region: str | None = None) -> list[CenterResponse]:
        with self._engine.begin() as conn:
            rows = logistics_network_repository.find_centers(conn, region=region)
        return [CenterResponse.model_validate(row) for row in rows]

    def get_center(self, center_id: int) -> CenterResponse:
        with self._engine.begin() as conn:
            row = logistics_network_repository.find_center_by_id(conn, center_id)
        if row is None:
            raise NotFoundException(f"물류센터를 찾을 수 없습니다. center_id={center_id}", code="CENTER_NOT_FOUND")
        return CenterResponse.model_validate(row)
