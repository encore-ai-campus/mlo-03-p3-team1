# 주문, 결제 및 배송 상태값을 정의합니다.
# 여러 기능 모듈이 함께 사용하는 열거형도 이곳에 정의합니다.
# 물류 네트워크(기능 A)와 데이터 분석(기능 B)은 서로를 import하지 않고 이 파일의 값만 공유합니다.
from enum import StrEnum


class FacilityType(StrEnum):
    WAREHOUSE = "WAREHOUSE"  # 창고: 상품 보관, 재고 관리
    DISTRIBUTION_CENTER = "DISTRIBUTION_CENTER"  # 물류센터: 입고·주문 처리·포장·출고
    HUB = "HUB"  # 허브: 물품 분류 및 재운송 (판매 가능 재고 없음)
    TERMINAL = "TERMINAL"  # 배송 터미널: 지역별 고객 배송 출발지 (판매 가능 재고 없음)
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
