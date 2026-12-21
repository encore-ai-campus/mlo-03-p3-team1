# 관리자 지도 거점과 재고

## 초기 적재

[소상공인시장진흥공단 상가(상권)정보](https://www.data.go.kr/data/15083033/fileData.do) 2026년 9월 전국 ZIP을 사용한다. 상호와 지점명에 올리브영이 있는 소매업을 선택하고 도로명주소 단위로 중복을 제거한다. 한 주소에 있는 복수 지점은 합쳐질 수 있다. 지점명이 없을 때 행정동과 번지를 표시한다. 실시간 영업 여부나 공식 지점명은 보장하지 않는다. 매장 ID는 ST-와 상가업소번호 조합이다. 다른 거점은 기존 지도 시뮬레이션 좌표를 쓴다.

backend 디렉터리의 .env에 DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD를 설정한다. 저장소 루트의 frontend 자료가 필요하다.

```sh
python -m scripts.seed_warehouses 상가정보.zip
python -m scripts.seed_warehouses 상가정보.zip --apply
```

--apply는 sql/modules/warehouse.sql의 두 테이블을 생성한다. MariaDB DDL은 자동 커밋된다. 이미 거점이 있으면 삽입을 중단한다. 상품별 총량을 최대 64곳에 나눠 수량이 있는 조합만 저장한다. 적재 당시 상품별 수량 불일치가 있으면 삽입 트랜잭션을 롤백한다. 원본 product_stock을 변경하지 않는다. 이후 주문에 따라 실시간 총량과 모의 배분 합계가 달라질 수 있다. 거점 수용량과 지연 건수도 모의 값이다. 적재율 20% 미만, 90% 이상, 지연 건수 양수 순으로 부족·과잉·지연을 판정한다.

```sql
SELECT facility_type,COUNT(*) FROM warehouse GROUP BY facility_type;
SELECT p.product_id, p.quantity, COALESCE(s.qty,0) AS allocated
FROM product_stock p LEFT JOIN
 (SELECT product_id,SUM(quantity) qty FROM warehouse_stock GROUP BY product_id) s USING(product_id)
WHERE p.quantity <> COALESCE(s.qty,0);
```

복구 시 이전 앱으로 되돌려도 두 테이블을 유지할 수 있다. 제거가 필요하면 별도 승인과 백업 후 warehouse_stock, warehouse 순서로 제거한다.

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
