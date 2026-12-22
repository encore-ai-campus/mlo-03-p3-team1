# 관리자 지도 거점과 재고

## 초기 적재

[소상공인시장진흥공단 상가(상권)정보](https://www.data.go.kr/data/15083033/fileData.do) 2026년 9월 전국 ZIP을 사용한다. 상호와 지점명에 올리브영이 있는 소매업을 선택하고 도로명주소 단위로 중복을 제거한다. 한 주소에 있는 복수 지점은 합쳐질 수 있다. 지점명이 없을 때 행정동과 번지를 표시한다. 실시간 영업 여부나 공식 지점명은 보장하지 않는다. 매장 ID는 ST-와 상가업소번호 조합이다. 다른 거점은 기존 지도 시뮬레이션 좌표를 쓴다.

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

재고를 바꾸는 코드는 `app/repositories/inventory_repository.py`의 `change_stock(연결, [(거점 ID, 상품 ID, 증감 수량)], 사유, 주문 ID)`만 쓴다. 다른 코드에서 재고 테이블을 직접 UPDATE하지 않는다.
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

현재 주문 차감과 취소·반품 복구는 아직 product_stock만 바꾼다. 주문 연동(2단계)에서 change_stock으로 바꾸기 전까지는, 주문이 생기면 두 값이 달라질 수 있다.

## 조회 API

각 환경의 backend 디렉터리에서 `python -m scripts.set_warehouse_key`를 실행해 표시되지 않는 프롬프트에 키를 입력한다. 배포 서버에서는 `/home/test/omni_backend/current`에서 `./venv/bin/python -m scripts.set_warehouse_key`를 사용한다. 기존 .env의 다른 설정과 shared/.env 링크는 유지된다. 서버별 설정이므로 Git에 키를 커밋하거나 PR에 기재하지 않는다.

두 FastAPI 서버의 공유 .env 각각에 동일한 무작위 WAREHOUSE_ADMIN_KEY를 설정하고 프로세스를 다시 시작한다. 키는 HTTPS Authorization 헤더의 Bearer 방식으로만 전달한다. 키가 없거나 다르면 401이다. 관리자 계정 체계가 갖춰지기 전 사용하는 공용 조회 키이므로 인원 변경 시 교체한다.

기본 경로는 /api/v1/admin/warehouses 이며 모두 GET 요청이다.

| 경로 | 내용 |
| --- | --- |
| /locations | 공개 위치와 모의 운영 상태. 수량 제외 |
| /inventory | 전체 거점 재고·수용량·배송 지연 |
| /products?q=검색어 | 상품명·브랜드·ID 검색 상위 50건과 상품 총재고 |
| /products/{product_id} | 총재고와 양수인 거점별 모의 수량 |
| /{warehouse_id}/stock | 보유 상품별 거점 수량과 전체 수량 |

없는 거점이나 상품은 404, 잘못된 경로 인수는 422, 재고가 없는 경우 목록은 비어 있다.
