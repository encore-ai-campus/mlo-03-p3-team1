# [기능 B 소유] 데이터 분석용 집계 SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
# 다른 기능이 소유한 테이블은 읽기(SELECT)만 합니다. INSERT·UPDATE·DELETE는 분석 전용 테이블에만 수행합니다.
from datetime import date
from typing import Any

from sqlalchemy import Connection


def fetch_overview_metrics(
    conn: Connection,
    start_date: date,
    end_date: date,
    center_id: int | None = None,
) -> list[dict[str, Any]]:
    # TODO(기능 B): ERD와 지표 산식 확정 후 text() 집계 SQL로 구현한다.
    #   반환 형식: [{"key": ..., "label": ..., "value": ..., "unit": ...}, ...]
    return []
