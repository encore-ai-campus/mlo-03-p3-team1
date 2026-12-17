---
name: api-development
description: OMNI FastAPI 엔드포인트 신규 개발 또는 수정, 요청 및 응답 모델 설계, API 오류 처리, 관련 테스트 작성 시 사용한다.
---

# API Development

1. 관련 Issue 및 기존 API 구조를 확인한다.
2. 요청/응답 스키마, 인증 필요 여부, HTTP 상태 코드 및 오류 응답을 정의한다.
3. HAProxy의 /api/ 라우팅 규칙과 실제 API 경로의 호환성을 확인한다.
4. 기존 계층 구조에 맞추어 API, 비즈니스 로직, 데이터 접근 로직을 구현한다.
   - 사용자 API는 `/api/v1/user`, 관리자 API는 `/api/v1/admin`으로 분리한다. 보호된 경로에서 본인 데이터 접근 여부와 관리자 권한을 용도에 따라 검증한다.
   - Router는 Pydantic으로 입출력을 검증하고 Service를 호출한다.
   - Service는 원자적으로 처리할 변경을 `engine.begin()`으로 묶고 모든 Repository에 같은 Connection을 전달한다.
   - Repository는 SQLAlchemy `text()`와 바인딩 파라미터로 SQL을 직접 실행한다. ORM과 개별 commit은 사용하지 않는다.
   - MariaDB 연결은 SQLAlchemy `create_engine()`과 동기 PyMySQL을 사용한다.
   - 두 FastAPI 서버가 동일하게 요청을 처리하도록 사용자 세션과 장바구니를 서버 메모리에 저장하지 않는다.
5. 입력 검증, 권한 오류, 데이터 없음, 중복 요청 및 트랜잭션 처리를 점검한다.
6. 성공 및 실패 시나리오 테스트를 실행한다.
7. 변경된 API 명세와 테스트 결과를 보고한다.
