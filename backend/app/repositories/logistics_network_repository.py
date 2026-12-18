# [기능 A 소유] 물류 네트워크(시설·운송 경로·차량) SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
# 소유 테이블(초안): facilities, facility_capabilities, transport_routes, route_points,
#                    vehicles, transport_trips, trip_stops, vehicle_location_events
# 커밋·롤백은 하지 않습니다. 트랜잭션은 서비스가 관리합니다.
# TODO(기능 A): ERD 확정 후 각 함수를 text() SQL과 바인드 매개변수로 구현한다. 지금은 빈 결과를 반환한다.
from typing import Any

from sqlalchemy import Connection


def count_overview(conn: Connection) -> dict[str, int]:
    return {"facility_count": 0, "vehicles_in_transit": 0, "delayed_count": 0}


def find_facilities(
    conn: Connection,
    facility_type: str | None = None,
    region: str | None = None,
    keyword: str | None = None,
    include_children: bool = False,
) -> list[dict[str, Any]]:
    # include_children=False이면 parent_facility_id가 있는 내부 창고는 전국 지도 마커에서 제외한다.
    return []


def find_facility_by_id(conn: Connection, facility_id: str) -> dict[str, Any] | None:
    return None


def find_facility_summary(conn: Connection, facility_id: str) -> dict[str, Any] | None:
    return None


def find_routes(
    conn: Connection,
    origin_facility_id: str | None = None,
    destination_facility_id: str | None = None,
) -> list[dict[str, Any]]:
    # 반환 행에 points(route_points 좌표 배열)를 포함한다.
    return []


def find_vehicles(conn: Connection, status: str | None = None) -> list[dict[str, Any]]:
    # vehicles와 최신 vehicle_location_events를 결합한다. 추후 Redis 최신 위치 조회로 바꿀 수 있다.
    return []
