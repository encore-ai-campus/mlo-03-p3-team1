# 운영 판매 사이트 상품 검색 부하테스트와 Elasticsearch 도입 근거

2026년 12월 23일 14:37–14:41(KST), 운영 판매 사이트 `https://www.omni.o-r.kr/`에 직접 접속해 상품 검색을 측정했습니다. Locust는 같은 도메인의 `GET /api/v1/user/search/products`를 호출했고, Chrome은 운영 판매 화면에서 검색창을 사용했습니다. **30명에서 최고 1.58 RPS, 60명에서 p95 38.963초**를 기록했고, p95 중단 기준을 넘어 120명 이상은 실행하지 않았습니다. [판매 화면](../frontend/shop/src/views/BeautyShop.vue) · [검색 API](../backend/app/api/user/router.py)

## 측정 조건

| 항목 | 설정 |
| --- | --- |
| 측정 경로 | 운영 판매 도메인 → HAProxy → 운영 FastAPI → 운영 MariaDB |
| 데이터 및 DB | 실제 판매 상품 2,418개, 운영 MariaDB 10.11.14 |
| 부하 발생기 | 운영 서버와 분리된 Windows PC의 Locust 2.48.0 |
| 요청 유형 | 기본 검색 45%, 분류·혜택 20%, 가격순 2페이지 15%, 매장 재고 상품 검색 10%, Q&A 상품 선택 5%, 결과 없음 5% |
| 단계 | 1 → 10 → 30 → 60 → 120 → 240 → 360 → 600명 예정, 단계당 45초 중 앞 12초 제외, 사용자별 검색 간 1–3초 대기 |
| 중단 기준 | 완료 단계의 p95가 30초 초과 또는 실패율이 5% 초과이면 다음 단계 생략, 5xx·408·429·전송 오류 발생 시 즉시 종료 |
| 브라우저 | Chrome 159.0.8154.113, 1366×900. 검색 제출부터 첫 상품 카드 표시까지 측정 |
| 범위 | 판매 사이트 상품 검색. 상품 상세 페이지는 별도 측정 |

RPS는 준비 시간을 제외한 33초에 완료된 요청 수를 33초로 나눈 값입니다. Locust 사용자는 받은 응답을 기다린 후 다음 요청을 보냅니다. 이를 통해 이번 부하의 완료 처리량을 확인할 수 있습니다. [검색 시나리오](../load_tests/search/locustfile.py)

## 운영 상품 검색 API 실측

| 가상 사용자(명) | 완료 요청(건) | 초당 완료(RPS) | p50(초) | p95(초) | p99(초) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 10 | 0.30 | 0.750 | 0.856 | 0.856 |
| 10 | 50 | 1.52 | 5.408 | 6.572 | 6.731 |
| 30 | 52 | 1.58 | 18.160 | 20.305 | 21.019 |
| 60 | 49 | 1.48 | 27.544 | 38.963 | 39.331 |

- 10명에서 30명으로 늘렸을 때 처리량은 **1.52 RPS에서 1.58 RPS로 3.9%** 늘었고 p95는 **6.572초에서 20.305초로 3.1배** 늘었습니다. 30명에서 60명으로 올렸을 때는 처리량이 **1.48 RPS**로 낮아졌습니다. 이번 조건에서 10명 이후 처리량 증가가 둔해졌습니다.
- 60명 단계에서 p95가 **38.963초**로 중단 기준 30초를 넘었습니다. 집계 구간에 완료된 **161건 중 실패는 0건**이었습니다. 종료 시점에 진행 중이던 요청은 이 수치에서 제외됩니다. 종료 후 운영 검색이 HTTP 200으로 응답하는 것을 확인했습니다.
- 최고 **1.58 RPS**는 운영에서 이 검색 시나리오를 한 차례 실행했을 때 관측한 최고 완료 처리량입니다. 120명 이상 단계나 다른 엔드포인트의 처리량은 별도 검증이 필요합니다.

올리브영 규모를 참고한 목표는 평시 피크 약 **61 RPS**, 세일 피크 약 **305 RPS**였습니다. 와이즈앱 표본 조사에서 집계한 2026년 11월 월간 활성 이용자 1,098만 명에 일 방문율 10%, 방문당 검색 2회, 피크 1시간 집중도 10%, 세일 배수 5를 가정해 계산했습니다. [와이즈앱 조사 보도](https://www.news1.kr/industry/distribution/6394588)

## 운영 판매 화면 표시 시간

Chrome에서 `라운드랩 독도`, `더모코스메틱 쿠폰`, `클렌징`을 검색했습니다. 결과 카드의 최초 표시에 필요한 API 대기·응답 처리·화면 갱신을 포함합니다. 브라우저에서 완료한 검색 7건은 결과가 표시되기까지 걸린 시간을 모두 기록하고, 검색을 제출할 당시의 부하 단계로 분류했습니다. [브라우저 측정 스크립트](../load_tests/search/measure_browser_search.py)

| 제출 당시 부하 | 완료 표본 | 단계 종료 후 표시 | 브라우저 API 중앙값 | 검색 제출 → 카드 표시 중앙값 | 표시 시간 범위 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10명 | 4 | 1 | 5.579초 | 5.630초 | 5.435–6.632초 |
| 30명 | 2 | 1 | 18.313초 | 18.341초 | 18.011–18.671초 |
| 60명 | 1 | 1 | 37.834초 | 37.843초 | 37.843초 |

단계 종료는 Locust가 해당 사용자 수로 신규 요청을 보내는 45초 구간의 끝을 뜻합니다. 60명 표본은 **14:40:27.066에 검색을 제출**했고, Locust는 **14:40:59.992에 부하를 종료**했으며, 카드는 **14:41:04.909에 표시**됐습니다(KST). 검색은 60명 단계에서 제출했으므로 사용자 체감 시간 **37.843초**를 그 단계에 포함했습니다. 위의 Locust 처리량과 API 백분위는 각 단계의 33초 집계 구간 안에서 완료된 요청을 기준으로 합니다.

## 운영 MariaDB 병목 근거

부하 중 2초 간격으로 운영 MariaDB의 실행 중 쿼리를 관측했습니다. `SHOW EXPLAIN FOR`로 실제 처리 중이던 전체 건수와 페이지 ID 조회의 계획을 확보했습니다. 두 계획 모두 상품 테이블에서 `type=ALL`, `key=NULL`을 나타냈고, 페이지 ID 조회에는 `Using filesort`도 표시됐습니다. 10명 단계에서는 두 유형을 합쳐 한 시점에 최대 10개가 실행 중이었고, 30명과 60명에서는 각각 최대 15개를 관측했습니다. [MariaDB SHOW EXPLAIN 문서](https://mariadb.com/kb/en/show-explain/)

부하 종료와 검색 API 정상 응답을 확인한 뒤 운영 DB에서 같은 SQL에 `ANALYZE FORMAT=JSON`을 실행했습니다. 각 문장의 단건 실행 시간 3회 중앙값입니다. HTTP 전달과 부하 중 대기 시간은 이 표의 측정 범위 밖입니다. [MariaDB 실행 계획 지표](https://mariadb.com/docs/server/reference/sql-statements/administrative-sql-statements/analyze-and-explain-statements/analyze-format-json)

| 검색 조건 | 일치 상품 | 전체 건수(ms) | 페이지 ID(ms) | 상품 정보(ms) | 진열 분류(ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 라운드랩 독도, ID순, 분류·혜택 포함 | 13 | 354.321 | 341.961 | 2.823 | 0.062 |
| 라운드랩 독도, ID순, 브랜드·상품명만 | 13 | 4.417 | 4.392 | 2.788 | 0.064 |
| 더모코스메틱 쿠폰, ID순 | 48 | 341.682 | 336.005 | 8.760 | 0.138 |
| 결과 없음, ID순 | 0 | 313.622 | 335.242 | — | — |

두 매칭 쿼리의 `r_rows`는 각 사례에서 **2,418행씩**이었습니다. 결과가 0건이어도 전체 건수와 페이지 ID를 구하는 두 쿼리가 합계 **4,836개 상품 행**을 읽었습니다. 같은 검색어와 ID순에서 분류·혜택을 포함하면 두 쿼리 중앙값의 합이 **696.282ms**, 브랜드·상품명만 검색하면 **8.809ms**였습니다. 두 경우 모두 13개가 일치했고 모두 상품 전체를 읽었으므로, 이 비교에서는 **읽는 행의 개수와 함께 행마다 수행하는 분류·혜택 조건 평가**가 매칭 비용을 크게 늘렸습니다. [MariaDB 상품 검색 쿼리](product_search_queries.md)

## Elasticsearch 도입 근거

현재 MariaDB는 요청마다 상품명·브랜드·분류·혜택을 정규화하고 `LIKE '%검색어%'`로 비교합니다. 전체 건수와 페이지 ID를 계산할 때 같은 부분 일치 조건과 분류 연결을 각각 확인합니다. 운영 실측에서 부하가 증가할 때 이 두 조회가 동시에 쌓였고, 단건 분석에서도 이 두 조회가 검색 SQL 시간의 대부분을 차지했습니다. [MariaDB LIKE 문서](https://mariadb.com/docs/server/reference/sql-functions/string-functions/like)

Elasticsearch에서는 상품 ID당 문서 한 개에 상품명·브랜드·분류·혜택을 정리하고, 2–12글자 n-gram을 역색인에 등록합니다. 요청 시에는 검색 토큰으로 일치한 문서 목록을 찾아 교집합을 계산하고, 그 결과를 정렬하고 페이지로 나눕니다. MariaDB는 상품 원본과 실시간 온라인 재고를 담당합니다. 검색어가 1글자이거나 13글자 이상이면 현재 설계는 `wildcard`를 사용하므로 이 경로도 따로 검증합니다. [Elastic 역색인 문서](https://www.elastic.co/docs/reference/elasticsearch/mapping-reference/doc-values) · [Elastic n-gram 문서](https://www.elastic.co/docs/reference/text-analysis/analysis-ngram-tokenizer) · [프로젝트 설계](elasticsearch_product.md)

Elasticsearch는 같은 상품으로 결과 ID·순서·전체 건수를 대조하고, 운영에서 같은 시나리오와 중단 기준으로 API RPS·p95·p99·실패율과 첫 카드 표시 시간을 다시 측정합니다. 위 표는 운영 MariaDB 기준선입니다.

## 실행과 결과 확인

팀과 합의한 운영 테스트 시간·상한에서만 실행합니다. 운영 사이트와 DB의 설정을 변경할 필요는 없습니다.

```powershell
# 저장소 루트
.\.venv\Scripts\python.exe -m pip install -r load_tests/requirements.txt playwright==1.57.0
$env:PYTHONUTF8 = '1'
$env:SEARCH_PROD_RESULT_DIR = (New-Item -ItemType Directory -Force (
    Join-Path (Get-Location).Path ('load_tests/results/prod_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
)).FullName
Push-Location load_tests
..\.venv\Scripts\python.exe -c "import random; random.seed(2416); from locust.main import main; main()" `
    -f search/locustfile.py,common/step_load.py,search/production_guard.py `
    --host https://www.omni.o-r.kr --headless --only-summary `
    --stage-users 1,10,30,60,120,240,360,600 --stage-seconds 45 --warmup-seconds 12 --stop-p95-ms 30000
Pop-Location
```

웹으로 실시간 통계를 확인하려면 `--headless --only-summary`를 `--autostart --web-host 127.0.0.1 --web-port 8089`로 바꾸고 [Locust 웹 화면](http://127.0.0.1:8089)을 엽니다. 준비 시간을 제외한 단계별 집계는 `load_tests/results/search_<시각>.csv`에 저장됩니다. `http_samples.csv`는 요청별 기록이며, 즉시 중단 조건에 걸리면 `stop_reason.txt`도 저장됩니다. [Locust 실행 옵션](https://docs.locust.io/en/stable/configuration.html#command-line-options)

Chrome 표시 시간은 별도 PowerShell에서 측정합니다. 각 표본은 JSON의 `submitted_at_ms`로 Locust 단계와 대조할 수 있습니다.

```powershell
# 저장소 루트, Chrome 설치 필요
.\.venv\Scripts\python.exe load_tests/search/measure_browser_search.py `
    --url https://www.omni.o-r.kr/ --samples 3 --output load_tests/results/browser_search.json
```
