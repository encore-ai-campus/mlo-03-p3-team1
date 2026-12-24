# 주문, 결제 및 배송 상태값을 정의합니다.
# 여러 기능 모듈이 함께 사용하는 열거형도 이곳에 정의합니다.
# 물류 네트워크(기능 A)와 데이터 분석(기능 B)은 서로를 import하지 않고 이 파일의 값만 공유합니다.
from enum import StrEnum


class FacilityType(StrEnum):
    # 2026-12-18 회의록 기준 거점 유형. 창고는 거점이 아니라 물류센터 내부 보관 구역으로 다룬다.
    CENTRAL_DC = "CENTRAL_DC"  # 중앙 물류센터: 대량 보관, 지역 센터·매장 공급, 온라인 출고
    REGIONAL_DC = "REGIONAL_DC"  # 지역 물류센터: 지역 재고 보관, 온라인 출고, 매장 보충
    HUB = "HUB"  # 택배 허브: 택배 분류 및 터미널로 재운송 (판매 가능 재고 없음)
    TERMINAL = "TERMINAL"  # 지역 배송 터미널: 지역별 고객 배송 출발지 (판매 가능 재고 없음)
    STORE = "STORE"  # 오프라인 매장: 판매 및 매장 재고


class AlertLevel(StrEnum):
    # 지도·분석 화면의 시설 상태 표시 (정상·주의·위험)
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class TransportType(StrEnum):
    STOCK_TRANSFER = "STOCK_TRANSFER"  # 시설 간 재고 이동
    STORE_REPLENISHMENT = "STORE_REPLENISHMENT"  # 매장 재고 조달
    CUSTOMER_DELIVERY = "CUSTOMER_DELIVERY"  # 고객 배송
