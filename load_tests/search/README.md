# 상품 검색 부하테스트 (MariaDB)

`GET /api/v1/user/search/products`에 화면이 실제로 보내는 요청을 섞어 보냅니다. 읽기 요청만 보내며 로그인은 필요 없습니다.

운영 판매 도메인에서 측정한 MariaDB·ES 처리량, 응답 시간과 재현 명령은 [운영 상품 검색 부하테스트 보고서](../../docs/rdb_search_load_test.md)에 있습니다.

## 실행

`load_tests/`에서 실행합니다. 아래는 승인된 테스트 대상에 대한 예시입니다. 운영 판매 사이트의 측정은 합의한 시간과 상한에서 보고서의 도메인·중단 기준을 사용합니다. 운영 데이터로 로컬에서 재현할 때는 [카탈로그 복제 스크립트](copy_catalog_snapshot.py)를 사용할 수 있습니다.

```powershell
# 1. 동작 확인: 1명, 30초
.venv\Scripts\locust -f search/locustfile.py --host http://127.0.0.1:38172 --headless --only-summary -u 1 -t 30s

# 2. 단계별 측정: 1 → 5 → 10 → 20 → 30명, 약 10분
.venv\Scripts\locust -f search/locustfile.py,common/step_load.py --host http://127.0.0.1:38172 --headless --only-summary
```

단계별 측정이 끝나면 `results/search_<시각>.csv`가 생깁니다. 중단 기준을 넘으면 일찍 끝납니다.

## ES와 비교하는 MariaDB 메인 검색

`--storefront-only`를 추가하면 기본 검색, 분류·혜택, 가격순 2페이지, 결과 없음의 네 시나리오만 실행합니다. 검색어와 상대 가중치는 ES 메인 검색 측정과 동일합니다. 운영 FastAPI의 기존 MariaDB 검색 경로를 호출하며, 판매 사이트가 실제 고객에게 사용하는 ES 검색 설정은 유지합니다. [운영 재측정 조건](../../docs/rdb_search_load_test.md#비교-조건)

## 시나리오

요청 사이에 1–3초 쉽니다. 검색어는 `keywords.csv`에서 무작위로 고릅니다. 비율은 실제 검색 로그가 없어 정한 가정입니다.

| 이름 | 내용 | 비율 |
| --- | --- | ---: |
| `search_basic` | 브랜드·상품명 검색, 인기순 | 45% |
| `search_category_flag` | 분류와 혜택을 함께 검색 | 20% |
| `search_page_sort` | 낮은 가격순 2페이지 | 15% |
| `search_stock_lookup` | 매장 재고 찾기의 상품 검색 | 10% |
| `search_name_only` | 상품 Q&A의 상품 선택 (분류·혜택 제외) | 5% |
| `search_no_result` | 결과가 없는 검색어 | 5% |

HTTP 200이어도 응답 형식이 다르거나 검색 결과 유무가 예상과 다르면 실패로 집계합니다.
상품 데이터가 바뀌어 결과가 없어진 검색어는 `keywords.csv`에서 바꿉니다. `many_results`에는 결과가 41건 이상인 검색어만 넣습니다.

## 결과 보기

- 실행 중에는 `--headless --only-summary`를 `--autostart --web-host 127.0.0.1 --web-port 8089`로 바꿔 [Locust 웹 화면](http://127.0.0.1:8089)에서 요청 수·실패 수·응답 시간·처리량을 볼 수 있습니다.
- 테스트가 끝나면 준비 시간을 제외한 단계별 수치를 `load_tests/results/search_<시각>.csv`에서 확인합니다.
- `전체` 행의 사용자 수가 늘어도 `rps`가 늘지 않고 `p95_ms`만 커지면 그 단계가 처리 한계입니다.
- `search_basic`과 `search_name_only`의 차이로 분류·혜택 조건의 비용을 볼 수 있습니다.
- 비율이 낮은 시나리오는 요청 수가 적으므로 `requests`를 함께 보고 판단합니다. 비교용 측정은 3회 반복합니다.
- 30초 부근에서 `HTTP 500`이 나오면 DB 커넥션 풀 대기 시간 초과를 의심하고 FastAPI 로그를 확인합니다.
- 측정하는 동안 FastAPI와 MariaDB 서버의 CPU를 `top`으로 함께 기록합니다.

## 판매 페이지 메인 검색 (Elasticsearch)

`--storefront-es`를 추가하면 `/api/v1/user/search/storefront/products`만 측정합니다. 브랜드·상품명, 분류·혜택, 가격순 2페이지, 결과 없음은 기존 검색어와 옵션을 사용합니다. 매장 재고와 상품 Q&A는 운영에서 MariaDB를 쓰므로 이 측정에서는 제외합니다. 두 메인 검색 옵션을 모두 생략하면 기존 MariaDB 혼합 시나리오가 실행됩니다.

브라우저 측정에도 `--search-path /api/v1/user/search/storefront/products`를 넘겨 새 검색 경로의 응답만 기록합니다.

운영 측정 조건과 재현 명령은 [ES 메인 검색 부하테스트 보고서](../../docs/es_search_load_test.md)에 있습니다.
