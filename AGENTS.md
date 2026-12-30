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

## 화면·API 명세 관리
- 루트 `README.md`의 `2-6 화면 명세`와 `2-7 API 명세`를 화면과 API 목록의 기준 문서로 사용한다.
- 다음 변경이 있으면 별도 요청이 없어도 같은 작업(같은 PR)에서 명세를 함께 수정한다.
  - 프론트엔드: 화면·경로의 추가·변경·삭제, 화면에서 호출하는 API의 변경 → `2-6 화면 명세`
  - 백엔드: API의 추가·변경·삭제, 메서드·경로·인증·주요 요청·응답의 변경 → `2-7 API 명세`
- API를 변경하거나 삭제할 때는 그 API를 호출하는 화면을 확인하고 두 명세를 모두 맞춘다.
- 명세는 추측하지 않고 실제 라우터와 호출 코드를 확인해 작성한다. 라우터에 등록되지 않은 API는 적지 않고, 백엔드와 연결되지 않은 화면은 `미연동`으로 표시한다.
- 기존 표 형식을 유지하고 항목당 한 줄로 간단히 적는다. 상세 스키마는 FastAPI `/docs`에 맡긴다.
- 화면이나 API에 영향이 없는 변경이면 명세를 수정하지 않는다.
- 작업 완료 보고와 PR의 `주요 변경 내용`에 명세 수정 여부를 적는다.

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
- 배포하는 PR에만 배포 대상 `🔵 Blue` 또는 `🟢 Green` 라벨을 지정한다.
- 공통 코드(`backend/common`)를 바꾸면 `infra/jenkins/backend/affected_services.py`로 영향받는 서비스를 확인해 PR에 적는다.

## Kafka Topic Rules
- 토픽을 추가하거나 변경하기 전에 `docs/kafka_topic_convention.md`를 확인하고 따른다.
- 토픽명은 `<종류>_<영역>_<항목>` 형식의 snake_case로 작성한다. (예: `cdc_shop_product`, `event_shop_product`)
- 종류는 DB 행 변경이면 `cdc`, 업무에서 일어난 일이면 `event`를 사용한다.
- 영역은 변경이 일어난 화면이 아니라 데이터가 속한 업무로 정하고, 문서의 영역 목록에 있는 값만 사용한다.
- 항목은 단수형으로 작성하고, 등록·수정 같은 동작은 토픽명 대신 `event_type`에 적는다.
- 규칙 이전에 만든 CDC 토픽(`product_cdc`, `reviews_cdc` 등)은 `docs/kafka_topic_convention.md`의 목표 이름으로 전환한다. 전환 작업에서는 producer·sink·검색 consumer를 함께 수정하고 MongoDB 컬렉션 이름은 유지한다. 기존 토픽은 정합성 확인과 별도 승인 전 삭제하지 않는다.
- 이름·주소·연락처 같은 개인정보를 토픽에 넣지 않는다. 개인정보가 있는 테이블은 칼럼을 검토한 뒤 CDC에 연결한다.
- 토픽을 추가·변경·삭제하면 같은 PR에서 문서의 토픽 목록을 수정한다.
- 사용자 승인 없이 운영 Kafka의 토픽과 커넥터를 생성·변경·삭제하지 않는다.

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
