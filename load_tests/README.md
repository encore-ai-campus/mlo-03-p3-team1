# 부하테스트

테스트 대상마다 폴더를 하나씩 두고, 단계별 부하와 집계는 `common/`을 함께 씁니다.

| 경로 | 설명 |
| --- | --- |
| [search/](search/README.md) | 쇼핑몰 상품 검색 |
| `common/step_load.py` | 사용자 수를 단계별로 늘리고 단계마다 결과를 집계 |
| `results/` | 실행 결과 CSV (Git에 올리지 않음) |

## 설치 (Windows PowerShell)

```powershell
cd load_tests
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## 단계별 부하 옵션

| 옵션 | 기본값 | 설명 |
| --- | --- | --- |
| `--stage-users` | `1,5,10,20,30` | 단계별 동시 사용자 수 |
| `--stage-seconds` | `120` | 단계당 시간(초) |
| `--warmup-seconds` | `30` | 단계마다 집계에서 뺄 앞부분(초) |
| `--stop-fail-pct` | `5` | 단계 실패율(%)이 넘으면 다음 단계를 실행하지 않음 |
| `--stop-p95-ms` | `10000` | 단계 p95(ms)가 넘으면 다음 단계를 실행하지 않음 |

중단 기준은 각 단계가 끝날 때 확인합니다. 바로 멈추려면 `Ctrl+C`를 누릅니다.

## 새 부하테스트 추가

1. `load_tests/<대상>/locustfile.py`에 시나리오를 작성합니다.
2. `locust -f <대상>/locustfile.py,common/step_load.py`로 실행합니다. 결과는 `results/<대상>_<시각>.csv`에 저장됩니다.

## 주의

- API 서버나 DB 서버가 아닌 PC에서 실행합니다.
- 같은 서버와 DB를 쓰는 팀원의 작업도 느려지므로 실행 전에 알립니다.
- 측정 중에는 배포하지 않습니다.
