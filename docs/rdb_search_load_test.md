# 운영 MariaDB 메인 상품 검색 부하테스트 재측정

2026년 12월 23일 20:45–20:48(KST), [운영 판매 사이트](https://www.omni.o-r.kr/)에서 메인 검색 조건으로 MariaDB 부하를 측정했다. Locust의 테스트 요청은 운영 HAProxy와 FastAPI를 거쳐 MariaDB에서 처리됐다.

| 요청을 보낸 곳 | 운영 API | 검색 엔진 |
| --- | --- | --- |
| Locust 부하테스트 | `GET /api/v1/user/search/products` | MariaDB |
| 실제 판매 페이지 검색창 | `GET /api/v1/user/search/storefront/products` | Elasticsearch |

현재 FastAPI에서 메인 검색 API를 MariaDB로 설정한 경우와 이번 테스트 경로는 모두 같은 `search_product_ids()`를 호출한다. 운영 ES 측정에는 메인 검색 API인 `/api/v1/user/search/storefront/products`를 사용했다. 두 측정의 API 경로와 실행 시각은 다르며, 이번 재측정은 고객 브라우저의 화면 표시 시간이 아닌 API 응답을 비교한다.

## 비교 조건

| 항목 | MariaDB·ES 공통 조건 |
| --- | --- |
| 대상 | 상품명·브랜드명, 분류명·혜택, 가격순 2페이지, 결과 없음 |
| 상대 가중치 | 기본 45, 분류·혜택 20, 가격순 2페이지 15, 결과 없음 5 |
| 검색어·부하 도구 | 같은 `keywords.csv`, Locust 2.48.0, 난수 시드 2416 |
| 제외 | 성분, 매장 재고, 상품 Q&A 검색 |
| 부하 단계 | 1 → 10 → 30 → 60 → 120 → 240 → 360 → 600명 예정 |
| 집계 시간 | 단계당 45초, 최초 12초 제외, 나머지 33초의 완료 요청 집계 |
| 사용자 간격 | 이전 응답 완료 후 1–3초 대기 |
| 중단 기준 | p95 30초 초과 또는 실패율 5% 초과 시 다음 단계 생략, 5xx·408·429·전송 오류 즉시 종료 |

원본 CSV는 밀리초를 사용하고, 보고서에서는 p50·p95·p99를 초로 환산한다. ES 수치는 [ES 메인 검색 테스트](https://github.com/encore-ai-campus/mlo-03-p3-team1/pull/147)를 사용했다.

## MariaDB 결과와 ES 비교

| 가상 사용자 | MariaDB 완료 요청 | MariaDB RPS | MariaDB p50(초) | MariaDB p95(초) | MariaDB p99(초) | ES RPS | ES p95(초) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 9 | 0.27 | 0.966 | 1.015 | 1.015 | 0.42 | 0.264 |
| 10 | 34 | 1.03 | 7.763 | 8.573 | 8.717 | 4.64 | 0.275 |
| 30 | 38 | 1.15 | 24.997 | 28.446 | 28.630 | 14.52 | 0.120 |

- 1·10·30명 단계의 집계 구간에서 MariaDB 요청 81건이 완료됐고 실패는 0건이었다.
- 60명 단계에서 약 40초 동안 HTTP 응답을 받지 못한 `ReadTimeout`이 발생해 종료 규칙이 작동했다. 종료 전후 기록된 해당 단계의 HTTP 200은 44건, 전송 실패는 16건이었다. 33초 집계를 완료하지 않은 60명 단계는 위 처리량 표에서 제외했다. ES는 60명에서 28.91 RPS와 p95 0.170초를 기록했다.
- MariaDB의 120명 이상 단계는 실행하지 않았다. ES는 예정된 600명 단계까지 완료했다.
- 부하 종료 후 `라운드랩 독도`를 다시 조회해 운영 ES와 MariaDB 경로 모두 HTTP 200과 상품 13건을 반환하는 것을 확인했다. 후속 단건 조회의 응답 시간은 ES 0.254초, MariaDB 1.106초였다.

## 재현 방법

운영에서 합의한 시간과 부하 상한으로 실행한다. `--storefront-only`를 사용하면 메인 검색 네 시나리오만 실행한다.

```powershell
# 저장소 루트
.\.venv\Scripts\python.exe -m pip install -r load_tests/requirements.txt
$env:PYTHONUTF8 = '1'
$env:SEARCH_PROD_RESULT_DIR = (New-Item -ItemType Directory -Force (
    Join-Path (Get-Location).Path ('load_tests/results/rdb_main_prod_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
)).FullName
Push-Location load_tests
..\.venv\Scripts\python.exe -c "import random; random.seed(2416); from locust.main import main; main()" `
    -f search/locustfile.py,common/step_load.py,search/production_guard.py `
    --host https://www.omni.o-r.kr --headless --only-summary --storefront-only `
    --stage-users 1,10,30,60,120,240,360,600 --stage-seconds 45 --warmup-seconds 12 --stop-p95-ms 30000 --stop-fail-pct 5
Pop-Location
```
