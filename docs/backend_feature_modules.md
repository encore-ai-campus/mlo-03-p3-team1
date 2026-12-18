# 백엔드 기능 모듈 분리 가이드 (물류 네트워크 · 데이터 분석)

> 작성일: 2026-12-18
> 대상: Level 1. 전국 물류 네트워크(개발자 A), Level 4. 데이터 분석(개발자 B)

두 기능은 하나의 FastAPI 앱(`backend/app`)에서 함께 동작합니다.
서로의 작업에 영향을 주지 않도록 **파일 소유권**, **import 경계**, **공통 계약**을 정합니다.

## 1. 파일 소유권

| 계층 | 기능 A: 물류 네트워크 | 기능 B: 데이터 분석 |
| --- | --- | --- |
| API | `app/api/admin/logistics_network.py` | `app/api/admin/analytics.py` |
| 스키마 | `app/schemas/admin/logistics_network.py` | `app/schemas/admin/analytics.py` |
| 서비스 | `app/services/admin/logistics_network_service.py` | `app/services/admin/analytics_service.py` |
| Repository | `app/repositories/logistics_network_repository.py` | `app/repositories/analytics_repository.py` |
| SQL (테이블 초안) | `backend/sql/modules/logistics_network.sql` | `backend/sql/modules/analytics.sql` |
| 테스트 | `backend/tests/admin/test_logistics_network.py` | `backend/tests/admin/test_analytics.py` |
| API 경로 | `/api/v1/admin/logistics-network/*` | `/api/v1/admin/analytics/*` |

- 각 개발자는 **자기 소유 파일만** 수정합니다. 엔드포인트 추가도 소유 파일 안에서만 합니다.
- 파일이 커지면 같은 이름의 패키지(예: `app/services/admin/logistics_network/`)로 나눠도 됩니다. 이때 경계 테스트의 파일 목록도 함께 수정합니다.

## 2. 공통 계층 (함께 소유)

아래 파일은 두 기능이 함께 사용합니다. 수정할 때는 PR에서 **두 개발자 모두의 리뷰**를 받습니다.

| 파일 | 역할 |
| --- | --- |
| `app/main.py`, `app/api/router.py` | 앱 생성, 예외 처리기·라우터 등록 |
| `app/api/admin/router.py` | 두 기능 라우터 등록 (이미 등록되어 있어 보통 수정할 일이 없습니다) |
| `app/core/config.py` | 환경변수 설정 (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`) |
| `app/core/exceptions.py` | `AppException`, `InvalidRequestException`(400), `NotFoundException`(404), `ConflictException`(409) |
| `app/common/response.py` | 공통 성공 응답 `ApiResponse`, `ok()` |
| `app/database/connection.py`, `dependencies.py` | MariaDB 엔진(지연 생성), `get_db_engine` 의존성 |
| `backend/tests/conftest.py` | `client`, `fake_engine` 픽스처 |

## 3. import 경계

- 기능 A 파일은 기능 B 파일을 import하지 않습니다. 반대도 같습니다.
- 두 기능은 **공통 계층**(`core`, `common`, `database`)과 **DB 테이블**로만 연결됩니다.
- `backend/tests/test_module_boundaries.py`가 이 규칙을 검사합니다. 위반하면 테스트가 실패합니다.

### 데이터 분석이 물류 네트워크 데이터를 쓰는 방법

- 데이터 분석은 물류 네트워크의 서비스를 호출하지 않고, `analytics_repository.py`에서 해당 테이블을 **읽기 전용(SELECT)** 으로 조회합니다.
- 센터는 `center_id` 같은 식별자 값으로만 참조합니다. 물류 네트워크의 스키마 클래스를 가져다 쓰지 않습니다.
- 기능 A가 테이블 구조(컬럼명 등)를 바꾸면 기능 B의 집계 SQL이 깨질 수 있습니다. 테이블을 바꾸는 PR에는 기능 B 개발자를 반드시 리뷰어로 지정합니다.

## 4. 계층 규칙 (`backend/AGENTS.md`와 동일)

```
API(라우터) → 서비스 → Repository → MariaDB
```

- **API**: 요청 검증과 응답 변환만 합니다. 서비스는 `Depends(get_xxx_service)`로 주입받습니다.
- **서비스**: 업무 규칙을 검사하고 `engine.begin()`으로 트랜잭션을 엽니다. 같은 연결을 Repository에 넘깁니다.
- **Repository**: ORM 없이 `text()`와 바인드 매개변수로 SQL을 실행합니다. 커밋·롤백은 하지 않습니다.
- 오류는 `HTTPException` 대신 `AppException` 계열을 발생시킵니다.

### 응답 형식

```json
// 성공
{ "success": true, "data": { ... }, "message": null }
// 실패
{ "success": false, "error": { "code": "CENTER_NOT_FOUND", "message": "..." } }
```

## 5. 현재 제공 엔드포인트 (골격)

| 메서드 | 경로 | 소유 | 설명 |
| --- | --- | --- | --- |
| GET | `/api/v1/admin/logistics-network/centers?region=` | A | 물류센터 목록 |
| GET | `/api/v1/admin/logistics-network/centers/{center_id}` | A | 물류센터 상세 (없으면 404) |
| GET | `/api/v1/admin/analytics/overview?start_date=&end_date=&center_id=` | B | 기간·센터별 지표 요약 (기간 검증 포함) |

Repository는 ERD 확정 전이라 SQL 없이 빈 결과를 반환합니다(`TODO` 표시).
테이블 생성 SQL은 ERD 확정 후 **팀 승인을 받고** 작성·적용합니다.

## 6. 작업 흐름

1. 이 기본 틀 브랜치가 `main`에 병합된 뒤, 각자 `main`에서 작업 브랜치를 만듭니다.
   - 예: `feature/backend-logistics-network-centers`, `feature/backend-analytics-overview`
2. 자기 소유 파일만 수정하고, 공통 계층 수정은 별도 PR로 분리합니다.
3. 테스트는 `fake_engine` 픽스처와 `monkeypatch`로 Repository를 바꿔 DB 없이 실행합니다.

```sh
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest
```
