# AGENTS.md

## Project Overview
- 판매 및 물류 관리 서비스
- 대용량 데이터 처리 및 데이터 파이프라인 구축

## Tech Stack
- Frontend: Vue
- Web Server: Nginx
- Backend: FastAPI
- Database: MariaDB
- Proxy & Traffic Routing: HAProxy
- Security: SSL/TLS (HTTPS)
- Deployment: Blue-Green

## Coding Convention
- 브랜치명: kebab-case
- 파일명 및 디렉터리명: snake_case
- Python 변수 및 함수: snake_case
- 클래스명: PascalCase
- 환경변수: SCREAMING_SNAKE_CASE
- Vue 컴포넌트: PascalCase

## Development Rules
- 작업 전 기존 코드 및 관련 문서를 확인한다.
- 요청받은 작업 범위 내에서만 코드를 수정한다.
- 기존 기능과의 호환성을 유지한다.
- 접속 정보 및 비밀번호를 하드코딩하지 않는다.
- 불필요한 라이브러리를 추가하지 않는다.
- 주요 변경 사항은 문서에 반영한다.

## Git Rules
- main 브랜치에서 직접 개발하지 않는다.
- 작업별 브랜치를 생성한다.
- 커밋 메시지는 [태그] 작업 내용 형식을 사용한다.
- PR 및 코드 리뷰를 거쳐 병합한다.
- PR 작성 시 아래 PR 템플릿을 사용한다.

## Safety Rules
- 사용자 승인 없이 운영 서버를 변경하지 않는다.
- 사용자 승인 없이 DB 구조를 변경하지 않는다.
- 사용자 승인 없이 배포 및 트래픽 전환을 수행하지 않는다.
- .env 파일 및 인증서 개인키를 GitHub에 올리지 않는다.

## Testing
- 코드 수정 후 관련 테스트를 수행한다.
- 테스트 결과 및 변경 사항을 보고한다.
- 실패한 테스트를 임의로 삭제하지 않는다.

## PR 템플릿

```markdown
## 📌 PR 제목

<!-- 예시: [Backend] 주문 생성 및 재고 차감 API 구현 -->

## 🔗 관련 이슈

- Closes #

## 📂 작업 영역

- [ ] Frontend (Vue)
- [ ] Backend (FastAPI)
- [ ] Database (MariaDB)
- [ ] Infrastructure (Nginx, HAProxy 등)
- [ ] 기타

## 🛠 작업 유형

- [ ] 새로운 기능 추가 (feat)
- [ ] 버그 수정 (fix)
- [ ] 코드 리팩토링 (refactor)
- [ ] UI/UX 개선 (style)
- [ ] 문서 수정 (docs)
- [ ] 테스트 추가 및 수정 (test)
- [ ] 환경 설정 및 기타 작업 (chore)

## 📝 작업 내용

<!-- 변경한 내용을 구체적으로 작성해 주세요. -->

-
-
-

## 📸 화면 변경 사항

<!-- UI 변경 시 스크린샷 또는 GIF를 첨부해 주세요. -->

| 변경 전 | 변경 후 |
| --- | --- |
| | |

## 🗄 DB 및 API 변경 사항

<!-- 해당 사항이 없으면 삭제해 주세요. -->

- 변경된 API:
- 변경된 테이블 및 컬럼:
- 추가 실행이 필요한 SQL:
- 환경변수 변경 사항:

## 🧪 테스트 결과

<!-- 테스트 방법과 결과를 작성해 주세요. -->

| 테스트 항목 | 기대 결과 | 실제 결과 |
| --- | --- | --- |
| | | |

## ✅ 체크리스트

<!-- 해당하는 항목만 체크해 주세요. -->

### 공통
- [ ] 프로젝트의 AGENTS.md 개발 규칙을 준수했습니다.
- [ ] 불필요한 코드 및 디버깅 출력을 제거했습니다.
- [ ] 비밀번호, 인증키, .env 등 민감한 정보를 제외했습니다.
- [ ] 기존 기능에 영향을 주지 않는지 확인했습니다.
- [ ] 로컬 환경에서 정상 동작을 확인했습니다.

### Frontend
- [ ] 사용자 페이지와 관리자 페이지를 구분했습니다.
- [ ] API 연동 및 예외 처리를 확인했습니다.
- [ ] Vue 빌드가 정상적으로 완료됩니다.

### Backend
- [ ] Router, Service, Repository 계층을 준수했습니다.
- [ ] SQLAlchemy text()와 파라미터 바인딩을 사용했습니다.
- [ ] 인증 및 사용자·관리자 권한을 확인했습니다.
- [ ] 트랜잭션 및 예외 처리를 확인했습니다.

### Database
- [ ] 테이블 및 컬럼 변경 사항을 SQL 파일에 반영했습니다.
- [ ] PK, FK, 인덱스 및 제약조건을 확인했습니다.
- [ ] 주문 및 재고 데이터의 정합성과 동시성을 확인했습니다.

## 💬 리뷰 요청 사항

<!-- 리뷰어가 집중적으로 확인해야 할 부분을 작성해 주세요. -->

-
```
