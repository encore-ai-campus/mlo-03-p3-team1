# 관리자 로그인 백엔드 구현 계획

- 설계: [2026-12-29-admin-login-design.md](../specs/2026-12-29-admin-login-design.md)
- 범위: 설계 7장의 1번(백엔드 PR). DB 적용, 배포, HAProxy, 화면은 포함하지 않는다.
- 지킬 것: 기존 토큰을 쓰는 지금 화면이 배포 뒤에도 그대로 동작한다. 거점 위치 API는 이번에 막지 않는다.

| 순서 | 작업 | 파일 | 확인 |
| --- | --- | --- | --- |
| 1 | 테이블 2개 정의 | `backend/sql/modules/admin_users.sql` | 설계 4장과 같은지 대조 |
| 2 | 세션 확인과 권한 검사 `require_admin`, `require_stock_reader` | `backend/common/admin_session.py`, `backend/common/core/permissions.py`, 각 서비스 `router.py` | 모든 관리자 API가 인증 없이 401, 토큰·조회 키는 기존 범위만 허용 |
| 3 | 로그인·세션 조회·로그아웃 | `backend/services/user/{api,services,repositories}/admin*.py` | 5번 실패 잠금과 저장, 같은 오류 문구, 만료·사용 중지 |
| 4 | 계정 관리 명령 | `backend/scripts/manage_admin.py` | 비밀번호 규칙, 변경·중지 시 로그인 해제 |
| 5 | 명세와 안내 문서 | 루트 `README.md`, `backend/README.md`, `backend/signup.md`, `backend/warehouse.md`, `infra/jenkins/backend/README.md`, `backend/.env.example` | 실제 라우터와 대조 |

설계에 적히지 않았지만 테스트로 확인할 입력:

1. 만료된 관리자 쿠키가 남아 있는 브라우저에서 기존 토큰을 입력해도 동작한다.
2. 이메일에 대문자가 섞여도 로그인된다.
3. 잠금이 풀린 뒤에는 다시 5번까지 시도할 수 있다.
4. `ADMIN_SESSION_SECONDS`가 비어 있으면 1시간을 쓴다.
5. 고객 로그인 쿠키 값을 관리자 쿠키로 보내도 거절한다.
