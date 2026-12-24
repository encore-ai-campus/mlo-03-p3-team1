# 백엔드 기능 모듈 분리 가이드 (물류 네트워크 · 데이터 분석)

> 작성일: 2026-12-18
> 대상: Level 1. 전국 물류 네트워크(개발자 A), Level 4. 데이터 분석(개발자 B)
> 기준: 지도 기반 K-뷰티 통합 물류 관제 및 디지털 트윈 플랫폼 방향 논의 (2026-12-18)

| 기능 | 화면 목적 |
| --- | --- |
| Level 1. 전국 물류 네트워크 | 지도에서 물류 거점, 재고 상태, 운송 경로, 이동 중인 차량 확인 |
| Level 4. 데이터 분석 | 물류센터별 생산성, 배송 지연, 재고 조달 효율, 수요 예측, 이상 상황 분석 |

두 기능은 하나의 FastAPI 앱(`backend/app/main.py`)에서 함께 동작합니다. 2026-12-24 서비스별 폴더 분리로 기능 A는 `services/inventory`, 기능 B는 `services/analytics`에 있습니다([설계](superpowers/specs/2026-12-24-backend-service-split-design.md)). 아래 경로는 `backend/` 기준입니다.
서로의 작업에 영향을 주지 않도록 **파일 소유권**, **import 경계**, **공통 계약**을 정합니다.

## 1. 파일 소유권

| 계층 | 기능 A: 물류 네트워크 | 기능 B: 데이터 분석 |
| --- | --- | --- |
| API | `services/inventory/api/logistics_network.py` | `services/analytics/api/admin.py` |
| 스키마 | `services/inventory/schemas/logistics_network.py` | `services/analytics/schemas/admin.py` |
| 서비스 | `services/inventory/services/logistics_network_service.py` | `services/analytics/services/analytics_service.py`, `analytics_calculator.py` |
| Repository | `services/inventory/repositories/logistics_network_repository.py` | `services/analytics/repositories/analytics_repository.py` |
| SQL (테이블 초안) | `backend/sql/modules/logistics_network.sql` | `backend/sql/modules/analytics.sql` |
| 테스트 | `services/inventory/tests/test_logistics_network.py` | `services/analytics/tests/test_analytics*.py` |
| API 경로 | `/api/v1/admin/logistics-network/*` | `/api/v1/admin/analytics/*` |

- 각 개발자는 **자기 소유 파일만** 수정합니다. 엔드포인트 추가도 소유 파일 안에서만 합니다.
- 파일이 커지면 같은 이름의 패키지(예: `services/inventory/services/logistics_network/`)로 나눠도 됩니다. 이때 경계 테스트의 파일 목록도 함께 수정합니다.

## 2. 공통 계층 (함께 소유)

아래 파일은 두 기능이 함께 사용합니다. 수정할 때는 PR에서 **두 개발자 모두의 리뷰**를 받습니다.

| 파일 | 역할 |
| --- | --- |
| `common/app_factory.py`, `app/main.py` | 앱 생성, 예외 처리기·라우터 등록 (각 기능의 API는 자기 서비스의 `router.py`에서 등록) |
| `common/enums.py` | 공유 값: `FacilityType`(CENTRAL_DC, REGIONAL_DC, HUB, TERMINAL, STORE — 2026-12-18 회의록 기준), `AlertLevel`(NORMAL, WARNING, CRITICAL), `TransportType` |
| `common/core/config.py` | 환경변수 설정 (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`) |
| `common/core/exceptions.py` | `AppException`, `InvalidRequestException`(400), `NotFoundException`(404), `ConflictException`(409) |
| `common/response.py` | 공통 성공 응답 `ApiResponse`, `ok()` |
| `common/database/connection.py`, `dependencies.py` | MariaDB 엔진(지연 생성), `get_db_engine` 의존성 |
| `backend/conftest.py` | `client`, `fake_engine` 픽스처 |

## 3. import 경계

- 기능 A 파일은 기능 B 파일을 import하지 않습니다. 반대도 같습니다.
- 두 기능은 **공통 계층**(`common`)과 **DB 테이블**로만 연결됩니다.
- `backend/tests/test_module_boundaries.py`가 이 규칙을 검사합니다. 위반하면 테스트가 실패합니다.

### 데이터 분석이 물류 네트워크 데이터를 쓰는 방법

- 두 기능을 잇는 키는 **`facility_id`(문자열, 예: `DC-001`)** 입니다. 데이터 분석은 물류 네트워크의 스키마 클래스를 가져다 쓰지 않고 이 값으로만 시설을 참조합니다.
- 시설 유형처럼 두 기능이 같은 값을 써야 하면 `common/enums.py`에 둡니다.
- 데이터 분석은 물류 네트워크의 서비스를 호출하지 않습니다. 데이터는 다음 중 하나로 읽습니다.
  1. **분석 전용 집계 테이블**(Spark Batch Gold 결과 등, 기능 B 소유)을 조회한다. (권장)
  2. 기능 A 소유 테이블을 `analytics_repository.py`에서 **읽기 전용(SELECT)** 으로 조회한다.
- 기능 A가 테이블 구조(컬럼명 등)를 바꾸면 기능 B의 집계 SQL이 깨질 수 있습니다. 테이블을 바꾸는 PR에는 기능 B 개발자를 반드시 리뷰어로 지정합니다.

### 테이블 소유권 (초안, ERD 확정 전)

| 소유 | 테이블 |
| --- | --- |
| 기능 A | `facilities`, `facility_capabilities`, `transport_routes`, `route_points`, `vehicles`, `transport_trips`, `trip_stops`, `vehicle_location_events` |
| 기능 B | `analytics_facility_daily`, `analytics_delivery_daily`, `analytics_replenishment_daily`, `analytics_demand_daily` (분석 전용 일별 집계) |
| 기타 (기존 판매·WMS) | `products`, `skus`, `product_lots`, `inventory`, `orders`, `shipments`, `stock_transfers` 등 |

## 4. 계층 규칙 (`backend/AGENTS.md`와 동일)

```
API(라우터) → 서비스 → Repository → MariaDB
```

- **API**: 요청 검증과 응답 변환만 합니다. 서비스는 `Depends(get_xxx_service)`로 주입받습니다.
- **서비스**: 업무 규칙을 검사하고 `engine.begin()`으로 트랜잭션을 엽니다. 같은 연결을 Repository에 넘깁니다.
- **Repository**: ORM 없이 `text()`와 바인드 매개변수로 SQL을 실행합니다. 커밋·롤백은 하지 않습니다.
- 오류는 `HTTPException` 대신 `AppException` 계열을 발생시킵니다.

### 응답 형식

```json
// 성공
{ "success": true, "data": { ... }, "message": null }
// 실패
{ "success": false, "error": { "code": "CENTER_NOT_FOUND", "message": "..." } }
```

## 5. 현재 제공 엔드포인트 (골격)

### 기능 A: `/api/v1/admin/logistics-network`

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/overview` | 지도 상단 요약 (물류 거점 수, 운행 중 차량, 처리 지연) |
| GET | `/facilities?facility_type=&region=&keyword=` | 지도 마커 목록 (창고는 거점이 아니라 센터 내부 보관 구역이므로 포함되지 않음) |
| GET | `/facilities/{facility_id}` | 시설 상세 (없으면 404). `has_detail_view`는 중앙·지역 물류센터만 `true` |
| GET | `/facilities/{facility_id}/summary` | 시설 선택 패널 (보유 재고, 오늘 입고·출고) |
| GET | `/routes?origin_facility_id=&destination_facility_id=` | 운송 경로와 좌표 배열 (출발=도착이면 400) |
| GET | `/vehicles?status=` | 차량 목록과 최신 위치 |

### 기능 B: `/api/v1/admin/analytics`

공통 조회 조건: `start_date`, `end_date`(필수), `facility_id`, `facility_type`, `region`.
기간이 거꾸로면 400(`INVALID_PERIOD`), 366일 이상이면 400(`PERIOD_TOO_LONG`).

| 메서드 | 경로 | 설명 | 산식 |
| --- | --- | --- | --- |
| GET | `/summary` | 화면 상단 지표 4개(처리 생산성, 배송 지연율, 재고 보충률, 다음 날 예상 수요)와 이상 징후 위험·주의 건수 | 조회 조건 전체를 먼저 합산한 뒤 비율 계산(거점별 비율의 평균 아님). 예상 수요는 `end_date` 기준 최근 14일 실적의 7일 이동평균을 거점별로 구해 합산. 데이터가 없으면 `null` |
| GET | `/facility-comparison` | 거점별 비교 표 (유형 순: 중앙센터 → 지역센터 → 허브 → 터미널 → 매장) | 거점별 처리량·생산성·지연율, 매장은 보충률·평균 리드타임, 다음 날 예상 수요, 이상 징후 건수. 해당 지표가 없는 거점은 `null`. 거점 이름은 물류 네트워크 API의 `facility_id`로 매칭 |
| GET | `/facility-productivity` | 물류센터별 생산성 (시간당 출고량 높은 순) | 시간당 출고량 = 출고량 ÷ 작업 인시, 평균 처리 시간 = 총 처리 분 ÷ 처리 주문 |
| GET | `/delivery-delays` | 배송 지연 (지연율 높은 순) | 지연율 = 지연 건수 ÷ 전체 건수, 평균 지연 = 총 지연 분 ÷ 지연 건수 |
| GET | `/replenishment-efficiency` | 매장 재고 조달 효율 (충족률 낮은 순). `facility_id`는 매장 또는 공급 센터와 일치 | 충족률 = 충족 수량 ÷ 요청 수량, 평균 리드타임 = 총 리드타임 ÷ 완료 건수 |
| GET | `/demand-forecast?horizon_days=&sku_id=` | 시설별 일자 실제 수요 + 예측 수요 | `start_date~end_date`(최대 90일)는 과거 실적, `end_date` 다음 날부터 `horizon_days`(1~30, 기본 7)일 예측. 최근 7일 이동평균 |
| GET | `/anomalies` | 이상 상황 (심각도·최신순) | 아래 기준 |

이상 감지 기준 (`services/analytics/services/analytics_calculator.py` 상수, 팀 합의 후 조정):

| 유형 | 기준 | 심각도 |
| --- | --- | --- |
| `THROUGHPUT_SPIKE` / `THROUGHPUT_DROP` | 일 출고량을 직전 7일과 비교한 z 점수 | \|z\| ≥ 2.5 WARNING, ≥ 3.5 CRITICAL |
| `DELIVERY_DELAY` | 일 배송 10건 이상인 거점의 지연율 | ≥ 20% WARNING, ≥ 40% CRITICAL |
| `STOCKOUT` | 매장 일 결품 건수 | 1건 이상 WARNING, 5건 이상 CRITICAL |

데이터 출처: 분석 전용 일별 집계 테이블(`backend/sql/modules/analytics.sql` 초안,
`analytics_facility_daily`, `analytics_delivery_daily`, `analytics_replenishment_daily`, `analytics_demand_daily`).
기능 A 테이블을 조인하지 않도록 `facility_type`, `region`을 집계 테이블에 함께 저장합니다.
집계 테이블 적재(원본 → 일별 집계)는 원본 ERD 확정 후 배치로 구현하고, 확장 시 Spark Batch Gold 결과로 대체합니다.
테이블 초안은 **승인 전 운영 DB에 적용하지 않으며**, 테스트에서는 SQLite 메모리 DB에 실행해 SQL을 검증합니다.

#### 분석 더미 데이터 생성 (`backend/scripts/seed_analytics.py`)

회의록 기준 거점 9곳(중앙 센터 1, 지역 센터 3, 허브 1, 터미널 1, 매장 3)과 SKU 10개로 일별 집계 데이터를 만듭니다.
거점 ID는 프론트 시뮬레이션 데이터와 같습니다(`DC-01` 등). 요일 패턴(물류 주말 감소, 매장 주말 증가), 완만한 증가 추세, 무작위 변동을 넣고,
이상 감지 확인용 데이터(대구 센터 출고량 급증, 원주 센터 배송 지연 집중, 강남 매장 결품)를 기본으로 포함합니다.

```sh
cd backend
python -m scripts.seed_analytics                              # 생성 요약만 출력 (DB 변경 없음)
python -m scripts.seed_analytics --output analytics_seed.sql  # INSERT SQL 파일 생성 (기간 내 DELETE 후 INSERT, 재실행 가능)
python -m scripts.seed_analytics --apply                      # backend/.env의 DB에 적재
python -m scripts.seed_analytics --days 30 --end-date 2026-12-18 --seed 7 --no-anomalies
```

- 같은 `--seed`와 기간이면 항상 같은 데이터가 나옵니다.
- `--apply`는 분석 테이블이 없으면 중단합니다. 스크립트는 테이블을 만들지 않습니다(테이블 생성은 승인 후).

기능 A Repository는 ERD 확정 전이라 SQL 없이 빈 결과를 반환합니다(`TODO` 표시).
응답 필드는 초안이며 프론트 관리자 화면(`frontend/admin/src/`)의 시뮬레이션 데이터 구조를 참고했습니다. 지표 산식과 ERD가 확정되면 각 담당자가 자기 스키마에서 수정합니다.
테이블 생성 SQL은 ERD 확정 후 **팀 승인을 받고** 작성·적용합니다.

## 6. 작업 흐름

1. 이 기본 틀 브랜치가 `main`에 병합된 뒤, 각자 `main`에서 작업 브랜치를 만듭니다.
   - 예: `feature/backend-logistics-network-facilities`, `feature/backend-analytics-delivery-delays`
2. 자기 소유 파일만 수정하고, 공통 계층 수정은 별도 PR로 분리합니다.
3. 테스트는 `fake_engine` 픽스처와 `monkeypatch`로 Repository를 바꿔 DB 없이 실행합니다.

```sh
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest
```
