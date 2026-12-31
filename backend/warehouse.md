# 관리자 지도 거점과 재고

## 초기 적재

[소상공인시장진흥공단 상가(상권)정보](https://www.data.go.kr/data/15083033/fileData.do) 2026년 9월 전국 ZIP을 사용한다. 상호와 지점명에 원본 상호가 있는 소매업을 선택하고 도로명주소 단위로 중복을 제거한다. 한 주소에 있는 복수 지점은 합쳐질 수 있다. 지점명이 없을 때 행정동과 번지를 표시한다. 실시간 영업 여부나 공식 지점명은 보장하지 않는다. 매장 ID는 ST-와 상가업소번호 조합이다. 다른 거점은 기존 지도 시뮬레이션 좌표를 쓴다.

backend 디렉터리의 .env에 DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD를 설정한다. 저장소 루트의 frontend 자료가 필요하다.

```sh
python -m scripts.seed_warehouses 상가정보.zip
python -m scripts.seed_warehouses 상가정보.zip --apply
```

--apply는 sql/modules/warehouse.sql의 두 테이블을 생성한다. MariaDB DDL은 자동 커밋된다. 이미 거점이 있으면 삽입을 중단한다. 상품별 총량을 최대 64곳에 나눠 수량이 있는 조합만 저장한다. 적재 당시 상품별 수량 불일치가 있으면 삽입 트랜잭션을 롤백한다. 원본 product_stock을 변경하지 않는다. 거점 수용량과 지연 건수도 모의 값이다. 적재율 20% 미만, 90% 이상, 지연 건수 양수 순으로 부족·과잉·지연을 판정한다.

```sql
SELECT facility_type,COUNT(*) FROM warehouse GROUP BY facility_type;
SELECT p.product_id, p.quantity, COALESCE(s.qty,0) AS allocated
FROM product_stock p LEFT JOIN
 (SELECT product_id,SUM(quantity) qty FROM warehouse_stock GROUP BY product_id) s USING(product_id)
WHERE p.quantity <> COALESCE(s.qty,0);
```

복구 시 이전 앱으로 되돌려도 두 테이블을 유지할 수 있다. 제거가 필요하면 별도 승인과 백업 후 warehouse_stock, warehouse 순서로 제거한다.

## 재고 원장과 재배분

거점 재고(warehouse_stock)가 재고 원장이다. 상품 총재고(product_stock)는 상품별 거점 재고 합계와 항상 같아야 한다. 온라인 판매는 중앙·지역 물류센터 재고에서만 출고한다.

재고를 바꾸는 코드는 `common/stock/ledger.py`의 `change_stock(연결, [(거점 ID, 상품 ID, 증감 수량)], 사유, 주문 ID)`만 쓴다. 다른 코드에서 재고 테이블을 직접 UPDATE하지 않는다.
- 이 함수는 거점 재고, 상품 총재고, 재고 이동 이력(stock_movements)을 같은 트랜잭션에서 함께 바꾼다.
- 하나라도 모자라면 409를 일으키고, 호출한 쪽의 engine.begin() 트랜잭션 전체가 롤백된다.
- 사유는 입고, 주문 출고, 취소 복구, 반품 복구, 이동, 조정 중 하나다.

센터와 매장 배분은 `scripts/rebalance_stock.py`로 다시 나눈다. 상품별 총재고는 바꾸지 않는다.
- 총재고의 40%(올림)를 중앙·지역 물류센터에, 나머지를 오프라인 매장에 둔다. 택배 허브와 배송 터미널은 0이다.
- 센터 몫은 6개 권역에 고르게 나누고, 권역 안에서는 중앙 물류센터부터 채운다. 재고가 적은 상품은 일부 권역이 0일 수 있다.
- 매장 몫은 초기 적재처럼 상품당 최대 64개 매장에 나눈다. 거점 모의 수용량도 새 배분 기준으로 다시 계산한다.

```sh
python -m scripts.rebalance_stock          # 결과 요약만 출력, DB 변경 없음
python -m scripts.rebalance_stock --apply  # 한 트랜잭션으로 재배분
```

적용 순서: 승인을 받아 공유 DB에 sql/modules/stock_movement.sql을 적용한 뒤 재배분한다.
- 재배분 전후로 상품 총재고와 거점 합계가 다르면 중단하고 롤백한다.
- 재고 이동 이력이 이미 있으면 재배분하지 않는다.

## 주문 출고와 복구

온라인 주문은 중앙·지역 물류센터 한 곳에서 출고한다(`common/stock/ledger.py`의 `ship_order`). 매장, 택배 허브, 배송 터미널 재고는 쓰지 않는다.
- 배송지 우편번호 앞 두 자리로 권역을 정한다. 서울·경기·인천 1, 강원 2, 전북·전남·광주 3, 경북·대구·울산·부산·경남 4, 충북·세종·충남·대전 5, 제주 6이다.
- 주문 상품을 모두 가진 센터 중 배송지 권역 → 중앙 물류센터 → 권역 번호 → 거점 ID 순으로 앞선 곳을 고른다. 권역 안에 없으면 다른 권역에서 보낸다.
- 한 주문은 한 센터에서만 보낸다. 센터 재고 합계가 모자라면 상품별 남은 수량을, 합계는 되지만 한 센터에 모이지 않으면 나눠 주문하라는 409를 돌려주고 주문 전체를 롤백한다.
- 출고 거점은 stock_movements의 '주문 출고' 행(order_id)으로 남기고 orders 테이블은 바꾸지 않는다.

주문 취소('취소 복구')와 반품 완료('반품 복구')는 `restore_order`로 출고한 센터에 되돌린다.
- 이력에서 주문의 거점·상품별 순증감을 구해 아직 돌아오지 않은 만큼만 되돌리므로 두 번 불러도 한 번만 반영된다.
- 재고 원장 도입 전 주문은 출고 이력이 없어 배송지 권역의 센터(중앙 물류센터 우선)로 되돌린다.
- 교환 완료는 회수한 상품을 다시 넣고 같은 상품을 내보내므로 재고를 바꾸지 않는다.

쇼핑몰의 온라인 재고(상품 목록·검색·상세·`/products/stock`의 `stock`)는 상품별 물류센터 재고 합계(`common/stock/ledger.py`의 `ONLINE_STOCK`)다. 상품 총재고(product_stock)는 매장 재고까지 포함한 전체 수량으로 관리자 화면에서만 쓴다.

## 관리자 재고 변경 API

기본 경로는 /api/v1/admin/inventory 이고, 관리자 로그인이 필요하다. 전환이 끝날 때까지는 `X-Admin-Token` 헤더(ADMIN_API_TOKEN)도 허용한다. 재고 변경은 모두 `change_stock`을 거치므로 상품 총재고와 이력이 함께 바뀐다.

| API | 사유 | 규칙 |
| --- | --- | --- |
| POST /receipts | 입고 | 중앙·지역 물류센터에만 넣는다. 매장은 센터에서 이동으로 채운다. 없는 상품은 400 |
| POST /adjustments | 조정 | 모든 거점. 실사와 다른 만큼 증감 수량(±)으로 맞춘다. 0 미만이 되면 409 |
| POST /transfers | 이동 | 물류센터에서 다른 거점(매장·센터)으로 보낸다. 보내는 쪽 −, 받는 쪽 + 두 행이 남고 상품 총재고는 그대로다 |
| GET /movements | – | 이력을 최근순으로 조회. 거점·상품·사유·주문으로 거른다 (limit 최대 200) |

- 요청 하나의 상품은 최대 100개, 한 줄 수량은 최대 1,000,000이다. 하나라도 실패하면 요청 전체가 롤백된다.
- 응답 `changes`에는 거점·상품별 증감과 변경 후 거점 재고가 들어 있다.
- 관리자 화면은 아직 없다(이번 범위 제외). 관리자 지도 입출고를 이 이력으로 바꾸는 작업도 남아 있다.

## 매장 체계

쇼핑몰 매장은 DB 거점 중 오프라인 매장(warehouse.facility_type='오프라인 매장', 1,482곳)이다. 매장 ID는 warehouse_id(VARCHAR(32), 예: ST-MA0101...)다.
- 쇼핑몰은 `/api/v1/user/store-stock/stores`로 매장 목록을 받아 관심 매장, 선호 매장, 매장 검색, 매장 재고에 같은 목록을 쓴다. 매장 재고는 모의 수량이 아니라 warehouse_stock이다.
- user_favorite_stores.store_id, users.preferred_store_id, restock_alerts.store_id는 warehouse(warehouse_id)를 참조한다. 저장 전에 오프라인 매장인지 확인해 없는 매장은 400으로 알린다.
- 새 DB: users.sql·member_preferences.sql이 VARCHAR(32)로 만든다. warehouse.sql 다음에 sql/modules/store_unify.sql을 적용해 외래 키를 더한다.
- 기존 DB(옛 숫자 매장 ID): `python -m scripts.unify_store_ids --places <옛 store_locations.json>`로 요약을 보고 `--apply`로 적용한다.
  관심 매장과 재입고 알림은 옛 매장 좌표에서 가장 가까운 DB 매장으로 옮기고, 선호 매장은 비운다. 옛 좌표 파일은 삭제 전 커밋에서
  `git show <커밋>:frontend/shop/src/data/store_locations.json`으로 꺼낸다.

## 조회 API

각 환경의 backend 디렉터리에서 `python -m scripts.set_warehouse_key`를 실행해 표시되지 않는 프롬프트에 키를 입력한다. 배포 서버에서는 `/home/test/omni_backend/current`에서 `./venv/bin/python -m scripts.set_warehouse_key`를 사용한다. 기존 .env의 다른 설정과 shared/.env 링크는 유지된다. 서버별 설정이므로 Git에 키를 커밋하거나 PR에 기재하지 않는다.

두 FastAPI 서버의 공유 .env 각각에 동일한 무작위 WAREHOUSE_ADMIN_KEY를 설정하고 프로세스를 다시 시작한다. 키는 HTTPS Authorization 헤더의 Bearer 방식으로만 전달한다. 키가 없거나 다르면 401이다. 관리자 로그인으로 전환하는 동안만 쓰는 공용 조회 키이므로 인원 변경 시 교체하고, 전환이 끝나면 비운다. 관리자로 로그인하면 이 키 없이 조회할 수 있다.

기본 경로는 /api/v1/admin/warehouses 이며 모두 GET 요청이다.

| 경로 | 내용 |
| --- | --- |
| /locations | 공개 위치와 모의 운영 상태. 수량 제외 |
| /inventory | 전체 거점 재고·수용량·배송 지연 |
| /products?q=검색어 | 상품명·브랜드·ID 검색 상위 50건과 상품 총재고 |
| /products/{product_id} | 총재고와 양수인 거점별 모의 수량 |
| /{warehouse_id}/stock | 보유 상품별 거점 수량과 전체 수량 |

없는 거점이나 상품은 404, 잘못된 경로 인수는 422, 재고가 없는 경우 목록은 비어 있다.

## LOT 재고 초기 적재

`sql/modules/inventory_lots.sql`은 상품별 LOT 속성(`inventory_lots`), 거점·상품·LOT별 잔량(`warehouse_lot_stock`), 기존 재고 이동의 LOT별 배분(`stock_lot_movements`)을 정의한다. `inventory_lots.date_status='GENERATED'`는 실제 제조 LOT·날짜를 확인한 값이 아니라 분석을 위해 생성한 날짜임을 뜻한다. 공급처 자료로 확인한 입고분은 `VERIFIED`로 구분한다.

기존 `warehouse_stock`을 바꾸지 않고 상품별 `GEN-00`~`GEN-03` 네 LOT을 만든 뒤, 거점·상품 재고의 수량을 결정적인 규칙에 따라 두 LOT에 나눈다. 제조일 기준 보관 기간이 상품 고시에 있으면 이를 사용해 만료일을 만들고, 기준을 알 수 없으면 제조일과 만료일은 비워 둔다. 같은 상품에서는 `lot_id`가 작을수록 오래된 LOT이다. `GEN-00`의 입고일·제조일·만료일이 가장 빠르고 `GEN-03`이 가장 늦다. 적재 전 재고 쓰기를 멈추고, `backend/`에서 아래 명령을 실행한다.

```sh
python -m scripts.backfill_inventory_lots --as-of-date 2026-12-30
python -m scripts.backfill_inventory_lots --as-of-date 2026-12-30 --apply
```

2026-12-30 승인 후 공유 MariaDB `umni`에 세 테이블을 만들고 상품 11,320개의 LOT 45,280개와 거점별 LOT 잔량 3,591,998행을 적재했다. LOT 잔량과 원천 거점 재고의 합계는 각각 27,761,015개이며, 적재 배치마다 거점·상품별 합계를 대조했다. 작업 중 새 `stock_movements` 행은 없었다. `sql/modules/inventory_lots_verify.sql`은 전환 이후의 수량·이력 대조에 사용한다.

최초 적재는 `lot_id`가 작을수록 최근 날짜였다. 2026-12-30에 상품별 날짜 묶음(입고일·제조일·만료일)의 순서를 뒤집어 위 기준에 맞췄고, 적재 스크립트도 같은 순서로 만들도록 고쳤다. LOT별 잔량은 바꾸지 않았으므로 이전에 집계한 만료일별 재고 수량은 다시 계산해야 한다.

LOT 모듈이 있는 환경에서 공용 재고 원장은 입고·조정·이동을 LOT 잔량 및 이력과 같은 트랜잭션으로 기록한다. 입고와 양수 조정에는 UNKNOWN LOT을 만든다. `ORDER_LOT_TRACKING_ENABLED=true`이면 주문 출고·취소·반품도 같은 트랜잭션에서 LOT에 반영한다. 취소와 반품은 기존 LOT 이력을 따라 배정한다. 상품·거점 수량과 LOT 잔량에 차이가 있으면 해당 LOT 작업을 409로 거절한다. 배포 시 대조는 [LOT 재고 점검 도구](../pipeline/lot_inventory/README.md), CDC 복제는 [Kafka Connect 운영 문서](../infra/kafka_connect/admin_lot_cdc/README.md)를 참고한다.

## 3D 매장 설정

[매장 설정 SQL](sql/modules/store_scenes.sql)은 기존 `warehouse`에 연결되는 지점별 설정 테이블을 추가한다. 운영에서는 DB 승인 후 이 파일을 먼저 적용한다. `backend`에서 `python -m scripts.seed_store_scenes`로 반경 1km 내 등록 지점과 역·터미널·쇼핑시설 등의 지점명에 따른 규모 배정을 미리 확인한다. `--apply`를 붙이면 상위 약 15%에 대형·10명, 다음 약 30%에 중형·6명, 나머지에 소형·3명을 저장한다. 이미 관리자가 저장한 값은 유지한다.

위치와 지점명은 초기 배정에 사용하는 수요 추정 기준이다. 설정 행이 없는 새 지점에는 모의 적재 수용량 3,000개 미만에서 소형·3명, 10,000개 미만에서 중형·6명, 그 이상에서 대형·10명을 적용한다.

관리자는 `POST /api/v1/admin/inventory/store-scenes/{store_code}`로 저장하고, 3D 미리보기와 쇼핑몰은 `GET /api/v1/user/store-stock/stores/{store_code}/scene`으로 설정을 읽는다. 규모와 가상 방문 고객 수는 3D 화면에 적용된다.

관리자 메뉴 **오프라인 매장**에서 지점별 설정과 전국 일괄 설정을 한다. 고객 수 일괄 적용은 기존 크기와 실행 상태를 유지한다. 시작·중지는 가상 고객의 움직임과 구매 시뮬레이션을 재개·일시정지하며 크기와 고객 수는 유지한다. 열린 3D 화면은 보이는 동안 10초 간격으로 상태를 다시 읽는다.

기존 운영 DB는 [상태 칼럼 추가 SQL](sql/modules/store_scene_simulation.sql)을 백엔드와 화면을 배포하기 전에 적용한다. 기존 지점은 실행 상태로 초기화된다.

관리자 목록은 DB에 등록된 매장 주소의 시·도로 필터링한다. 매장명·지점 ID·주소 검색, 규모·실행 상태 필터, 매장명·지역·고객 수·규모 정렬 및 페이지 이동을 지원한다. 크기별 무작위 배정은 관리자가 입력한 0~20명 범위 안에서 각 매장의 고객 수만 갱신한다.
