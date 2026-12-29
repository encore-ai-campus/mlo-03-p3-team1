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

FastAPI 서버의 `.env`에 컨슈머와 같은 `MONGO_HOST`, `MONGO_PORT`, `MONGO_DB`, `MONGO_COLLECTION`, `MONGO_AUTH_SOURCE`와 읽기 권한이 있는 `MONGO_USER`, `MONGO_PASSWORD`를 설정합니다. API에는 Kafka 구독 설정이 필요하지 않습니다.

**MongoDB 단독 조회**를 사용하려면 API의 `MONGO_DETAIL_COLLECTION`에 상세 문서를 적재한 기존 컬렉션 이름을 설정하고 재시작합니다. Kafka 원문과 같은 컬렉션을 쓸 수 있습니다. 조회 문서는 `kind=shop_product_snapshot_v1`로 구분하며 숫자 상품 ID와 문자열 `catalog`를 각각 `_id`로 씁니다.

상세 문서의 `snapshot.detail_image_urls` 입력에는 상품 ID를 기준으로 무작위 배정한 MinIO 이미지 묶음의 상대 URL을 저장합니다. 재조회하거나 스냅샷을 갱신해도 같은 상품의 배정이 유지됩니다. 기존 문서는 `backend/`에서 `python -m scripts.backfill_detail_image_urls`로 대상 건수를 확인하고, `--apply`로 적재 후 전수 대조합니다. 무작위로 배정된 이미지는 예시용입니다.

- `GET /api/v1/user/products/{pid}/stats`는 상품 문서 1건에서 기본 정보, 고시, 카테고리, 온라인·매장 재고, 누적 리뷰·찜 집계와 공개 문의를 읽습니다. 응답에 `question_board`, `store_stock`이 포함됩니다. 기존 문서의 `review_board`는 선택 필드입니다. 미등록 상품은 null, MongoDB 연결 장애는 503으로 처리합니다.
- 상세 URL로 처음 들어오면 `GET /api/v1/user/products?detail=true`로 메뉴·추천용 카탈로그와 매장 목록을 MongoDB에서 한 번 읽습니다. 로그인한 회원의 세션·개인화 정보와 주문 처리는 기존 MariaDB를 사용합니다.
- `MONGO_DETAIL_COLLECTION`을 비우고 재시작하면 아래 CDC 조회로 바뀝니다.

**CDC 조회**는 `MONGO_DETAIL_COLLECTION`이 비어 있을 때 사용합니다. 상품이 바뀌면 [Debezium](../infra/kafka_connect/README.md)이 MongoDB에 반영하므로 다시 적재하지 않습니다.

| 데이터 | 읽는 곳 |
| --- | --- |
| 상품명·브랜드·분류·이미지·혜택·수집 평점 | MongoDB `product_cdc`. 읽지 못하면 MariaDB |
| 판매가·정가 | MariaDB. 결제가 확인하는 값과 항상 같게 합니다 |
| 상품정보제공고시 13개 | MongoDB `product_disclosure_cdc`. `origin`과 수정 시각(초 단위)이 원본과 다르거나 읽지 못하면 MariaDB |
| 리뷰 목록·건수·평점 | MongoDB `reviews_cdc` |
| 재고, 누적 리뷰·찜 수, 고시 예시 여부, 문의 목록 | MariaDB |

- 컬렉션은 `MONGO_DB`에서 찾습니다. MongoDB에 상품이 없거나 연결하지 못하면 `stats`는 503 없이 MariaDB 값으로 응답합니다. 연결 장애 때는 제한 시간(2초)만큼 늦어질 수 있습니다.
- **리뷰 목록은 다릅니다.** `reviews_cdc`를 읽지 못하면 MariaDB로 대신하지 않고 503을 돌려줍니다. 상품·고시·재고는 계속 표시되고 리뷰 영역만 오류로 표시됩니다.
- 상품이 있는지는 MariaDB로 판단하므로, 삭제가 MongoDB에 늦게 반영돼도 상세에 나오지 않습니다.
- 응답에 `question_board`, `store_stock`, `examples`가 없어 화면이 문의와 매장 재고를 따로 요청합니다. 리뷰 목록은 두 방식 모두 따로 요청합니다. 시험용 예시 글은 표시되지 않습니다.
- CDC가 멈추면 상품명·이미지 같은 정보와 리뷰 목록이 예전 값에 머뭅니다. 가격과 재고는 영향받지 않습니다. 전환 전에 커넥터 상태를 확인합니다.
- 전환과 되돌리기는 [조회 방식 전환 순서](#조회-방식-전환-순서)를 따릅니다.

**리뷰 원본과 조회 저장소.** 리뷰 등록·수정·삭제는 MariaDB에 기록합니다. 쇼핑몰의 상품 서비스는 Debezium과 Kafka로 동기화된 MongoDB 문서에서 열람 가능한 리뷰 건수, 평균 평점, 최신순 목록을 읽습니다. 이 구조는 원본 쓰기와 상세 화면 조회를 분리합니다.

상품 리뷰 목록은 `GET /api/v1/user/products/{pid}/reviews`에서 조회합니다. MongoDB 설정이 있는 환경은 `MONGO_DB`의 `reviews_cdc`에서 `_id.product_id`로 목록·건수·평점을 조회합니다. 작성 시각과 리뷰 번호 내림차순으로 정렬하며 `limit`과 `offset`으로 페이지를 지정합니다. 응답은 `total`, `average`, `items`이며 CDC 문서에 작성자 이름이 없어 화면에는 회원***로 표시합니다. MongoDB 설정이 없는 SQL 전용 환경은 기존 MariaDB 조회를 사용합니다.

#### 조회 방식 전환 순서

운영 전환이므로 승인을 받고 진행합니다. `.env`는 서버마다 하나이고 그 서버의 8000·8002~8005가 함께 씁니다. 이 설정을 읽는 앱은 상품(8003)과 통합 앱(8000)입니다.
**값을 바꾼 뒤에는 두 앱이 배포나 점검으로 재시작되기만 해도 조회 방식이 바뀝니다.** 전환을 마칠 때까지 백엔드를 배포하지 않습니다.

1. 두 서버의 8003과 8000이 이 조회 방식을 포함한 커밋인지 `/health`의 `revision`으로 확인합니다. 상품·리뷰 Connector와 Task가 `RUNNING`이고 밀린 메시지가 없는지도 확인합니다.
2. `switch_backend_traffic.py --action standby-off`로 상품 서비스의 예비 서버 자동 대기를 끕니다. 명령은 [HAProxy 트래픽 전환](../infra/jenkins/backend/README.md#haproxy-트래픽-전환)을 참고합니다.
3. **예비 서버의 `.env`만** 바꿉니다. 기존 값을 적어 두고 `MONGO_DETAIL_COLLECTION`을 비운 뒤 `omni_product`를 재시작합니다.
4. 두 서버의 8003에 직접 같은 상품을 요청해 비교합니다. 새 방식은 `data.store_stock`이 없습니다. 상품명·가격·재고·고시를 MariaDB와도 대조합니다. 누적 리뷰 수와 고시는 스냅샷이 오래돼 다를 수 있습니다.
5. 예비 서버로 트래픽을 전환하고 오류율, P95, MariaDB의 CPU와 연결 수를 확인합니다. 문제가 있으면 바꾸지 않은 서버로 다시 전환합니다.
6. 이상이 없으면 나머지 서버도 3~4번과 같이 바꿉니다. 8000도 서버마다 재시작해 같은 방식으로 맞춥니다. 요청을 처리하는 8000을 바로 재시작하면 관리자 분석이 잠시 중단되므로 예비 서버부터 하고 트래픽을 전환합니다.
7. 두 서버의 8003과 8000에서 버전과 조회 방식이 모두 같은지 확인한 뒤 `--action standby-on`으로 자동 대기를 다시 켭니다. 이 명령은 버전만 비교하고 조회 방식은 확인하지 않습니다.

**한 서버만 바꾼 상태에서 되돌리기:** 트래픽만 돌리고 끝내면 예비 서버에 바뀐 설정이 남아, 장애 전환이나 재시작 때 조회 방식이 달라집니다. 설정까지 되돌립니다.

1. 상품 서비스의 트래픽을 바꾸지 않은 서버로 돌리고, 바꾼 서버로 요청이 가지 않는지 확인합니다. 자동 대기는 계속 꺼 둡니다.
2. 바꾼 서버의 `.env`에서 `MONGO_DETAIL_COLLECTION`을 적어 둔 원래 값으로 되돌립니다.
3. 그 서버의 `omni_product`를 재시작합니다. 8000도 바뀐 설정으로 시작했다면 재시작합니다. 그 서버의 8000이 요청을 처리하는 중이면 먼저 다른 서버의 8000으로 트래픽을 전환합니다.
4. 두 서버의 8003과 8000, 모두 네 곳에 같은 상품의 `stats`를 직접 요청해 모두 `data.store_stock`이 있는지 확인합니다.
5. 버전과 조회 방식이 모두 같으면 `--action standby-on`으로 상품 서비스의 자동 대기를 켭니다. 8000은 원래 자동 대기를 쓰지 않으므로 켜지 않습니다.

**양쪽을 모두 바꾼 뒤 되돌리기:** [상세 문서를 다시 적재](#상세-문서-적재와-검증)하고 원본과 대조한 다음, 같은 순서로 `MONGO_DETAIL_COLLECTION`을 원래 값으로 되돌립니다. 다시 적재하지 않으면 전환 전의 누락과 불일치가 그대로 돌아옵니다. 적재에 걸리는 시간은 전환 전에 재어 둡니다.

#### 배포 후 상품 상세 조회 확인

아래 1~3번은 MongoDB 단독 조회 기준입니다. CDC 조회에서는 `stats` 응답에 `data.store_stock`이 없는지 확인합니다.

1. 배포 대상 FastAPI에 직접 요청한 뒤 쇼핑몰 운영 주소로 같은 검사를 반복합니다. 두 주소가 서로 다르게 응답하면 HAProxy의 상품 서비스 `product-server` 활성 대상을 확인합니다.
2. 등록된 상품의 `GET /api/v1/user/products/{pid}/stats` 응답에서 `data.question_board`와 `data.store_stock`이 있는지 확인합니다. `data.product`만으로는 혼합 조회와 구분할 수 없습니다.
3. `GET /api/v1/user/products?detail=true` 응답에서 `data.stores`를 확인합니다. 누락됐다면 대상 서버의 `/openapi.json`에서 `GET /api/v1/user/products`에 `detail` 매개변수가 있는지 확인합니다. 매개변수가 없으면 배포 버전을, 있으면 API 프로세스의 `MONGO_DETAIL_COLLECTION` 적용 여부를 점검합니다.

4. 리뷰가 10건 이상인 상품에서 리뷰 API의 총건수·평점을 확인합니다. 10건을 초과하면 다음 페이지를 조회해 마지막 페이지까지 리뷰 번호가 중복되지 않는지 확인합니다.

#### 상세 문서 적재와 검증

백엔드 디렉터리에서 `python -m scripts.snapshot_product_details`로 건수를 미리 확인합니다. 대상 컬렉션 쓰기 권한이 있는 환경에서 `--apply`를 붙이면 MariaDB의 일관된 읽기 전용 시점에서 공개 데이터를 가져와 상품별로 갱신하고 저장 결과를 전수 대조합니다. 기존 Kafka 이벤트는 변경하지 않습니다. 적재 중에는 구버전과 새 버전이 섞일 수 있으므로 부하 측정 전에 완료 여부를 확인합니다.

테스트용 `--examples` 옵션은 [올리브영 상품 상세](https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000211003)의 기획 구성·용량 표시를 참고해 만든 예시 리뷰와 문답을 별도 필드에 넣습니다. 회원 평점·건수에 합산하지 않습니다. 예시를 빼려면 해당 옵션 없이 다시 적재합니다.

상세 스냅샷의 가격·재고·문의 공개 여부를 갱신하려면 재적재가 필요합니다. 상품 리뷰 목록은 별도 CDC 컬렉션을 읽습니다. 원본에서 삭제된 상품 문서는 자동 삭제하지 않습니다. 테스트가 끝나면 기존 모드로 복귀할 수 있습니다.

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
| `sql/modules/` | 기능 모듈별 테이블 정의 (물류 네트워크, 데이터 분석, 모의 결제, 클레임 처리 상태) |

각 서비스 폴더는 `router.py`(API 등록), `main.py`(그 서비스만 실행하는 앱), `api/`, `schemas/`, `services/`, `repositories/`, `tests/`로 이루어집니다.

- 서비스끼리 import하지 않습니다. 함께 쓰는 코드는 `common/`에 두고, `common/`은 `services/`와 `app/`을 import하지 않습니다.
- 운영은 `app.main:app` 하나로 실행합니다. 서비스 하나만 로컬에서 확인하려면 `backend/`에서 `python -m uvicorn services.order.main:app --port 8001`처럼 실행합니다.
- 패키지의 `__init__.py`에는 import를 넣지 않습니다. Kafka 컨슈머 환경에는 FastAPI와 SQLAlchemy가 없습니다.

## 상품 카탈로그 데이터 (올리브영 HAR)

`docs/product_category.txt`의 11개 대분류와 하위 품목에 맞춰 실제 상품 데이터를 넣기 위한 도구입니다.

1. 브라우저 개발자 도구의 Network 탭에서 **Preserve log**를 켜고, 올리브영 하위 카테고리 목록 페이지를 직접 열어 둘러본 뒤 HAR로 저장합니다.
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
