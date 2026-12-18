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
- 회의록(`meetings/` 디렉터리) 작성·수정·변경은 `docs/meetings` 브랜치에서만 작업한다. 회의록 작업을 위해 별도 브랜치를 새로 만들지 않는다.
- 커밋 메시지는 [태그] 작업 내용 형식을 사용한다.
- PR 및 코드 리뷰를 거쳐 병합한다.
- PR 작성 시 아래 PR 템플릿을 사용한다.
- Reviewers에는 PR 작성자를 제외한 저장소 팀원 전원을 지정한다.
- Assignees에는 PR 작성자를 지정한다.
- Labels에는 변경 내용에 맞는 작업 영역 라벨을 모두 지정한다.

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
## 📝 작업 요약
- 관련 이슈: Closes #
- 작업 영역 / 유형:
- 주요 변경 내용:

## 🧪 테스트
- 테스트 방법 및 결과:

## 💬 리뷰 참고 사항 (해당 시)
- API·DB·환경변수 변경 및 적용 방법:
- 화면 변경 전후 또는 리뷰 요청 사항:
```
