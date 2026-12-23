# 운영 판매 페이지 Elasticsearch 메인 검색 부하테스트

2026년 12월 23일 20:29–20:35(KST), 실제 운영 도메인 `https://www.omni.o-r.kr/`에서 판매 페이지 메인 검색을 측정했다. `GET /api/v1/user/search/storefront/products`는 Elasticsearch에서 상품을 찾고, 응답에 필요한 현재 온라인 재고를 MariaDB에서 읽는다. 매장 재고 찾기와 상품 Q&A의 상품 검색은 이번 측정에서 제외했다.

## 측정 조건

| 항목 | 설정 |
| --- | --- |
| 요청 경로 | 운영 판매 도메인 → HAProxy → FastAPI Green → Elasticsearch 9.6.0 |
| 상품 인덱스 | `omni-products-projection-417a1dff40e2`, 상품 2,418건 |
| 부하 도구 | Windows PC의 Locust 2.48.0, 난수 시드 2416 |
| 요청 유형 | 기본 검색 45, 분류·혜택 20, 가격순 2페이지 15, 결과 없음 5의 상대 비중 |
| 부하 단계 | 1 → 10 → 30 → 60 → 120 → 240 → 360 → 600명 예정 |
| 단계 시간 | 45초 중 앞 12초를 집계에서 제외, 사용자별 요청 간 1–3초 대기 |
| 중단 기준 | 단계 p95 30초 초과 또는 실패율 5% 초과 시 다음 단계 생략, 5xx·408·429·전송 오류 발생 시 즉시 종료 |

처리량은 준비 시간을 뺀 33초 안에 완료한 요청 수를 33으로 나눈 값이다. 단계 종료 시점에 진행 중인 요청은 완료 처리량에 넣지 않는다. 화면 표시 시간은 브라우저에서 검색을 제출한 시점부터 첫 상품 카드가 보이기까지다.

성분명은 이번 부하 요청 목록에 포함되지 않았다. 운영 API 단건 조회로 `판테놀`의 검색 결과 1,719건을 확인했다.

[기존 MariaDB 측정](rdb_search_load_test.md)에는 매장 재고와 상품 Q&A 검색도 포함돼 있다. 검색어·단계 길이·중단 기준은 이번과 같지만 요청 구성이 달랐으므로, 두 실측으로 검색 엔진의 직접 성능 배수를 계산하지 않는다. 직접 비교할 때는 MariaDB도 메인 검색 4종만 같은 상대 비중으로 측정한다.

## 운영 검색 API 실측

| 가상 사용자 | 완료 요청 | 실패 | 초당 완료(RPS) | p50(초) | p95(초) | p99(초) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 14 | 0 | 0.42 | 0.167 | 0.264 | 0.264 |
| 10 | 153 | 0 | 4.64 | 0.168 | 0.275 | 0.427 |
| 30 | 479 | 0 | 14.52 | 0.081 | 0.120 | 0.151 |
| 60 | 954 | 0 | 28.91 | 0.093 | 0.170 | 0.272 |
| 120 | 1,614 | 0 | 48.91 | 0.392 | 0.924 | 1.134 |
| 240 | 2,217 | 0 | 67.18 | 1.444 | 2.809 | 3.063 |
| 360 | 2,426 | 0 | 73.52 | 2.900 | 3.306 | 3.783 |
| 600 | 2,279 | 0 | 69.06 | 6.171 | 9.156 | 9.630 |

- 단계별 집계 구간에서 완료된 10,136건 중 실패는 0건이었다. 준비 구간을 포함한 Locust 전체 결과도 13,764건 중 실패 0건이었다.
- 360명에서 가장 높은 완료 처리량인 **73.52 RPS**를 기록했다. 600명에서는 **69.06 RPS**로 낮아졌고, p95는 **3.306초에서 9.156초**로 늘었다.
- 예정된 600명 단계까지 완료했다. 부하 종료 후 운영 판매 검색이 HTTP 200을 반환하고 상품·재고가 응답에 포함된 것을 확인했다.

## 판매 페이지 표시 시간

Chrome 159.0.8154.113, 화면 크기 1366×900에서 `라운드랩 독도`, `더모코스메틱 쿠폰`, `클렌징`을 사용했다. 7건 모두 검색을 제출한 부하 단계가 종료되기 전에 상품 카드가 표시됐다.

| 검색 제출 시 가상 사용자 | 표본 수 | 브라우저 API 중앙값(초) | 검색 제출 → 첫 카드 중앙값(초) | 첫 카드 표시 범위(초) |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 4 | 0.145 | 0.193 | 0.165–0.243 |
| 30 | 2 | 0.092 | 0.138 | 0.129–0.147 |
| 60 | 1 | 0.113 | 0.129 | 0.129 |

## 재현 명령

```powershell
# 저장소 루트. 운영에서 합의한 시간과 부하 상한을 사용한다.
$env:PYTHONUTF8 = '1'
$env:SEARCH_PROD_RESULT_DIR = (New-Item -ItemType Directory -Force (
    Join-Path (Get-Location).Path ('load_tests/results/es_prod_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
)).FullName
Push-Location load_tests
..\.venv\Scripts\python.exe -c "import random; random.seed(2416); from locust.main import main; main()" `
    -f search/locustfile.py,common/step_load.py,search/production_guard.py `
    --host https://www.omni.o-r.kr --headless --only-summary --storefront-es `
    --stage-users 1,10,30,60,120,240,360,600 --stage-seconds 45 --warmup-seconds 12 `
    --stop-p95-ms 30000 --stop-fail-pct 5
Pop-Location
```

Chrome에서 같은 검색어의 화면 표시 시간을 따로 기록하려면 저장소 루트에서 아래 명령을 실행한다.

```powershell
.\.venv\Scripts\python.exe load_tests/search/measure_browser_search.py `
    --url https://www.omni.o-r.kr/ --search-path /api/v1/user/search/storefront/products `
    --samples 3 --output load_tests/results/es_browser_search.json
```
