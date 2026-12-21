## 백엔드 README.md 파일 1 (Blue 배포 머지 테스트, SCM Jenkinsfile)
# FastAPI 백엔드

HAProxy가 사용하는 `GET /health`는 DB 연결 없이 FastAPI가 요청에 응답하는지 확인합니다.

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

### 사용자 매장 재고 조회

MariaDB의 `warehouse`와 `warehouse_stock`이 준비된 환경에서 백엔드의 `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`를 설정합니다. 기존 DB 연결을 재사용하며 두 테이블에 대한 읽기 권한이 필요합니다.

| GET 경로 | 반환 데이터 |
| --- | --- |
| `/api/v1/user/store-stock/stores` | 오프라인 매장의 코드, 이름, 주소, 권역, 좌표 |
| `/api/v1/user/store-stock/stores/{store_code}` | 상품 ID별 양수 재고. 등록된 오프라인 매장이 아니면 404 |
| `/api/v1/user/store-stock/products/{product_id}` | 오프라인 매장 코드별 양수 재고 |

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
| `app/main.py`, `app/api/router.py` | 앱 생성 및 라우터 등록 |
| `app/api/health.py` | HAProxy 헬스 체크 |
| `app/api/{user,admin}/` | 사용자와 관리자 API |
| `app/schemas/{user,admin}/` | Pydantic 요청 및 응답 검증 |
| `app/services/{user,admin,shared}/` | 업무 규칙과 트랜잭션, 공통 처리 |
| `app/repositories/` | 사용자와 관리자가 공유하는 SQL |
| `app/database/` | MariaDB 연결 및 커넥션 풀 |
| `app/core/`, `app/middleware/`, `app/common/` | 설정, 인증, 요청 처리 및 공통 도구 |
| `sql/`, `scripts/`, `tests/` | 스키마와 초기 데이터, 더미 데이터 생성, 테스트 |
| `sql/modules/` | 기능 모듈별 테이블 정의 (물류 네트워크, 데이터 분석) |

## 테스트

```sh
python -m pip install -r requirements-dev.txt
python -m pytest
```

`tests/test_module_boundaries.py`는 물류 네트워크와 데이터 분석 모듈이 서로 import하지 않는지 검사합니다.

헬스 체크와 앱 구동에 필요한 코드 외에는 파일별 역할만 주석으로 작성했습니다.
DB 연동 시 PyMySQL과 SQLAlchemy Core를 사용합니다. 서비스가 `engine.begin()`으로
트랜잭션을 열고 같은 연결을 각 Repository에 전달합니다.

