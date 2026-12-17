# let it flow · K-뷰티 물류 데이터 플랫폼

> 트렌드를 발견하고(**수요 분석**), 필요한 만큼 준비하고(**재고 관리**), 물 흐르듯 이동(**운송**)할 수 있도록 관리하는 시스템

K-뷰티 상품의 입고·출고·재고를 여러 물류센터에 나누어 관리하고, 주문 이벤트를 실시간으로 처리하는 분산 물류 시스템입니다.

- 서비스 주소: `www.omni.o-r.kr`
- 팀명 : **OMNI (옴니)**

![시스템 아키텍처 1차 구성]


### 현재 진행 상태 (2026-12-17 기준)

| 영역 | 상태 | 내용 |
| --- | :---: | --- |
| 인프라 | 🚧 진행 중 | HAProxy 1대, Nginx 2대, FastAPI 2대, MariaDB 1대 구성 및 SSL 설정 |
| Backend | 🚧 진행 중 | 패키지 구조 설계 완료, `GET /health` 구현 |
| Frontend | 🚧 진행 중 | Vue 3 패키지 구조 설정, 홈(`/`) 화면 구현 |
| Database | ⏳ 예정 | 테이블·제약 조건·인덱스·초기 데이터 SQL 파일 자리만 생성 |
| Pipeline | ⏳ 예정 | 데이터 수집·가공 자동화 |
| 협업 | ✅ 완료 | Git 컨벤션, 회의록 템플릿, GitHub → Discord 알림 |

## 목차

1. [개요](#1-개요)
   - [1-1 프로젝트 배경과 목표](#1-1-프로젝트-배경과-목표)
   - [1-2 주요 기능](#1-2-주요-기능)
   - [1-3 팀 구성과 역할](#1-3-팀-구성과-역할)
   - [1-4 사용한 데이터와 출처](#1-4-사용한-데이터와-출처)
2. [설계와 구현](#2-설계와-구현)
   - [2-1 전체 아키텍처](#2-1-전체-아키텍처)
   - [2-2 기술 스택과 선택 이유](#2-2-기술-스택과-선택-이유)
   - [2-3 저장소 구성](#2-3-저장소-구성)
   - [2-4 데이터 수집과 파이프라인](#2-4-데이터-수집과-파이프라인)
   - [2-5 데이터 저장 구조와 ERD](#2-5-데이터-저장-구조와-erd)
   - [2-6 화면 구성](#2-6-화면-구성)
3. [안정성 검증](#3-안정성-검증)
   - [3-1 지연 이벤트 처리](#3-1-지연-이벤트-처리)
   - [3-2 장애 복구](#3-2-장애-복구)
   - [3-3 성능과 처리량](#3-3-성능과-처리량)
4. [실행 방법](#4-실행-방법)
5. [협업 규칙](#5-협업-규칙)
6. [마무리](#6-마무리)
7. [문서 모음](#7-문서-모음)

---

## 1. 개요

### 1-1 프로젝트 배경과 목표

- **배경**: 2026-12-16 주제 선정 회의에서 후보 6개 중 **올리브영 사례를 참고한 K-뷰티 분산 물류 시스템**을 주제로 정했습니다. 참고 자료는 [제로베이스 WMS 구축기: Kafka 기반 분산 물류 시스템 설계와 Out-of-Order Events 해결](https://oliveyoung.tech/2025-07-23/gms-open-story/)입니다.
- **해결하려는 문제**: 여러 물류센터에 흩어진 재고를 한곳에서 관리하고, 주문·입고·출고 이벤트가 늦게 도착하거나 순서가 바뀌어도 재고가 맞도록 처리합니다.
- **목표**:
  - [ ] 사용자 쇼핑몰(상품 조회 → 장바구니 → 주문 → 결제 → 배송 조회) 구현
  - [ ] 관리자 화면에서 상품·물류센터·재고·주문·배송 관리
  - [ ] HAProxy 이중화 구성과 Blue-Green 무중단 배포
  - [ ] 대용량 주문·재고 데이터를 처리하는 데이터 파이프라인 구축
  - [ ] 매출·주문·재고 통계로 수요 분석

### 1-2 주요 기능
예시 
> 백엔드 API 파일 구조 기준으로 정리한 **구현 예정** 기능입니다. 현재 구현된 API는 `GET /health`뿐입니다.

| 구분 | 기능 | 설명 |
| --- | --- | --- |
| 사용자 | 회원 | 회원가입, 로그인·로그아웃, 회원 정보, 배송지 관리 |
| 사용자 | 쇼핑 | 카테고리·상품 목록 및 상세 조회, 검색, 찜, 장바구니 |
| 사용자 | 주문·결제 | 주문 생성·조회·취소, 결제 및 결제 취소 |
| 사용자 | 배송·리뷰 | 배송 조회, 리뷰 작성·수정·삭제 |
| 관리자 | 상품 | 상품·카테고리 등록·수정·삭제, 리뷰 관리 |
| 관리자 | 물류센터·재고 | 물류센터 관리, 재고 조회·입고·출고·조정, 재고 이력 |
| 관리자 | 주문·배송 | 전체 주문 조회 및 상태 관리, 출고·배송 관리, 결제 내역·환불 |
| 관리자 | 대시보드·통계 | 매출·주문·재고 통계, 회원 조회 및 상태 관리 |
| 시스템 | 공통 처리 | 주문·결제·배송 상태 변경 검증, 재고 차감 및 복구 |
| 시스템 | 헬스 체크 | HAProxy가 `GET /health`로 FastAPI 서버 상태 확인 ✅ |

### 1-3 팀 구성과 역할

- OMNI (옴니)

| 이름 | 역할 | 주요 작업 |
| --- | --- | --- |
| 김한울 | Multi (MZ) | HAProxy·MariaDB 서버 구성, SSL 설정 |
| 고은빈 | Frontend (얼리어답터) | Nginx 2대 구성(쇼핑몰 리버스 프록시), SSL 설정 |
| 박완규 | Backend (핵심) | FastAPI 2대 구성, FastAPI 구조 설계 |
| 심준보 | CTO | 엄무 총괄 |
| 정상효 | 잡무 (다크템플러) | 문서 정리, 인증서 발급, 도메인·DNS 설정 |

### 1-4 사용한 데이터와 출처

<!-- 상세 명세는 metadata/ 에 두고 여기에는 요약과 링크만 둡니다. -->

| 데이터 | 출처 | 규모 | 비고 |
| --- | --- | --- | --- |
| 테스트용 회원·관리자·상품·물류센터·재고·주문 | `backend/scripts/seed_*.py`로 생성 예정 | 미정 | 더미 데이터 |

---

## 2. 설계와 구현

### 2-1 전체 아키텍처

![시스템 아키텍처 1차 구성](docs/시스템%20아키텍처%201차%20구성.png)

**서버 구성 (1차)**

| 서버 | 주소 | 역할 |
| --- | --- | --- |
| HAProxy-01 | `192.168.0.124` | 외부 요청 수신, 트래픽 분산, 헬스 체크 |
| Nginx-01 | `192.168.0.125:80` | 웹 서버 (1번 그룹) |
| FastAPI-01 | `192.168.0.127:8000` | API 서버 (1번 그룹) |
| Nginx-02 | `192.168.0.126:80` | 웹 서버 (2번 그룹) |
| FastAPI-02 | `192.168.0.128:8000` | API 서버 (2번 그룹) |
| DB-01 | `192.168.0.129:3306` | MariaDB |

**동작 흐름**

1. 사용자가 브라우저에서 `www.omni.o-r.kr`로 접속합니다.
2. HAProxy-01이 요청을 받아 Nginx·FastAPI 서버 두 그룹으로 나누어 보냅니다.
3. HAProxy는 각 FastAPI 서버의 8000번 포트로 `GET /health`를 보내 서버 상태를 확인합니다.
4. FastAPI 서버는 MariaDB(DB-01)에 접속해 데이터를 읽고 씁니다.

**설계 의도**

- 웹·API 서버를 두 그룹으로 이중화해 한 대가 멈춰도 서비스가 이어지도록 합니다.
- 두 그룹을 Blue-Green 배포에 활용해 무중단으로 새 버전을 반영합니다.
- HTTPS(SSL/TLS)로 외부 통신을 암호화합니다.

### 2-2 기술 스택과 선택 이유

| 분류 | 기술 | 선택 이유 |
| --- | --- | --- |
| Load Balancer | HAProxy | 트래픽 분산, 헬스 체크, Blue-Green 트래픽 전환 |
| Web Server | Nginx | 정적 파일 제공, 리버스 프록시 |
| Backend | FastAPI, Uvicorn | |
| DB 접근 | SQLAlchemy Core 2.x, PyMySQL | ORM 없이 `text()`와 바인드 매개변수로 SQL 실행 |
| Database | MariaDB | |
| Frontend | Vue 3, Vue Router 4, Vite | |
| Security | SSL/TLS (HTTPS) | 외부 통신 암호화 |
| Deployment | Blue-Green | 무중단 배포 |
| Messaging | (예정) | 주문·재고 이벤트 전달 |
| Data Processing | (예정) | |
| 협업 | GitHub Actions, Discord | 푸시·PR·이슈·리뷰 알림을 Discord로 전송 |

### 2-3 저장소 구성

```text
.
├── backend/                    # FastAPI 백엔드
│   ├── app/
│   │   ├── main.py             # 앱 생성, .env 로드, 라우터 등록
│   │   ├── api/                # health.py, user/, admin/ 라우터
│   │   ├── schemas/            # user/, admin/ Pydantic 요청·응답 모델
│   │   ├── services/           # user/, admin/, shared/ 업무 규칙과 트랜잭션
│   │   ├── repositories/       # 사용자·관리자가 공유하는 SQL
│   │   ├── database/           # MariaDB 연결과 커넥션 풀
│   │   ├── core/               # 설정, 인증, 권한, 예외, 로깅
│   │   ├── middleware/         # 요청 ID, 요청 로깅
│   │   └── common/             # 상태값 enum, 페이지네이션, 공통 응답
│   ├── sql/                    # 01_database ~ 05_seed 스키마 SQL
│   ├── scripts/                # 더미 데이터 생성 스크립트
│   └── tests/                  # user/, admin/ API 테스트
├── frontend/                   # Vue 3 사용자·관리자 화면
│   └── src/
│       ├── views/              # home, product, inventory, order, logistics, dashboard
│       ├── components/         # common, layout, product, inventory, logistics
│       ├── router/, stores/, services/, utils/
│       └── assets/             # 이미지, 아이콘, 전역 스타일
├── pipeline/                   # 데이터 수집부터 가공까지 자동화 코드
├── infra/                      # 서비스 실행과 배포에 필요한 인프라 설정
├── metadata/                   # 데이터 출처, 구조, 항목별 의미
├── docs/                       # 아키텍처 이미지, Git 컨벤션, 에이전트 규칙
├── meetings/                   # 데일리 회의록과 템플릿
└── .github/workflows/          # Discord 알림 워크플로
```

각 폴더의 상세 내용은 해당 폴더의 `README.md`를 참고합니다.

**백엔드 계층 구조**

```text
api (라우터) → schemas (검증) → services (업무 규칙·트랜잭션) → repositories (SQL) → MariaDB
```

- API·스키마·서비스는 사용자(`user`)와 관리자(`admin`)로 나누고, Repository는 함께 씁니다.
- 서비스가 `engine.begin()`으로 트랜잭션을 열고 같은 연결을 Repository에 전달합니다.

### 2-4 데이터 수집과 파이프라인

> 구현 예정입니다. 참고 자료처럼 Kafka 기반 이벤트 처리를 검토하고 있습니다.

- **수집**:
- **전달** (토픽 / 큐 구성):

| 토픽 | 생산자 | 소비자 | 설명 |
| --- | --- | --- | --- |
| | | | |

- **정제 · 가공**:
- **결과 적재**:

### 2-5 데이터 저장 구조와 ERD

<!-- ![ERD](docs/images/erd.png) -->

| 저장소 | 용도 | 저장하는 데이터 |
| --- | --- | --- |
| MariaDB (DB-01) | 서비스 데이터 | 회원·관리자, 배송지, 카테고리, 상품, 찜, 장바구니, 주문, 결제, 배송, 리뷰, 물류센터, 재고, 재고 이력 |

스키마는 `backend/sql/`에서 순서대로 실행합니다.

| 파일 | 내용 |
| --- | --- |
| `01_database.sql` | 데이터베이스 생성 |
| `02_tables.sql` | 테이블 구조 |
| `03_constraints.sql` | 제약 조건과 외래 키 |
| `04_indexes.sql` | 조회용 인덱스 |
| `05_seed.sql` | 초기 데이터 |

### 2-6 화면 구성

> 현재는 홈(`/`) 화면만 있으며, 나머지는 폴더 구조 기준 구현 예정입니다.

| 화면 | 경로(폴더) | 설명 |
| --- | --- | --- |
| 홈 | `views/home` | **물류 관리** 제목 표시 ✅ |
| 상품 | `views/product` | 상품 목록·상세 |
| 주문 | `views/order` | 주문 내역 |
| 재고 | `views/inventory` | 물류센터별 재고 현황 |
| 물류 | `views/logistics` | 입고·출고·배송 |
| 대시보드 | `views/dashboard` | 매출·주문·재고 통계 |

---

## 3. 안정성 검증

### 3-1 지연 이벤트 처리

<!-- 늦게 도착하거나 순서가 바뀐(Out-of-Order) 이벤트를 어떻게 처리했는지, 실험 조건과 결과를 적습니다. -->

- **문제 상황**: 주문·입고·출고 이벤트가 늦게 도착하거나 순서가 바뀌면 재고 수량이 실제와 달라질 수 있습니다.
- **처리 방법**: (예정)
- **검증 결과**: (예정)

### 3-2 장애 복구

| 시나리오 | 기대 동작 | 결과 |
| --- | --- | --- |
| FastAPI 서버 1대 중단 | HAProxy 헬스 체크(`GET /health`) 실패 → 나머지 서버로 전환 | |
| Nginx 서버 1대 중단 | HAProxy가 나머지 Nginx로 전환 | |
| Blue-Green 전환 | 새 버전 그룹으로 트래픽 전환, 문제 시 이전 그룹으로 복귀 | |

### 3-3 성능과 처리량

| 항목 | 측정 조건 | 결과 |
| --- | --- | --- |
| | | |

---

## 4. 실행 방법

### 사전 준비

- Python 3.x
- Node.js 24, npm
- MariaDB (DB 연동 시)

### 백엔드 실행

```sh
cd backend
python -m pip install -r requirements.txt
cp .env.example .env   # 처음 한 번 (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD)
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

동작 확인: 정상 응답은 HTTP 200과 `{"status":"ok"}`입니다.

```sh
curl -i http://127.0.0.1:8000/health
```

### 프론트엔드 실행

저장소에 아직 `package.json`과 Vite 설정이 없으므로 처음에는 [frontend/README.md](frontend/README.md)의 초기 설정을 따릅니다. 이후에는 다음 명령만 실행합니다.

```sh
cd frontend
npm run dev
```

브라우저에서 `http://localhost:5173/`을 열어 **물류 관리**가 보이면 정상입니다.

### 배포

서버 구성은 [2-1 전체 아키텍처](#2-1-전체-아키텍처)를 참고합니다. 배포 절차는 [infra/README.md](infra/README.md)에 정리할 예정입니다.

---

## 5. 협업 규칙

자세한 내용은 [docs/git_convention.md](docs/git_convention.md)를 참고합니다.

| 항목 | 규칙 | 예시 |
| --- | --- | --- |
| 커밋 메시지 | `[태그] 작업 내용` | `[feat] 상품 조회 API 구현` |
| 브랜치 | `유형/작업명` (kebab-case), `main` 직접 개발 금지 | `feature/product-api`, `fix/database-connection` |
| 파일·디렉터리 | snake_case | `product_service.py` |
| Vue 컴포넌트 | PascalCase | `ProductList.vue` |
| 환경변수 | SCREAMING_SNAKE_CASE, 값은 `.env`에만 저장 | `DB_HOST` |
| 병합 | PR과 코드 리뷰를 거쳐 병합 | |

---

## 6. 마무리

### 6-1 구현 결과와 기대 효과

-

### 6-2 한계와 개선 방향

-

### 6-3 회고

-

---

## 7. 문서 모음

| 문서 | 설명 |
| --- | --- |
| [backend/README.md](backend/README.md) | 백엔드 설치·실행, 디렉터리 구성 |
| [frontend/README.md](frontend/README.md) | 프론트엔드 설치·실행, 디렉터리 구성 |
| [pipeline/README.md](pipeline/README.md) | 데이터 파이프라인 |
| [infra/README.md](infra/README.md) | 인프라·배포 |
| [metadata/README.md](metadata/README.md) | 데이터 명세 |
| [docs/git_convention.md](docs/git_convention.md) | GitHub 협업 및 커밋 컨벤션 |
| [docs/AGENTS.md](docs/AGENTS.md) | 프로젝트 개요와 개발·안전 규칙 |
| [meetings/](meetings/) | 데일리 회의록 |
