# [기능 A 소유] 물류 네트워크(센터·권역·노선) SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
# 커밋·롤백은 하지 않습니다. 트랜잭션은 서비스가 관리합니다.
from typing import Any

from sqlalchemy import Connection


def find_centers(conn: Connection, region: str | None = None) -> list[dict[str, Any]]:
    # TODO(기능 A): ERD 확정 후 text() SQL과 바인드 매개변수로 구현한다.
    #   예) conn.execute(text("SELECT ... WHERE (:region IS NULL OR region = :region)"), {"region": region})
    #       .mappings().all()
    return []


def find_center_by_id(conn: Connection, center_id: int) -> dict[str, Any] | None:
    # TODO(기능 A): ERD 확정 후 구현한다.
    return None
