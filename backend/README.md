## 백엔드 README.md 파일 1 (Blue 배포 머지 테스트, SCM Jenkinsfile)
# FastAPI 백엔드

HAProxy가 사용하는 `GET /health`는 DB 연결 없이 FastAPI가 요청에 응답하는지 확인합니다. 응답의 `revision`은 실행 중인 커밋이며, 배포하지 않은 로컬에서는 `null`입니다.

Level 1. 전국 물류 네트워크(지도 기반 시설·경로·차량)와 Level 4. 데이터 분석(생산성·지연·조달·수요 예측·이상 감지) 골격 API가
`/api/v1/admin/logistics-network/*`, `/api/v1/admin/analytics/*`에 등록되어 있습니다.
두 기능의 파일 소유권과 import 경계는 [`docs/backend_feature_modules.md`](../docs/backend_feature_modules.md)를 따릅니다.

## 설치 및 실행

가상환경을 활성화하고 `backend/`에서 실행합니다.

```sh
python -m pip install -r requirements.txt
```

처음 내려받은 환경에서는 `.env.example`을 같은 폴더의 `.env`로 복사합니다.
기존 `.env`가 있으면 그대로 사용합니다. DB 이름과 계정 정보는 현재 비워 두어도 됩니다.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Linux에서는 다음 명령을 사용합니다.

```sh
test -f .env || cp .env.example .env
```

앱이 시작할 때 `backend/.env`를 자동으로 읽습니다. 이미 설정된 환경변수가 우선합니다.
로컬에서는 다음 명령으로 실행합니다.

```sh
uvicorn app.main:app
```

두 FastAPI 서버에서는 HAProxy가 8000번 포트에 접속할 수 있도록 실행합니다.

```sh
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 동작 확인

### 관리자 로그인

관리자 계정은 고객 계정과 분리된 `admin_users`에 저장하고, 모든 관리자가 같은 권한을 갖습니다. 가입 화면은 없으며 서버에서 명령으로 만듭니다. 먼저 `sql/modules/admin_users.sql`이 DB에 적용되어 있어야 합니다.

```bash
# 배포 서버에서는 /home/test/omni_backend/current 에서 ./venv/bin/python 으로 실행
python -m scripts.manage_admin add admin@example.com --name 홍길동
python -m scripts.manage_admin password admin@example.com   # 비밀번호 변경, 모든 로그인 해제
python -m scripts.manage_admin disable admin@example.com    # 사용 중지, 모든 로그인 해제
python -m scripts.manage_admin enable admin@example.com
python -m scripts.manage_admin unlock admin@example.com     # 15분 잠금 해제
python -m scripts.manage_admin list
```

- 비밀번호는 실행한 사람이 직접 두 번 입력합니다. 12~128자이며 영문과 특수문자를 포함해야 합니다. 계정은 사람마다 하나씩 만듭니다.
- 로그인 유지 시간은 `.env`의 `ADMIN_SESSION_SECONDS`(초, 기본 3600, 정수 60~86400)입니다. 잘못된 값이면 관리자 로그인만 실패합니다. 재시작하기 전에 `python -m scripts.check_settings`로 확인하며, 배포할 때도 같은 검사를 해서 값이 잘못되면 현재 서비스를 그대로 둡니다. 사용 중이어도 연장되지 않습니다. 바꾼 뒤 로그인을 처리하는 8002와 8000을 재시작하면 새 로그인부터 적용됩니다.
- 관리자가 보낸 변경 요청은 서버 로그에 `관리자 요청 admin_id=1 POST /api/v1/admin/...`으로 남습니다. 기존 방식으로 보낸 요청은 조회까지 남기며, 관리자 토큰은 `admin_id=token`, 재고 조회 키는 `admin_id=stock_key`입니다. 토큰·키·쿠키 값과 검색어는 남기지 않습니다.
- `ADMIN_API_TOKEN`과 `WAREHOUSE_ADMIN_KEY`는 화면 전환이 끝날 때까지만 함께 허용합니다. 값을 비우고 재시작하면 로그인만 허용합니다. 비우기 전 확인과 되돌리는 방법은 [관리자 로그인 전환](../infra/jenkins/backend/README.md#관리자-로그인-전환)에 있습니다.

### 관리자 상품 등록

백엔드 각 인스턴스에 기존 MariaDB 연결 변수(`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`), `ADMIN_API_TOKEN`, `KAFKA_BOOTSTRAP_SERVERS`(브로커의 호스트와 포트, 여러 개는 쉼표로 구분)를 설정합니다. 기존 `add_product` 토픽에 쓰기 권한이 필요합니다.

`/admin/products`에서 토큰 확인 후 하위 카테고리와 입고할 물류센터 한 곳을 선택합니다. 상품 코드는 `OMNI` 출처 안에서 고유합니다. 상품정보제공고시 13개 항목은 모두 필수이며 해당하지 않으면 `해당 없음`으로 입력합니다. 상품, 카테고리 연결, 제공고시(`product_disclosures`), 총재고, 거점 재고를 한 트랜잭션으로 저장하고 수량이 양수일 때 입고 이력도 남깁니다.

커밋 후 상품과 카테고리 연결, 총재고와 거점 재고 합계를 확인하고 상품 ID를 키로 UTF-8 JSON을 발행합니다. 본문에는 `product_id`, `source`, `source_goods_no`, `brand_name`, `product_name`, `category_id`, `list_price`, `sale_price`, `image_url`, `flags`와 제공고시 13개 항목을 담은 `disclosure` 객체가 들어갑니다. 고시가 없는 상품을 재발행하면 `disclosure`는 `null`입니다.

`disclosure`는 필수 요청 항목이므로 백엔드와 관리자 화면을 함께 배포합니다. 배포 전에 DB에 `sql/modules/product_disclosure_origin.sql`이 적용돼 있어야 합니다(공유 DB는 2026-12-23 적용 완료). 이 컬럼이 없으면 상품 등록과 쇼핑몰 상품 상세 조회가 실패합니다.

`published=false`이면 상품은 이미 저장됐습니다. 브로커와 재고 상태를 확인한 뒤 화면의 **메시지만 다시 발행** 또는 관리자 토큰을 포함한 `POST /api/v1/admin/products/{product_id}/publish`로 재시도합니다. 영구 재시도 큐는 없으며 응답 유실 시 중복 전달될 수 있으므로 소비자는 상품 ID로 중복을 처리합니다.

발행된 메시지는 [Kafka → MongoDB 컨슈머](../infra/consumer/README.md)가 MongoDB에 저장합니다. 로컬 `.env`에 실제 브로커 주소를 넣고 상품을 등록하면 운영 토픽으로 발행되므로 주의합니다.

### 쇼핑몰 상품 상세 조회

상품 API에 `MONGO_HOST`, `MONGO_PORT`, `MONGO_DB`, `MONGO_AUTH_SOURCE`, `MONGO_USER`, `MONGO_PASSWORD`를 설정합니다. 쇼핑몰 조회에서 `MONGO_DETAIL_COLLECTION`은 사용하지 않습니다.

- `GET /api/v1/user/products/{pid}/stats`는 MongoDB 컬렉션 `cdc_shop_product`의 상품·가격·`detail_image_urls`와 `cdc_shop_review`의 리뷰 건수를 사용합니다. Kafka 토픽과 MongoDB 컬렉션에는 같은 이름을 사용합니다. CDC 지연에 따라 표시 가격은 결제 시점의 가격과 다를 수 있습니다.
- `detail_image_urls`가 문서에 없거나 비어 있으면 API가 적재 스크립트와 같은 규칙으로 상품 ID에서 계산해 반환합니다. 저장된 값이 있으면 그 값을 우선합니다.
- 리뷰와 공개 Q&A는 각각 `cdc_shop_review`, `cdc_shop_product_question`를 사용합니다. 공개 Q&A는 복제된 문의만 표시합니다. MongoDB 오류 시 503을 반환합니다.
- `GET /api/v1/user/products?page=1&page_size=10`은 MongoDB `cdc_shop_product`에서 카드에 필요한 필드만 조회합니다. 홈 기본 목록과 전체 상품은 상품 조회에 MariaDB를 사용하지 않습니다. 분류를 지정하면 CDC에 없는 추가 진열 연결만 MariaDB `product_category_links`에서 보완합니다. CDC 조회 오류는 503으로 반환합니다. MongoDB 미설정 개발 환경에서만 MariaDB로 페이지를 조회합니다.
- `page` 생략 시 기존 전체 카탈로그를 반환합니다. 온라인·매장 재고와 결제 검증에는 기존 API를 사용합니다.

#### 상세 문서 적재와 검증

`backend/`에서 `python -m scripts.backfill_cdc_detail_image_urls`로 대상 건수를 확인합니다. MongoDB 컬렉션 `cdc_shop_product` 쓰기 권한으로 `--apply`를 붙이면 상품별로 고정 무작위 배정한 이미지 묶음의 URL을 저장하고 전수 대조합니다. 이 필드는 MariaDB와 Kafka에 없으므로 CDC 문서를 다시 적재하면 사라질 수 있습니다. 상품을 새로 적재하거나 CDC 문서를 재생성한 뒤에는 이 명령을 다시 실행해 URL을 확인합니다. API 응답에 들어 있는 URL로 Blue·Green에서 MinIO 이미지가 열리는지 확인합니다.

### 주문 이벤트

주문이 저장될 때 같은 트랜잭션에서 `ORDER_PLACED` 이벤트를 `shop_outbox`에 한 건 저장합니다. 장바구니 주문과 바로구매가 모두 해당하며, 주문이 실패하면 이벤트도 남지 않습니다. 백엔드는 Kafka에 접속하지 않고, Debezium이 이 테이블을 읽어 `event_shop_order`로 발행합니다. 본문은 `services/order/repositories/order_event_repository.py`에서 만들며 이름·주소·연락처는 넣지 않습니다. 커넥터는 [주문 이벤트 Kafka 구성](../infra/kafka_connect/shop_order/README.md)을 참고합니다.

**통합 앱(8000)과 주문(8004)을 배포하기 전에 DB에 `sql/modules/shop_outbox.sql`을 적용합니다.** 테이블이 없으면 모든 주문이 실패합니다. 커넥터가 없거나 멈춰도 주문은 처리되고, 이벤트는 테이블에 쌓입니다.

### 출고 작업 (피킹·포장·출고)

온라인 결제가 끝나면 주문마다 출고 작업을 만들고 피킹 → 포장 → 출고 → 배송 완료를 기록합니다. 상태, 고객에게 보이는 주문 단계, 이벤트(`logistics_outbox`)를 `common/shipment/workflow.py`에서 한 트랜잭션으로 바꿉니다. 재고는 결제할 때 이미 차감하므로 다시 바꾸지 않습니다. 주문에 배정된 LOT 이력이 있으면 피킹 상품에 연결하고, LOT를 추적하지 않는 주문은 비워 둡니다. 고객은 피킹을 시작하기 전까지만 직접 취소할 수 있습니다.

**배포 전에 DB에 `sql/modules/shipment.sql`이 적용되어 있어야 합니다.** 스위치가 꺼져 있어도 로그인한 회원 요청과 주문 요청이 이 테이블을 조회하므로, 테이블이 없으면 요청이 실패합니다. 통합 앱(8000), 사용자(8002), 상품(8003), 주문(8004)을 모두 배포한 뒤에 스위치를 켭니다. 이전 코드가 남아 있으면 그 서비스가 출고 작업이 있는 주문의 단계를 시간 경과로 올립니다.

스위치는 DB에 저장되어 재시작 없이 다음 결제부터 적용됩니다. 기본은 꺼짐입니다.

```bash
python -m scripts.manage_shipment_flow status
python -m scripts.manage_shipment_flow off --admin admin@example.com
python -m scripts.manage_shipment_flow on --admin admin@example.com
```

자동 작업자가 멈춰 있으면 새 주문이 피킹 대기에서 멈추므로 켜기를 거절합니다. 시험할 때만 `--without-worker`를 붙입니다. 관리자 API(`PUT /api/v1/admin/shipments/settings`)로도 바꿀 수 있습니다.

#### 자동 작업자

[자동 작업자](../infra/shipment_worker/README.md)가 아래 시간과 인원에 맞춰 출고 작업을 진행합니다. 상품이 한 종류이고 밀린 작업이 없으면 주문부터 배송 완료까지 약 79분입니다.

| 항목 (`minutes` 이름) | 기본값 |
| --- | --- |
| 피킹 시작 전 대기 (`wait`) | 10분. 고객이 직접 취소할 수 있는 시간이며 3D 창고의 관리자도 지킵니다. |
| 피킹 (`pick`, `pick_item`) | 3분 + 상품 종류마다 1분 |
| 포장 (`pack`) | 3분 |
| 출고 (`ship`) | 2분 |
| 출고부터 배송 완료까지 (`delivery`) | 60분 |

| 센터 | 피킹 | 포장 | 출고 |
| --- | :---: | :---: | :---: |
| 중앙 물류센터 | 4명 | 3명 | 2명 |
| 지역 물류센터 | 2명 | 2명 | 1명 |

바꾸면 재시작 없이 몇 초 안에 적용됩니다. 인원은 기본값과 다르게 할 센터만 `warehouse_workforce`에 저장하며, 0명이면 그 작업을 멈춥니다.

```bash
python -m scripts.manage_shipment_flow minutes wait 30 --admin admin@example.com
python -m scripts.manage_shipment_flow workers DC-01 PICKING 6 --admin admin@example.com
```

관리자가 맡은 작업은 자동 작업자가 건너뛰고, 2분 동안 작업이 없으면 이어서 처리합니다.

#### 테이블 적용 순서

결제가 출고 센터와 LOT 배정을 읽으므로 `warehouse.sql` → `stock_movement.sql` → `inventory_lots.sql` → `inventory_admin_operations.sql` → `shipment.sql` → `shop_outbox.sql` 순서로 적용합니다. LOT 추적(`ORDER_LOT_TRACKING_ENABLED`)이 꺼져 있어도 `stock_lot_movements` 테이블은 있어야 합니다.

LOT 추적이 켜져 있거나 주문에 LOT 이력이 있으면 상품별 주문 수량, LOT 배정 합계, 피킹 수량을 대조합니다. 다르면 결제 전체를 롤백하고 409를 돌려주며, 원인은 `출고 작업 생성 중단`으로 시작하는 로그에 남깁니다.

| 코드 | 의미 |
| --- | --- |
| `SHIPMENT_LOT_MISSING` | LOT 배정이 없는 상품이 있음 |
| `SHIPMENT_LOT_MISMATCH` | 배정 합계가 주문 수량과 다름 (일부만 배정, 초과, 주문에 없는 상품) |
| `SHIPMENT_QUANTITY_MISMATCH` | 저장된 피킹 수량이 총수량과 다름 |

#### 켜기 전 확인

1. 네 서비스(8000, 8002, 8003, 8004)의 Blue·Green **모두** 이 기능이 들어간 버전인지 `/health`의 `revision`으로 확인합니다.
2. `python -m scripts.manage_shipment_flow status`에서 자동 작업자가 `동작 중`인지 확인합니다.
3. 아래 후속 작업이 모두 운영에 배포되고 완료 기준을 만족하는지 확인합니다. 담당자는 확인한 항목에 체크하고 PR 링크를 적습니다. **하나라도 남아 있으면 켜지 않습니다.**

   - [ ] **회원 탈퇴 제한** ([#182](https://github.com/encore-ai-campus/mlo-03-p3-team1/issues/182)): 배송이 끝나지 않은 주문이나 처리 중인 취소·교환·반품이 있으면 탈퇴를 거절하고 이유를 안내합니다. 취소가 완료된 주문은 배송 단계가 낮아도 미완료로 세지 않습니다.
   - [ ] **관리자 화면** ([#265](https://github.com/encore-ai-campus/mlo-03-p3-team1/issues/265)): 출고 작업이 있는 주문은 출고 상태를 표시하고 수동 단계 변경 버튼을 비활성화합니다.
   - [ ] **쇼핑몰 화면** ([#266](https://github.com/encore-ai-campus/mlo-03-p3-team1/issues/266)): 출고 작업이 있는 주문은 `REQUESTED`에서만 취소 버튼을 보여 주고, 피킹을 시작하면 1:1 문의를 안내합니다.

#### 끄기와 장애 복구

끄면 **새 주문의 출고 작업 생성만 중단**합니다. 이미 만든 작업은 출고 절차로 끝까지 처리하며, 시간 경과로는 단계가 바뀌지 않습니다. 장애가 나면 아래 순서로 처리합니다.

1. 새 주문이 더 쌓이지 않게 스위치를 끕니다.
2. 끝나지 않은 작업을 조회합니다.

   ```sql
   SELECT warehouse_id, status, COUNT(*) AS cnt, MIN(status_changed_at) AS oldest
   FROM shipments WHERE status NOT IN ('DELIVERED', 'CANCELED')
   GROUP BY warehouse_id, status ORDER BY oldest;
   ```

3. [자동 작업자](../infra/shipment_worker/README.md#운영)를 복구하고 다시 시작합니다. 이미 처리한 작업을 다시 보내도 한 번만 반영됩니다.
4. 누락과 불일치를 확인합니다. 아래 두 조회가 모두 0행이어야 합니다.

   ```sql
   -- 상태에 필요한 이벤트 수와 저장된 이벤트 수가 다른 작업
   SELECT s.shipment_id, s.status, COUNT(e.id) AS events
   FROM shipments s LEFT JOIN logistics_outbox e
     ON e.aggregateid=CAST(s.shipment_id AS CHAR) AND e.aggregatetype='shipment'
   GROUP BY s.shipment_id, s.status
   HAVING events<>CASE s.status WHEN 'CANCELED' THEN 2
     ELSE FIELD(s.status,'REQUESTED','PICKING','PICKED','PACKING','PACKED','SHIPPED','DELIVERED') END;

   -- 주문 단계나 취소 여부가 출고 상태와 다른 주문
   SELECT o.order_id, o.stage, s.shipment_id, s.status, c.claim_type
   FROM shipments s JOIN orders o ON o.order_id=s.order_id
   LEFT JOIN order_claims c ON c.user_id=o.user_id AND c.order_id=o.order_id
   WHERE (s.status='CANCELED')<>(COALESCE(c.claim_type,'')='취소')
      OR (s.status<>'CANCELED' AND o.stage<>CASE s.status
            WHEN 'REQUESTED' THEN 0 WHEN 'SHIPPED' THEN 2 WHEN 'DELIVERED' THEN 3 ELSE 1 END);
   ```

#### 롤백 제한

끝나지 않은 출고 작업이 있는 동안에는 **이 기능이 없는 이전 버전으로 되돌리지 않습니다.** 이전 버전은 출고 작업을 모르므로 다음 문제가 생깁니다.

- 시간 경과와 관리자의 수동 변경으로 출고 작업이 있는 주문의 단계가 올라갑니다.
- 피킹·포장 중인 주문도 고객이 취소할 수 있습니다. 환불과 재고 복구는 되지만 출고 작업은 남아 **물건이 나갈 수 있습니다.**
- 배송이 끝나지 않은 주문이 있어도 회원이 탈퇴할 수 있습니다. 주문과 결제 기록은 지워지고 **원래 주문이 없는 출고 작업만 남습니다.**

먼저 스위치를 끄고 [끄기와 장애 복구](#끄기와-장애-복구)의 미완료 작업 조회가 0행이 된 뒤에 되돌립니다. 기다릴 수 없을 때만 아래 긴급 절차를 따릅니다.

#### 긴급 롤백

서비스 재시작, HAProxy 변경, 배포는 각각 승인을 받고 진행합니다.

**되돌리기 전**

1. 스위치를 꺼 새 출고 작업이 생기지 않게 합니다.
2. 두 서버의 [자동 작업자를 멈추고](../infra/shipment_worker/README.md#운영) 센터에 출고 작업 중지를 알립니다.
3. HAProxy에서 고객의 취소·반품·교환 신청, 회원 탈퇴, 관리자의 단계 변경을 점검 상태로 바꿉니다. 이전 버전은 출고 작업이 있는 주문만 골라 막을 수 없으므로 **모든 주문과 회원에 적용됩니다.** 아래 규칙을 API를 받는 `frontend`의 `use_backend`보다 위에 넣습니다.

   ```haproxy
       acl is_order_change path /api/v1/user/auth/claim /api/v1/user/auth/withdraw
       acl is_order_change path_reg ^/api/v1/admin/orders/[0-9]+/stage$
       http-request deny deny_status 503 content-type application/json string '{"error":{"code":"MAINTENANCE","message":"점검 중이라 처리할 수 없어요. 잠시 후 다시 시도해 주세요."}}' if is_order_change
   ```

   `haproxy.cfg`를 백업한 뒤 `sudo haproxy -c -f /etc/haproxy/haproxy.cfg`를 통과하면 `sudo systemctl reload haproxy`를 실행합니다. 세 주소(`claim`, `withdraw`, `stage`)가 모두 503인지 확인하고, 하나라도 아니면 되돌리지 않습니다.
4. 이미 처리 중이던 요청이 끝난 뒤 미완료 작업 조회로 남은 작업을 저장해 둡니다. 센터에서 작업마다 실제로 어디까지 진행했는지 확인합니다. 이벤트 누락 조회와 주문·출고 불일치 조회도 실행해 되돌리기 전부터 있던 불일치를 구분합니다.
5. 되돌릴 버전의 8000·8002·8003·8004에 `ORDER_STAGE_INTERVAL_SECONDS=0`을 설정해 자동 진행을 멈춥니다. 이 동안에는 출고 작업이 없는 주문의 단계도 멈춥니다.

**되돌린 동안**

6. 이전 버전으로 되돌립니다. 자동 작업자와 센터 작업, 3번의 점검 상태는 그대로 둡니다. 급한 취소는 1:1 문의로 받아 기록만 하고 복구한 뒤 처리합니다.

**호환 버전을 복구한 뒤**

7. 호환되는 버전을 네 서비스에 모두 배포하고 `/health`의 `revision`을 확인합니다. 점검 상태와 작업 중지는 아직 유지합니다.
8. 같은 이벤트 누락 조회와 주문·출고 불일치 조회로 상태를, 아래 조회로 취소 주문의 환불과 재고 복구를 대조합니다.

   ```sql
   -- 취소했는데 환불이나 재고 복구가 끝나지 않은 주문
   SELECT s.order_id, s.shipment_id, s.status, p.refunded_at
   FROM shipments s JOIN order_claims c ON c.order_id=s.order_id AND c.claim_type='취소'
   LEFT JOIN order_payments p ON p.user_id=c.user_id AND p.order_id=c.order_id
   WHERE p.refunded_at IS NULL
      OR EXISTS (SELECT 1 FROM stock_movements m WHERE m.order_id=s.order_id
                 GROUP BY m.warehouse_id, m.product_id HAVING SUM(m.quantity)<>0);
   ```

   탈퇴로 원래 주문이 지워진 작업은 위 조회에 나오지 않으므로 따로 확인합니다.

   ```sql
   -- 원래 주문이 없는 미완료 출고 작업
   SELECT s.shipment_id, s.order_id, s.warehouse_id, s.status
   FROM shipments s LEFT JOIN orders o ON o.order_id=s.order_id
   WHERE o.order_id IS NULL AND s.status NOT IN ('DELIVERED', 'CANCELED');
   ```

9. 불일치는 실제 물류 상태를 확인해 담당자가 승인한 값으로 고칩니다. 취소됐는데 출고 작업이 남은 주문과 원래 주문이 없는 작업은 물건이 나가지 않게 먼저 분리합니다. 고친 주문과 이유를 기록합니다. 피킹 이후에 취소로 고친 작업은 이벤트 수가 달라 이벤트 누락 조회에 계속 나오므로 기록과 대조합니다.
10. 기록으로 설명되지 않는 불일치가 없으면 3번의 HAProxy 규칙을 빼 취소와 탈퇴를 다시 열고, 자동 진행 간격을 되돌리고, 자동 작업자와 센터 작업을 다시 시작합니다. 스위치는 [켜기 전 확인](#켜기-전-확인)을 다시 거쳐 마지막에 켭니다.

### 사용자 매장 재고 조회

MariaDB의 `warehouse`와 `warehouse_stock`이 준비된 환경에서 백엔드의 `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`를 설정합니다. 기존 DB 연결을 재사용하며 두 테이블에 대한 읽기 권한이 필요합니다.

| GET 경로 | 반환 데이터 |
| --- | --- |
| `/api/v1/user/store-stock/stores` | 오프라인 매장의 코드, 이름, 주소, 권역, 좌표 |
| `/api/v1/user/store-stock/stores/{store_code}` | 상품 ID별 양수 재고. 등록된 오프라인 매장이 아니면 404 |
| `/api/v1/user/store-stock/products/{product_id}` | 오프라인 매장 코드별 양수 재고 |

### Elasticsearch 상품 한 건 검색 확인

아래 명령은 `backend/`에서 실행합니다. MariaDB를 읽기 전용으로 조회해 상품 문서 한 건을 출력합니다. 예시는 상품 ID 2인 라운드랩 독도 토너를 사용합니다.

```sh
python -m scripts.check_elasticsearch_product_search --product-id 2 --query "라운드 독도" --query "스킨케어 쿠폰" --name-only-miss "스킨케어 쿠폰"
```

테스트 ES에서 실제로 확인할 때는 로컬 `.env`에 `ELASTICSEARCH_URL`, `ELASTICSEARCH_USERNAME`, `ELASTICSEARCH_PASSWORD`를 설정합니다. 자체 CA를 쓰는 서버라면 `ELASTICSEARCH_CA_CERT`에 인증서의 절대경로를 지정하거나, `backend/`에서 실행할 때 같은 폴더의 인증서를 `http_ca.crt`로 지정합니다. 위 명령 끝에 `--apply`를 붙이면 매번 새 `omni-products-smoke-*` 인덱스에 상품 한 건을 적재하고, 검색별 상품 ID를 확인합니다. 출력된 인덱스 이름으로 ES에서 결과를 다시 볼 수 있습니다.

### 검색용 물리 테이블에서 Elasticsearch 적재

[테이블 생성 SQL](sql/modules/product_search_documents.sql)은 상품 ID당 한 행에 ES 문서 JSON과 갱신 시각을 저장합니다. 테스트 DB에 SQL을 적용한 다음 `backend/`에서 아래 순서로 실행합니다.

```sh
python -m scripts.build_product_search_documents --product-id 2 --apply
python -m scripts.index_product_search_documents --product-id 2 --apply
```

첫 명령은 원본 상품과 분류 정보를 읽어 검색 문서 테이블에 저장합니다. 두 번째 명령은 검색 문서 테이블의 행을 읽어 새 `omni-products-projection-*` 테스트 인덱스를 만들고 ES의 문서 수를 확인합니다. `--apply`를 생략하면 미리 보기를 실행합니다. 한 건이 통과하면 두 명령에서 `--product-id 2`를 `--all`로 바꿔 전체 적재를 검증합니다.

Kibana Dev Tools의 Console에서 `<인덱스명>`을 적재 명령이 출력한 이름으로 바꿔 확인합니다.

```http
GET /<인덱스명>/_mapping
GET /<인덱스명>/_count
GET /<인덱스명>/_doc/2
GET /<인덱스명>/_search
{
  "query": {
    "bool": {
      "filter": [
        { "term": { "search_name.grams": "라운드" } },
        { "term": { "search_name.grams": "독도" } }
      ]
    }
  },
  "sort": [{ "display_rank": "asc" }, { "product_id": "asc" }]
}
```

### 헬스 체크

서버에서 다른 터미널을 열고 다음 요청을 보냅니다.

```sh
curl -i http://127.0.0.1:8000/health
```

정상 응답은 HTTP 200과 `{"status":"ok"}`입니다.
HAProxy에서도 각 서버의 8000번 포트로 `GET /health`를 요청합니다.

## 디렉터리 구성

| 경로 | 역할 |
| --- | --- |
| `app/main.py` | 모든 서비스의 라우터를 모아 앱 하나로 실행 |
| `app/consumers/` | 운영 서비스가 실행하는 Kafka → MongoDB 컨슈머 연결 파일 ([설치·운영](../infra/consumer/README.md)) |
| `common/` | 두 서비스 이상이 함께 쓰는 코드: 앱 생성, 헬스 체크, 설정·예외·권한(`core/`), DB 연결(`database/`), 회원 세션(`member/`), 재고 원장·조회(`stock/`), 상품 조회, 주문 단계 |
| `services/user/` | 회원가입·로그인, 회원정보, 배송지·장바구니·찜·관심 매장 저장 |
| `services/product/` | 상품 조회, 리뷰·문의, 관리자 상품 등록·문의 답변, Kafka 컨슈머 |
| `services/search/` | 상품·매장·FAQ 검색, Elasticsearch |
| `services/order/` | 결제, 취소·반품·교환 신청, 주문 검색, 관리자 주문 관리 |
| `services/inventory/` | 온라인·매장 재고, 관리자 재고·거점, 물류 네트워크 |
| `services/analytics/` | 데이터 분석 |
| `sql/`, `scripts/`, `tests/` | 스키마와 초기 데이터, 더미 데이터 생성, 테스트 |
| `sql/modules/` | 기능 모듈별 테이블 정의 (물류 네트워크, 데이터 분석, 모의 결제, 클레임 처리 상태, 출고 작업) |

각 서비스 폴더는 `router.py`(API 등록), `main.py`(그 서비스만 실행하는 앱), `api/`, `schemas/`, `services/`, `repositories/`, `tests/`로 이루어집니다.

- 서비스끼리 import하지 않습니다. 함께 쓰는 코드는 `common/`에 두고, `common/`은 `services/`와 `app/`을 import하지 않습니다.
- 운영은 `app.main:app` 하나로 실행합니다. 서비스 하나만 로컬에서 확인하려면 `backend/`에서 `python -m uvicorn services.order.main:app --port 8001`처럼 실행합니다.
- 패키지의 `__init__.py`에는 import를 넣지 않습니다. Kafka 컨슈머 환경에는 FastAPI와 SQLAlchemy가 없습니다.

## 상품 카탈로그 데이터 (원본 자료 HAR)

`docs/product_category.txt`의 11개 대분류와 하위 품목에 맞춰 실제 상품 데이터를 넣기 위한 도구입니다.

1. 브라우저 개발자 도구의 Network 탭에서 **Preserve log**를 켜고, 원본 사이트의 하위 카테고리 목록 페이지를 직접 열어 둘러본 뒤 HAR로 저장합니다.
2. `backend/`에서 추출 스크립트를 실행합니다. 사이트에 요청을 보내지 않고, HAR에 저장된 응답 본문만 읽습니다.

```sh
python -m scripts.extract_oliveyoung_har <HAR 파일 또는 폴더> --output products.json
```

- HAR에는 쿠키와 세션 토큰이 들어 있습니다. 저장소 `.gitignore`가 `*.har`를 제외하며, 추출 후에는 HAR 파일을 지웁니다.
- 이미지는 URL만 저장합니다. 상품 이미지와 설명의 저작권은 원 사이트와 각 브랜드에 있습니다.
- 테이블 정의는 `sql/modules/product_catalog.sql`입니다. (2026-12-21 승인 후 `umni` DB에 적용)

3. 적재 스크립트로 카테고리와 상품을 넣습니다. 추출 JSON이나 HAR 파일·폴더를 바로 받을 수 있습니다.

```sh
python -m scripts.load_product_catalog <JSON 또는 HAR 경로>           # 카테고리 매칭 요약만 출력 (DB 변경 없음)
python -m scripts.load_product_catalog <JSON 또는 HAR 경로> --apply   # .env의 DB에 적재
python -m scripts.load_product_catalog --categories-only --apply      # 카테고리만 적재
```

- 카테고리 ID는 `docs/product_category.txt` 순서로 정합니다. 대분류는 순번×100(스킨케어 100), 하위 품목은 그 뒤 번호(스킨/토너 101)입니다.
- 사이트의 카테고리 경로(대분류 > 하위 품목)를 띄어쓰기를 무시하고 문서의 이름과 맞춥니다. 맞지 않는 경로는 요약에 `미매칭`으로 표시하고 적재하지 않습니다.
- 같은 상품번호는 한 번만 저장하고, 다시 적재하면 가격·리뷰 수 등을 갱신합니다. 여러 카테고리에 진열된 상품은 `product_category_links`에 카테고리별 순위를 저장합니다.

### 가상 리뷰 추가 적재

리뷰가 한 건도 없는 상품에 가상 리뷰를 20건씩 넣습니다. 회원·배송 완료 주문·주문 상품을 함께 만들며 재고는 바꾸지 않습니다. 설계는 `docs/superpowers/specs/2026-12-29-review-bulk-seed-design.md`에 있습니다.

```sh
python -m scripts.load_reviews --preview 5           # 리뷰 문장만 출력 (DB 변경 없음)
python -m scripts.load_reviews --limit 100 --apply   # 상품 100개만 적재
python -m scripts.load_reviews --all --apply         # 남은 상품 모두 적재, 중단하면 다시 실행해 이어서 적재
python -m scripts.load_reviews --remove --apply      # 이 스크립트로 넣은 데이터만 삭제
```

- 가상 회원은 이메일 도메인 `bulk-reviews.omni.invalid`로 구분하며 로그인할 수 없습니다.
- 회원을 직접 지우지 말고 `--remove`를 사용합니다. 외래 키로 함께 지워진 리뷰는 CDC에 전달되지 않아 MongoDB에 남습니다.

## 테스트

```sh
python -m pip install -r requirements-dev.txt
python -m pytest
```

`requirements-dev.txt`에는 컨슈머용 `requirements-consumer.txt`도 포함됩니다. API 서버에는 `requirements.txt`만 설치합니다.

`tests/test_module_boundaries.py`는 서비스끼리, 그리고 `common/`이 서비스를 import하지 않는지 검사합니다.

PR에서 `backend/`를 바꾸면 GitHub Actions([backend_tests.yml](../.github/workflows/backend_tests.yml))가 Python 3.14에서 같은 테스트를 모두 실행하고, 결과를 PR 화면에 표시합니다. 테스트는 가짜 DB를 쓰므로 운영 DB에 접속하지 않습니다.

헬스 체크와 앱 구동에 필요한 코드 외에는 파일별 역할만 주석으로 작성했습니다.
DB 연동 시 PyMySQL과 SQLAlchemy Core를 사용합니다. 서비스가 `engine.begin()`으로
트랜잭션을 열고 같은 연결을 각 Repository에 전달합니다.


## 상품 검색 API의 Elasticsearch 연결

판매 페이지의 메인 검색은 `GET /api/v1/user/search/storefront/products`를 사용합니다. 이 경로의 기본값은 MariaDB이며, `PRODUCT_SEARCH_BACKEND=elasticsearch`를 설정하면 ES를 사용합니다. 매장 재고와 상품 Q&A의 `/api/v1/user/search/products`는 MariaDB를 사용합니다. ES 결과는 기존 `items` 상품 카드 형식으로 변환하고, 현재 페이지의 최신 온라인 재고를 MariaDB에서 읽습니다.

ES 사용 시 `.env`에 `ELASTICSEARCH_URL`, `ELASTICSEARCH_USERNAME`, `ELASTICSEARCH_PASSWORD`, `ELASTICSEARCH_CA_CERT`, `ELASTICSEARCH_PRODUCT_INDEX`를 설정합니다. `ELASTICSEARCH_PRODUCT_INDEX`에는 상품 1건당 문서 하나가 색인된 검증된 인덱스 또는 조회 별칭의 이름을 지정합니다. 원본 자격증명과 CA 인증서는 Git에 넣지 않습니다. ES 오류·부분 응답·타임아웃은 503으로 표시합니다. `from + size`가 10,000을 넘으면 400입니다. 기존 MariaDB 결과와 ID·정렬·건수를 비교한 뒤에만 ES 설정을 활성화합니다.

## 상품정보 제공고시 데이터

`sql/modules/product_disclosures.sql`은 `products.product_id`와 1:1로 연결되는 `product_disclosures` 테이블을 정의합니다. `python -m scripts.generate_product_disclosures`는 현재 상품 수를 읽고 생성 대상을 미리 보여줍니다. `--apply`를 붙이면 테이블을 만들고 아직 제공고시가 없는 상품만 채웁니다. 기존 행은 덮어쓰지 않습니다. `origin` 컬럼을 추가할 때 있던 고시 2,418건은 스크립트가 만든 값이지만 요청에 따라 `ADMIN`으로 두었습니다. 이후 스크립트가 새로 만드는 고시는 `GENERATED`, 관리자가 등록 화면에서 입력한 고시는 `ADMIN`이며, 쇼핑몰은 `ADMIN`이 아닌 고시에만 예시 안내를 표시합니다.

상품 카테고리와 상품명에서 제품 유형을 판별해 용량·사용법·전성분을 구성합니다. 동일 브랜드의 책임판매업자와 상담 전화번호는 고정되고 제조업자는 최대 두 곳으로 제한됩니다. 뷰티소품에는 화장품 전성분 대신 해당 없음 값을 사용합니다. 생성값은 화면용 데이터이며 실제 제조사·전성분 확인 자료가 아닙니다.
