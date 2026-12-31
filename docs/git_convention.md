# GitHub 협업 및 커밋 컨벤션

## 1. 커밋 메시지 규칙

```text
[태그] 작업 내용
```

- 태그는 소문자로 작성하고 대괄호로 감싼다.
- 태그 뒤에는 공백 한 칸을 사용한다.
- 작업 내용을 간결하고 명확하게 작성한다.
- 하나의 커밋에는 하나의 논리적인 작업을 담는다.

## 2. 커밋 태그

| 태그 | 의미 | 예시 |
|---|---|---|
| `[feat]` | 새로운 기능 구현 | `[feat] 상품 조회 API 구현` |
| `[fix]` | 버그 및 오류 수정 | `[fix] DB 연결 오류 수정` |
| `[add]` | 파일 및 리소스 추가 | `[add] 초기 SQL 파일 추가` |
| `[update]` | 기존 기능 및 설정 변경 | `[update] 상품 조회 조건 변경` |
| `[refactor]` | 기능 변경 없는 코드 구조 개선 | `[refactor] DB 연결 로직 분리` |
| `[docs]` | 문서 작성 및 수정 | `[docs] 시스템 아키텍처 작성` |
| `[style]` | 코드 형식 및 스타일 수정 | `[style] 코드 들여쓰기 수정` |
| `[test]` | 테스트 작성 및 수정 | `[test] 주문 API 테스트 추가` |
| `[chore]` | 기타 환경 및 설정 관리 | `[chore] 환경변수 설정` |
| `[build]` | 빌드 및 의존성 관리 | `[build] Python 의존성 추가` |
| `[ci]` | CI/CD 설정 | `[ci] GitHub Actions 배포 설정` |
| `[perf]` | 성능 개선 | `[perf] 상품 조회 쿼리 최적화` |
| `[infra]` | 인프라 구축 및 설정 (추가 제안) | `[infra] HAProxy 서버 구성` |

> `[infra]`는 기존 컨벤션에 없는 추가 제안이다. 팀 합의 전에는 기존 태그인 `[chore]` 등을 사용한다.

## 3. 브랜치 네이밍 규칙

브랜치명은 `유형/작업명` 형식으로 작성한다. 작업명은 영문 소문자를 사용하고 단어 사이에 하이픈(`-`)을 넣는 kebab-case로 작성한다. `main`은 예외로 유지한다.


| 브랜치 | 용도 |
|---|---|
| `main` | 최종 통합 브랜치 |
| `feature/product-api` | 기능 개발 |
| `fix/database-connection` | 오류 수정 |
| `docs/readme` | 문서 작성 |
| `docs/meetings` | 회의록 작성·수정 전용 (고정 브랜치) |
| `infra/haproxy-setup` | 인프라 구축 (추가 제안) |

> 회의록(`meetings/` 디렉터리)의 작성·수정·변경은 반드시 `docs/meetings` 브랜치에서 작업한다. 회의록 작업용 브랜치를 별도로 새로 만들지 않는다.


## 4. 파일 및 디렉터리 네이밍 규칙

- 일반 파일명과 디렉터리명은 영문 소문자로 작성한다.
- 여러 단어는 언더스코어(`_`)로 연결한다(snake_case).
- 공백, camelCase, 하이픈은 일반 파일명에 사용하지 않는다.
- 파일 확장자는 유지하며, 파일명은 내용과 목적을 명확히 나타낸다.

| 구분 | 올바른 예시 | 피해야 할 예시 |
|---|---|---|
| Python 파일 | `product_service.py` | `product-service.py` |
| Vue 컴포넌트 | `ProductList.vue` | `product_list.vue` |
| Markdown 문서 | `blue_green_deployment.md` | `blueGreenDeployment.md` |
| SQL 파일 | `create_orders_table.sql` | `create-orders-table.sql` |
| 셸 스크립트 | `deploy_fastapi.sh` | `deployFastapi.sh` |
| 설정 파일 | `haproxy_config.cfg` | `HAProxyConfig.cfg` |
| 디렉터리 | `deployment_guide/` | `deploymentGuide/` |

### 예외

- Python 모듈 및 패키지는 snake_case를 사용한다. 예: `product_service.py`.
- Vue 컴포넌트 파일과 컴포넌트 이름은 PascalCase를 사용한다. 예: `ProductList.vue`.
- 도구나 프레임워크에서 정한 이름은 그대로 유지한다. 예: `README.md`, `Dockerfile`, `.env`, `.env.example`, `.gitignore`, `requirements.txt`, `haproxy.cfg`, `__init__.py`, `package.json`.

### 코드 및 데이터베이스 네이밍

| 구분 | 규칙 | 예시 |
|---|---|---|
| Python 변수 및 함수 | snake_case | `product_id`, `get_product()` |
| 클래스 | PascalCase | `ProductService` |
| DB 테이블 및 컬럼 | snake_case | `order_items`, `created_at` |
| 상수 및 환경변수 | SCREAMING_SNAKE_CASE | `DB_HOST` |

## 5. GitHub 협업 흐름

```mermaid
flowchart TD
    A[Issue 등록] --> B[작업 브랜치 생성]
    B --> C[코드 작성 및 수정]
    C --> D[git add]
    D --> E[git commit]
    E --> F[git push]
    F --> G[Pull Request 생성]
    G --> H[팀원 코드 리뷰]
    H --> I[main 브랜치 Merge]
    I --> J[Issue 종료]
```

### 작업 명령어 예시

```bash
git switch main
git pull origin main
git switch -c feature/product-api
# 코드 수정 후
git add .
git commit -m "[feat] 상품 조회 API 구현"
git push -u origin feature/product-api
```

이후 GitHub에서 Pull Request를 생성하고 리뷰를 거쳐 main에 병합한다. 커밋 전 실제 비밀번호나 인증서 개인키, `.env` 파일이 포함되지 않았는지 확인한다.

### PR 라벨

PR에는 변경 내용에 맞는 작업 영역 라벨을 모두 지정한다. 백엔드나 쇼핑몰을 배포해야 하는 PR에는 만들 때부터 배포 라벨(`🔵 Blue`, `🟢 Green`)도 함께 붙인다. 이 라벨이 있으면 머지할 때 Jenkins가 운영에 배포하므로, 배포 승인은 머지 전에 받는다. 문서·테스트만 바꾸는 PR에는 붙이지 않는다. 관리자와 가상 물류센터는 색상 라벨이 없어도 머지하면 배포된다. 배포 조합, 바꾼 내용별 라벨, 라벨을 빠뜨렸을 때의 처리는 [AGENTS.md](../AGENTS.md)의 `Deployment Rules`, 배포 전후 확인 방법은 [배포 확인 절차](../infra/jenkins/README.md)에 정리한다.

| 라벨 | 대상 |
|---|---|
| `⚙️ Backend` | FastAPI 백엔드 개발, 통합 앱(8000) 배포 대상 |
| `🔎 Search` | 검색 서비스(8001) 배포 대상 |
| `👤 User` | 사용자 서비스(8002) 배포 대상 |
| `🏷️ Product` | 상품 서비스(8003) 배포 대상 |
| `🧾 Order` | 주문 서비스(8004) 배포 대상 |
| `🗃️ Inventory` | 재고 서비스(8005) 배포 대상 |
| `🖥️ Frontend` | Vue 프론트엔드 개발 (쇼핑몰·관리자 공통) |
| `🛍️ Shop` | 고객 쇼핑몰 (`frontend/shop`) |
| `🛠️ Admin` | 관리자 사이트 (`frontend/admin`) |
| `🏭 Warehouse` | 3D 가상 물류센터 (`frontend/warehouse`) |
| `🗄️ Database` | MariaDB, ERD, SQL |
| `🏗️ Infra` | 서버 및 인프라 구성 |
| `📊 Metadata` | 데이터 명세 및 관리 |
| `🔄 Pipeline` | 데이터 수집 및 처리 |
| `📝 Meetings` | 회의록 및 의사결정 |
| `📦 Common` | 프로젝트 공통 작업 |
| `🔵 Blue` | 무중단 배포의 Blue 환경 |
| `🟢 Green` | 무중단 배포의 Green 환경 |

- 검색(8001)·사용자(8002)·상품(8003)·주문(8004)·재고(8005)를 따로 배포할 때는 `🔎 Search`, `👤 User`, `🏷️ Product`, `🧾 Order`, `🗃️ Inventory` 라벨을 쓴다.
  - 서비스 라벨만 붙이면 배포하지 않는다. 배포할 때는 `🔵 Blue`와 `🟢 Green`을 함께 붙인다. 이때 운영 트래픽도 전환된다.
  - 한 색상만 붙였을 때의 차이는 [백엔드 Jenkins 배포](../infra/jenkins/backend/README.md#라벨과-배포-순서)를 참고한다.
- 프론트엔드 PR은 `🖥️ Frontend`에 바뀐 앱의 라벨(`🛍️ Shop`, `🛠️ Admin`, `🏭 Warehouse`)을 함께 붙인다. 여러 앱을 바꾸면 모두 붙인다.
- `🛍️ Shop`·`🛠️ Admin`·`🏭 Warehouse`는 프론트엔드 배포 대상도 정한다([프론트엔드 Jenkins 배포](../infra/jenkins/frontend/README.md)).
  - `🖥️ Frontend` + `🛍️ Shop` + `🔵 Blue`/`🟢 Green`: 쇼핑몰만 색상 서버에 배포
  - `🖥️ Frontend` + `🛠️ Admin`: 관리자만 두 서버에 배포 (색상 라벨 불필요)
  - `🖥️ Frontend` + `🏭 Warehouse`: 가상 물류센터만 두 서버에 배포 (색상 라벨 불필요)
  - 앱 라벨 없이 `🖥️ Frontend` + 색상: 예전처럼 쇼핑몰과 관리자 모두 배포

| 날짜 | 변경 |
|---|---|
| 2026-12-22 | 프론트엔드 독립 앱 분리(#110)에 맞춰 `🛍️ Shop`, `🛠️ Admin` 라벨 추가 (#117) |
| 2026-12-22 | `🛍️ Shop`·`🛠️ Admin` 라벨로 쇼핑몰·관리자 배포 분리 |
| 2026-12-23 | 가상 물류센터 배포용 `🏭 Warehouse` 라벨 추가 |
| 2026-12-30 | 백엔드 서비스 라벨 4개를 표에 추가, 배포 규칙을 `AGENTS.md`에 정리 |
| 2026-12-31 | 검색 서비스(8001) 배포용 `🔎 Search` 라벨 추가 |
| 2026-12-31 | 배포 라벨을 배포 승인 후가 아니라 PR을 만들 때 붙이도록 변경 |
| 2026-12-31 | 바꾼 내용별 라벨과 라벨 누락 처리를 `AGENTS.md`에 추가 |

## 6. 잘못된 커밋 메시지 예시

| 잘못된 예시 | 올바른 예시 |
|---|---|
| `[Feat] 상품 조회` | `[feat] 상품 조회 API 구현` |
| `[fix]수정` | `[fix] 상품 조회 오류 수정` |
| `수정 완료` | `[update] HAProxy 설정 변경` |
| `최종 진짜 최종` | `[docs] README 내용 보완` |
| `[feat] 이것저것 추가` | `[feat] 주문 취소 기능 구현` |

## 참고

- [GitHub Organization Rules](https://github.com/encore-ai-campus/github-organization-rules)
- 기존 프로젝트에서 사용한 컨벤션을 기준으로 작성했다.
