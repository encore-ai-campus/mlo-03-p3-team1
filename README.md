# let it flow · K-뷰티 물류 데이터 플랫폼

> 트렌드를 발견하고(**수요 분석**), 필요한 만큼 준비하고(**재고 관리**), 물 흐르듯 이동(**운송**)할 수 있도록 관리하는 시스템

K-뷰티 상품의 입고·출고·재고를 여러 물류센터에 나누어 관리하고, 주문 이벤트를 실시간으로 처리하는 분산 물류 시스템입니다.

- 서비스 주소: `www.omni.o-r.kr`
- 팀명 : **OMNI (옴니)**


### 현재 진행 상태 (2026-12-22 기준)

| 영역 | 상태 | 내용 |
| --- | :---: | --- |
| 인프라 | 🚧 진행 중 | HAProxy 1대, Nginx 2대, FastAPI 2대, MariaDB 1대, Elasticsearch 1대, Jenkins 1대 구성 및 SSL 설정 |
| Backend | 🚧 진행 중 | 회원·상품·검색·주문·재고·물류 네트워크·데이터 분석 API 구현 |
| Frontend | 🚧 진행 중 | 쇼핑몰, 관리자 페이지, 3D 가상 물류센터 구현 및 API 연동 |
| Database | 🚧 진행 중 | MariaDB 운영 데이터 관리 및 Elasticsearch 검색 구조 구성 |
| Pipeline | ⏳ 예정 | 데이터 수집·가공 자동화 |
| CI/CD | 🚧 진행 중 | GitHub·Jenkins 연계 및 Blue-Green 배포 환경 구성 |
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
   - [2-6 화면 명세](#2-6-화면-명세)
   - [2-7 API 명세](#2-7-api-명세)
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

- **배경**: 2026-12-16 주제 선정 회의에서 후보 6개 중 **국내 뷰티 유통 사례를 참고한 K-뷰티 분산 물류 시스템**을 주제로 정했습니다. 참고 자료는 [제로베이스 WMS 구축기: Kafka 기반 분산 물류 시스템 설계와 Out-of-Order Events 해결](https://oliveyoung.tech/2025-07-23/gms-open-story/)입니다.
- **해결하려는 문제**: 여러 물류센터에 흩어진 재고를 한곳에서 관리하고, 주문·입고·출고 이벤트가 늦게 도착하거나 순서가 바뀌어도 재고가 맞도록 처리합니다.
- **목표**:
  - [ ] 사용자 쇼핑몰(상품 조회 → 장바구니 → 주문 → 결제 → 배송 조회) 구현
  - [ ] 관리자 화면에서 상품·물류센터·재고·주문·배송 관리
  - [ ] HAProxy 이중화 구성과 Blue-Green 무중단 배포
  - [ ] 대용량 주문·재고 데이터를 처리하는 데이터 파이프라인 구축
  - [ ] 매출·주문·재고 통계로 수요 분석

### 1-2 주요 기능
예시 
> 백엔드 API 파일 구조 기준으로 정리한 전체 기능 계획입니다. 현재 구현된 API는 [2-7 API 명세](#2-7-api-명세)를 참고합니다.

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
| 김한울 | Multi (MZ) | HAProxy·MariaDB·Elasticsearch 서버 구성, SSL 설정 |
| 고은빈 | Frontend (얼리어답터) | Nginx 2대 구성(쇼핑몰 리버스 프록시), SSL 설정 |
| 박완규 | Backend (핵심) | FastAPI 2대 구성, FastAPI 구조 설계 |
| 심준보 | CTO | 업무 총괄, 3D 가상 물류센터 구현 |
| 정상효 | 잡무 (다크템플러) | 문서 정리, 인증서 발급, 도메인·DNS 설정, Jenkins CI/CD |

### 1-4 사용한 데이터와 출처

<!-- 상세 명세는 metadata/ 에 두고 여기에는 요약과 링크만 둡니다. -->

| 데이터 | 출처 | 규모 | 비고 |
| --- | --- | --- | --- |
| 테스트용 회원·관리자·상품·물류센터·재고·주문 | `backend/scripts/seed_*.py`로 생성 예정 | 미정 | 더미 데이터 |

---

## 2. 설계와 구현

### 2-1 전체 아키텍처

#### 현재 구성 · 컴퓨터별 설치 및 배포 현황

[![시스템 아키텍처 5차 구성 — 호스트별 가상 서버, 설치 소프트웨어와 포트](docs/current/시스템%20아키텍처%205차%20구성.png)](docs/current/시스템%20아키텍처%205차%20구성.png)

#### 확장 설계 · 판매 및 물류 데이터 흐름

[![시스템 아키텍처 5차 구성 — API 요청부터 Kafka 이벤트 발행과 Spark 분석까지의 흐름](docs/planned/시스템%20아키텍처%205차%20구성.png)](docs/planned/시스템%20아키텍처%205차%20구성.png)

#### 현재 서버 구성

| 서버 | 주소 | 역할 |
| --- | --- | --- |
| HAProxy-01 | `192.168.0.124` | 외부 요청 수신, 트래픽 분산, 헬스 체크 |
| Nginx-01 | `192.168.0.125:80` | 웹 서버 (Blue) |
| FastAPI-01 | `192.168.0.127:8000`, `:8001`(검색), `:8002`(사용자), `:8003`(상품), `:8004`(주문), `:8005`(재고) | API 서버 (Blue) |
| Nginx-02 | `192.168.0.126:80` | 웹 서버 (Green) |
| FastAPI-02 | `192.168.0.128:8000`, `:8001`(검색), `:8002`(사용자), `:8003`(상품), `:8004`(주문), `:8005`(재고) | API 서버 (Green) |
| DB-01 | `192.168.0.129:3306` | MariaDB 서비스 데이터 저장 및 트랜잭션 처리 |
| ES-01 | `192.168.0.130:9200` | Elasticsearch 검색 데이터 색인 및 검색 처리 |
| common | `192.168.0.251:8080` | Jenkins 빌드·배포 자동화 및 배포 관리 |


**동작 흐름**

1. 사용자가 브라우저에서 `www.omni.o-r.kr`로 접속합니다.
2. HAProxy가 웹 요청은 Nginx로, API 요청은 FastAPI로 전달합니다. 검색은 8001, 가입·로그인·세션·프로필 등 회원 기능은 8002, 상품 조회와 리뷰·문의 작성, 관리자 상품·문의는 8003, 결제·취소·주문 조회와 관리자 주문은 8004, 재고 조회와 입고·조정·이동은 8005, 관리자 분석 등 나머지 API는 8000번 포트로 보냅니다.
3. HAProxy는 각 FastAPI 서버의 서비스 포트로 `GET /health`를 보내 서버 상태를 확인합니다.
4. FastAPI 서버는 MariaDB(DB-01)에 접속해 데이터를 읽고 씁니다.
5. 상품 검색은 설정에 따라 MariaDB 또는 Elasticsearch를 사용합니다. 매장 검색은 MariaDB를 사용합니다.
6. GitHub와 Jenkins를 연계하여 빌드 및 배포를 자동화합니다.
7. HAProxy의 Blue-Green 트래픽 전환을 통해 무중단 배포를 구현합니다.

**설계 의도**

- 웹·API 서버를 두 그룹으로 이중화해 한 대가 멈춰도 서비스가 이어지도록 합니다.
- 두 그룹을 Blue-Green 배포에 활용해 무중단으로 새 버전을 반영합니다.
- MariaDB와 Elasticsearch의 역할 분리를 통해 검색 부하를 분산합니다.
- Jenkins 기반 CI/CD를 통해 배포를 자동화합니다.
- HTTPS(SSL/TLS)로 외부 통신을 암호화합니다.

### 2-2 기술 스택과 선택 이유

| 분류 | 기술 | 선택 이유 |
| --- | --- | --- |
| Load Balancer | HAProxy | 트래픽 분산, 헬스 체크, Blue-Green 트래픽 전환 |
| Web Server | Nginx | 정적 파일 제공, 리버스 프록시 |
| Backend | FastAPI, Uvicorn | API 개발 및 비동기 요청 처리 지원 |
| DB 접근 | SQLAlchemy Core 2.x, PyMySQL | SQL 실행 및 트랜잭션 관리 |
| Database | MariaDB | 주문·결제·재고 데이터의 정합성 및 트랜잭션 관리 |
| Frontend | Vue 3, Vue Router 4, Vite | 쇼핑몰 및 관리자 화면 구현 |
| 3D Simulation | React, Three.js | 가상 물류센터 시뮬레이션 |
| Search Engine | Elasticsearch | 상품 검색 및 검색용 색인 관리 
| Security | SSL/TLS (HTTPS) | 외부 통신 암호화 |
| CI/CD | GitHub, Jenkins | 소스코드 관리 및 빌드·배포 자동화 |
| Deployment | Blue-Green | 무중단 배포 |
| Messaging | (예정) | 주문·재고 이벤트 전달 |
| Data Processing | (예정) | 대용량 데이터 정제·가공·집계 |
| 협업 | GitHub Actions, Discord | 푸시·PR·이슈·리뷰 알림을 Discord로 전송 |

### 2-3 저장소 구성

```text
.
├── backend/                    # FastAPI 백엔드
│   ├── app/                    # main.py(모든 서비스를 앱 하나로 실행), consumers/(컨슈머 실행 연결)
│   ├── common/                 # 여러 서비스가 함께 쓰는 설정, DB 연결, 회원 세션, 재고, 상품 조회
│   ├── services/               # 담당 서비스별 API, 스키마, 업무 규칙, SQL, 테스트
│   │   ├── user/               # 회원, 배송지, 장바구니·찜·관심 매장 저장
│   │   ├── product/            # 상품, 리뷰, 문의, 상품 등록, Kafka 컨슈머
│   │   ├── search/             # 상품·매장·FAQ 검색, Elasticsearch
│   │   ├── order/              # 결제, 취소·반품·교환, 주문 관리
│   │   ├── inventory/          # 재고, 매장 재고, 물류센터, 물류 네트워크
│   │   └── analytics/          # 데이터 분석
│   ├── sql/                    # 01_database ~ 05_seed 스키마 SQL
│   ├── scripts/                # 더미 데이터 생성 스크립트
│   └── tests/                  # 서비스에 속하지 않는 공통·스크립트 테스트
├── frontend/
│   ├── shop/                   # 고객용 Vue 앱·package.json·lockfile·설정·README
│   │   ├── src/                # views, components, services, router, styles, data
│   │   ├── public/             # 고객 이미지
│   │   └── tests/              # 고객 기능·렌더링·배포 응답 테스트
│   ├── admin/                  # 관리자 Vue 앱·package.json·lockfile·설정·README
│   │   ├── src/                # network, analytics, orders, inquiries, shared, router
│   │   └── tests/              # 관리자 기능·분석·배포 응답 테스트
│   └── warehouse/              # 3D 가상 물류센터 React 앱·package.json·lockfile·설정·README
│       ├── src/                # game, warehouse, center, wms, mock, ui (테스트 포함)
│       └── public/kit/         # 3D 모델(GLB)
├── pipeline/                   # 데이터 수집부터 가공까지 자동화 코드
├── pipeline/lot_inventory/      # LOT 재고 대조·Debezium 증분 스냅샷
├── spark/                       # LOT 일별 Silver·Gold 배치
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

> 관리자 상품 등록 이벤트를 Kafka로 전달해 MongoDB에 저장합니다. 나머지 수집·가공은 구현 예정입니다.

- **수집**:
- **전달** (토픽 / 큐 구성): 토픽 이름과 생성 방법은 [Kafka 토픽 규칙](docs/kafka_topic_convention.md)을 따릅니다.

| 토픽 | 생산자 | 소비자 | 설명 |
| --- | --- | --- | --- |
| `add_product` | 관리자 상품 등록 API | [MongoDB 저장 컨슈머](infra/consumer/README.md) | 상품 정보와 상품정보제공고시. 미사용으로 결정해 폐기 예정 |
| `cdc_shop_product` | Debezium MariaDB Source | MongoDB Sink, Elasticsearch 상품 검색 동기화 | `products` 테이블의 변경; MongoDB의 `cdc_shop_product`로 복제 |
| `cdc_shop_review` | Debezium MariaDB Source | MongoDB Sink | `reviews` 테이블의 변경; MongoDB의 `cdc_shop_review`로 복제 |

상품정보제공고시와 상품 Q&A도 각각 `cdc_shop_product_disclosure`, `cdc_shop_product_question` 토픽과 같은 이름의 MongoDB 컬렉션을 사용합니다. 상품 검색용 Logstash는 상품 토픽을 소비하며 Elasticsearch 별칭 `shop_products_v1`에 씁니다.

- **정제 · 가공**:
- **결과 적재**:

### 2-5 데이터 저장 구조와 ERD

<!-- ![ERD](docs/images/erd.png) -->

| 저장소 | 용도 | 저장하는 데이터 |
| --- | --- | --- |
| MariaDB (DB-01) | 운영 데이터 저장 | 회원·관리자, 배송지, 카테고리, 상품, 찜, 장바구니, 주문, 결제, 배송, 리뷰, 물류센터, 재고, 재고 이력 |
| Elasticsearch (ES-01) | 검색용 데이터 색인 | 상품명, 브랜드, 카테고리 등 검색 대상 데이터 |
| MongoDB | Kafka 이벤트 저장 및 상품 상세 조회 | `add_product` 원문, 상품별 상세 문서와 공통 카탈로그, CDC로 복제한 상품 저장 |

MariaDB를 운영 데이터의 원본 저장소로 사용하고, Elasticsearch는 검색에 최적화된 보조 저장소로 활용합니다.

| 파일 | 내용 |
| --- | --- |
| `01_database.sql` | 데이터베이스 생성 |
| `02_tables.sql` | 테이블 구조 |
| `03_constraints.sql` | 제약 조건과 외래 키 |
| `04_indexes.sql` | 조회용 인덱스 |
| `05_seed.sql` | 초기 데이터 |

### 2-6 화면 명세

> 프론트엔드 코드 기준이며, 화면이나 API 호출이 바뀌면 같은 PR에서 함께 수정합니다. ([작성 규칙](AGENTS.md#화면api-명세-관리))
> API 경로는 `/api/v1/user`(쇼핑몰), `/api/v1/admin`(관리자)을 생략해 적고, 상세는 [2-7 API 명세](#2-7-api-명세)를 참고합니다.

**쇼핑몰** — 독립 진입점 `frontend/shop/src/main.js`, 라우터 `frontend/shop/src/router/index.js`. 모든 화면이 `/` 경로를 쓰고 쿼리로 구분합니다. (`frontend/shop/src/`)

| 화면 | 경로 | 컴포넌트 | 호출 API |
| --- | --- | --- | --- |
| 공통 (최초 진입) | `/` | `StoreFront`, `BeautyShop` | 홈과 일반 상품 목록은 메뉴를 먼저 표시하고 `GET /products?page=…`, `GET /auth/session`, `GET /store-stock/stores`를 병렬 조회. 카드 표시 후 해당 상품만 `GET /products/stock`으로 재고 확인 |
| 공통 (헤더 로그아웃) | - | `BeautyShop` | `POST /auth/logout` |
| 공통 (찜·장바구니 변경) | - | `BeautyShop` | 로그인 시 `POST /auth/preferences`, 비로그인 시 브라우저에 저장 |
| 공통 (고객 행동 수집) | - | `BeautyShop` | 검색·카테고리·상세 표시, 장바구니 저장·주문 성공 후 `POST /auth/behavior`; 배너 ID·실제 이름·유입 경로 기록, Kafka ack 후 수집 성공 |
| 홈 | `/` | `BeautyShop` | `GET /products?page=1&page_size=10`으로 원본 리뷰수 기준 인기 상품 최대 10개 표시. 좋아요 선택 시 상품 카드에 빨간 하트 안내 표시. 헤더 오른쪽 `엄니도영 매장` hover 메뉴에서 현재 등록된 관심 매장을 표시하며, 헤더 클릭은 해당 매장 지도·주소로 이동. 매장 미등록이면 임의 지점을 기본 관심 매장으로 지정하지 않고 매장 찾기를 엶 |
| 홈 기획전 배너·선정 상품 | `/?banner={배너 ID}` | `BeautyShop` | 배너 전체 클릭 또는 `지금 보러가기`; 설날 배너 제목은 `설날을 더 특별하게`·`설날 필수 아이템`. 설날 설빔·수분·립·SNS 기획전 상품은 실제 상품명·카테고리·재고로 자동 선정, `GET /products/stock`으로 재고 갱신. 배너 클릭 후 `POST /auth/behavior` |
| 상품 목록·검색·찜한 상품 | `/?list={이름}` | `BeautyShop` | 전체 상품·카테고리는 `GET /products?page=…&page_size=20`으로 정렬·필터 적용 후 현재 페이지 카드와 이미지만 표시. 찜은 기존 카탈로그에서 선별. 자동완성은 상품명 최대 5개, 검색은 `GET /search/storefront/products`에 `sort=source_reviews` 전달 |
| 상품 상세 | `/?page=상품 상세&id={상품 ID}` | `BeautyShop`, `ProductDisclosure`, `ProductReviews`, `ProductQuestions`, `ProductGuide` | `GET /products`로 카탈로그를 조회하고 `GET /products/{pid}/stats`의 `detail_image_urls`와 `disclosure`로 상세 이미지와 등록된 고시를 표시한다. 주문하기 hover·클릭 메뉴에서 단독 주문 또는 장바구니 추가를 선택하고, 장바구니 추가 성공 시 장바구니 화면으로 이동한다. 좋아요 선택 시 빨간 하트 안내를 표시하고, 상단 리뷰수를 누르면 리뷰를 펼치고 해당 위치로 이동한다. 계정에 저장된 관심 매장을 표시하고 `GET /store-stock/stores/{store_code}`로 해당 매장 재고를 조회한다. 리뷰·공개 Q&A는 각각 `GET /products/{pid}/reviews`, `GET /products/{pid}/questions`로 조회한다. 고시·리뷰·공개 Q&A 목록 위 안내 문구와 예시 질문의 제목 접두어·작성자 표시는 생략한다. 리뷰 작성 권한은 주문 내역과 `GET /auth/session`으로 확인한다. |
| 브랜드관, 최근 본 상품 | `/?page={화면명}` | `BeautyShop` | 공통 API만 사용 |
| 랭킹, 신상품, 세일, 뷰티 추천 | - | `BeautyShop` | 임시 비활성화 (`catalog.js`의 `pausedMenus`) |
| 매장 재고 찾기 | `/?page=매장 재고 찾기` | `BeautyShop`, `StoreLocationMap` | `GET /store-stock/stores`, `GET /store-stock/stores/{store_code}`, `GET /store-stock/products/{product_id}`, 상품 검색 시 `GET /search/products`. OpenStreetMap 기반 단일 지도에 매장·허용된 GPS 위치 핀을 표시하고 핀 선택 시 이름·주소 팝업을 표시. 매장 위치 찾기에서 지도까지 이동, 현재 위치 재확인 시 내 위치 핀으로 이동, 휠 확대·축소. 가까운 매장 세 행에서 지도 위치 확인 또는 관심 매장 등록 |
| 장바구니 | `/?page=장바구니` | `BeautyShop` | 상품명·사진을 클릭하면 상품 상세로 이동. `GET /products/stock`, 로그인 후 수량 변경 시 `POST /auth/preferences` |
| 주문서 | `/?page=주문서` | `BeautyShop` | `GET /products/stock`, `GET /auth/delivery-addresses`로 최근 본인 주문 배송지를 조회하고 가장 최근 배송지 1개를 표시한다. 기본 배송지를 자동 입력하고 최근·저장 배송지를 왼쪽 정렬한다. 저장된 배송지 선택·추가와 다음에도 사용하기는 `POST /auth/preferences`를 이용하며 새 배송지 입력·미입력 사유를 안내한다. 장바구니 주문 `POST /auth/checkout`, 바로 구매 `POST /auth/direct-checkout` |
| 주문 완료 | `/?page=주문 완료` | `BeautyShop` | 공통 API만 사용 |
| 회원가입 | `/?page=회원가입` | `SignupForm` | 영문·특수문자 포함 8~128자 비밀번호 확인 후 `POST /auth/signup` |
| 로그인 | `/?page=로그인` | `MyPage` | `POST /auth/login`, 비회원 찜·장바구니가 있으면 `POST /auth/preferences`; 신규 비밀번호 규칙 안내, 기존 계정 로그인 허용 |
| 마이페이지 | `/?page=마이페이지` | `MyPage`, `OrderHistory` | 공통 API만 사용; 재입고 알림 메뉴·신청 숨김, 기존 알림 주소는 마이페이지로 이동 |
| 주문/배송 조회, 취소/반품/교환 내역 | `/?page={화면명}` | `OrderHistory` | 로그인 시 `GET /auth/orders/search`, 비로그인 시 로그인 안내 |
| 주문 상세 | `/?page=주문 상세` | `OrderDetail` | `GET /auth/session`(`cancellable`일 때만 취소 버튼 표시, 피킹이 시작되면 1:1 문의 안내), 취소·반품·교환 `POST /auth/claim` 후 `GET /products/stock`, 상품별 리뷰 등록 `POST /auth/review` |
| 리뷰 | `/?page=리뷰` | `MyPage`, `ReviewForm`, `ReviewStars` | 리뷰·상품명·주문번호 화면 내 검색, 상품 상세 이동, 삭제 확인 후 `POST /auth/review`; 별점 선택, 저장 실패 시 입력 유지 |
| 좋아요, 배송지 | `/?page={화면명}` | `MyPage` | 좋아요 상품 좌측 정렬, 배송지는 다음 주소 검색 우선 표시; 변경 시 `POST /auth/preferences` |
| 관심 매장 관리 | `/?page=관심 매장 관리` | `MyPage` | 매장 이름·관심 버튼 모두 관심 등록·해제, 검색 시 `GET /search/stores`, 변경 시 `POST /auth/preferences` |
| 회원정보 수정 | `/?page=회원정보 수정` | `ProfileEditor` | `POST /auth/profile`, `POST /auth/password` |
| 1:1 문의내역, 상품 Q&A 내역 | `/?page={화면명}` | `MyPage` | `POST /auth/inquiry`, 상품 Q&A의 상품 검색 시 `GET /search/products` |
| 개인정보 이용·제공 내역 | `/?page=개인정보 이용·제공 내역` | `MyPage` | `GET /auth/session` |
| 회원탈퇴 | `/?page=회원탈퇴` | `MyPage` | `POST /auth/withdraw`; 끝나지 않은 주문이 있으면 탈퇴하지 않고 이유 표시 |
| 고객센터 | `/?page=고객센터` | `MyPage` | `GET /search/faq` |

**관리자·기타** — 독립 진입점 `frontend/admin/src/main.js`, 라우터 `frontend/admin/src/router/index.js`. 분석 화면은 아직 시뮬레이션 데이터를 사용합니다. (`frontend/admin/src/`)

| 화면 | 경로 | 컴포넌트 | 호출 API |
| --- | --- | --- | --- |
| 로그인 | `/admin/login` | `LoginPage`, `LoginForm` (작업 중 만료되면 화면을 가리고 `LoginDialog`) | `POST /auth/login` |
| 관리자 공통 | `/admin/*` | `AdminLayout` (로그인하지 않으면 `/admin/login`으로 이동, 탭으로 돌아올 때와 저장 직전에 계정 재확인, 확인하지 못하면 `VerifyDialog`, 메뉴의 `가상 물류센터`는 `/warehouse/`를 새 탭으로 엶) | `GET /auth/session`, `POST /auth/logout` |
| 전국 물류 네트워크 | `/admin/network` | `NetworkPage`, `NetworkMap`(북쪽 고정, 드래그로 이동, 휠로 확대·축소, 권역 클릭으로 지역 3D 보기, 유형별 거점 도넛), `InventoryFilter`, `StoreScenePreview`, `FacilityDialog`(오프라인 매장 상세의 상품별 우선순위 아래에 3D 매장 시뮬레이션 표시, `DC-01`~`DC-05` 상세의 `물류센터 운영관리`는 `/warehouse/?center={센터 코드}`를 새 탭으로 엶), `IntegratedStock`(LOT 품절·부족 및 가까운 보유 매장 조회) | `GET /warehouses/inventory`, `GET /warehouses/products`, `GET /warehouses/products/{product_id}`, `GET /warehouses/{warehouse_id}/stock`, `GET /warehouses/products/totals`, `GET /inventory/integrated-stock/warehouses/{warehouse_id}`, `GET /inventory/integrated-stock/products/{product_id}`, `GET /api/v1/user/store-stock/stores/{store_code}/scene` |
| 오프라인 매장 | `/admin/store-simulations` | `StoreSimulationsPage` (지역·규모·상태 필터, 정렬·페이지 이동, 크기별 고객 수 무작위 배정) | `GET /inventory/store-scenes`, `POST /inventory/store-scenes/{store_code}`, `POST /inventory/store-scenes/visitors/all`, `POST /inventory/store-scenes/visitors/random`, `POST /inventory/store-scenes/{store_code}/simulation`, `POST /inventory/store-scenes/simulation/all` |
| 입출고 내역 | `/admin/network/movements` | `NetworkPage`, `InventoryMovements` | `GET /inventory/movements`로 실이력과 신규 이동 ID 조회 |
| 재고 현황·관리 | `/admin/network/stock` | `NetworkPage`, `FacilityDialog`, `StockOperation` | `GET /warehouses/inventory`, `GET /warehouses/products`, `GET /warehouses/products/{product_id}`, `GET /warehouses/{warehouse_id}/stock`, `GET /warehouses/products/totals`, `POST /inventory/lot-operations` |
| 주문 관리 | `/admin/orders` | `OrdersPage`(주문별 출고 센터와 출고 작업 상태 표시, 출고 작업이 있는 주문은 단계 변경 버튼 비활성화) | `GET /orders`, `POST /orders/{order_id}/stage`, `POST /orders/{order_id}/claim` |
| 문의 관리 | `/admin/inquiries` | `InquiriesPage` | `GET /inquiries`, `GET /inquiries/{inquiry_id}`, `POST /inquiries/{inquiry_id}/answer` |
| 상품 등록 | `/admin/products` | `ProductRegistration` | `GET /products/options`, 상품정보제공고시 13개 항목을 포함해 `POST /products`(입력 오류는 항목별로 표시), 발행 미확인 시 `POST /products/{product_id}/publish` |
| 데이터 분석 요약 | `/admin/analytics` | `AnalyticsPage` | 미연동 (`/analytics/*` 연동 예정) |
| 지도 연동 관제 | `/admin/analytics/monitor` | `MonitorPage` | 미연동 (`/analytics/*` 연동 예정) |
| 운영 계획 | `/admin/analytics/plan` | `PlanPage` | 없음 (화면 내 계산) |
| 서버 번호 확인 | `/server` | `ServerNumber` | 백엔드 호출 없음 (정적 파일 `/server_number.txt`) |

**가상 물류센터** — 독립 진입점 `frontend/warehouse/src/main.tsx`(React·Three.js), 라우터 없이 쿼리로 구분합니다. 운영에서는 관리자 호스트의 `/warehouse/` 아래에 배포하므로 아래 경로 앞에 `/warehouse`가 붙습니다. (`frontend/warehouse/src/`)

| 화면 | 경로 | 컴포넌트 | 호출 API |
| --- | --- | --- | --- |
| 가상 물류센터 (자유 플레이) | `/` | `App`, `StartScreen`, `GameCanvas`, `HUD`, `PDA`, `StatusBoard` | 미연동 (번들 시드 데이터 사용) |
| 가상 물류센터 (센터 운영) | `/?center={DC-01~DC-05}` | 자유 플레이와 동일, `LedgerLogin`, `SessionLock`, `CenterViews`, `StockViews`, `OrderViews`(`실제 주문` 카드. 시작하면 NPC가 실제 주문을 한 건씩 피킹·포장·출고) | 관리자 로그인 후 `GET /admin/auth/session`, `GET /admin/warehouses/{warehouse_id}/stock`, `GET /admin/inventory/movements`, `POST /admin/inventory/receipts`, `POST /admin/inventory/transfers`, `GET /user/products`(입장 준비가 끝난 뒤 조회). 실제 주문 처리를 시작하면 `GET /admin/shipments`, `POST /admin/shipments/claim`, `POST /admin/shipments/{shipment_id}/events`, `GET /admin/shipments/settings` (트럭·작업 진행 상황은 브라우저 `localStorage`로 공유) |

**3D 오프라인 매장** · 독립 실행 앱 `frontend/offline_store`

| 화면 | 경로 | 컴포넌트 | 호출 API |
| --- | --- | --- | --- |
| 매장 전체 보기·직원 시점·외관·강남점 운영 현황 | `/` | `main.ts`, `createWorld`, `buildStore`, `operations` | 미연동 (고객 구매 시뮬레이션, 매대별 예시 재고 조회·보충, 재고 경보) |
| 지점별 3D 매장 | `/assets/offline_store.html?warehouse_id={store_code}` | `createWorld` | `GET /api/v1/user/store-stock/stores/{store_code}/scene` |

### 2-7 API 명세

> 백엔드 코드 기준이며, 실제로 등록된 API만 적습니다. 전체 요청·응답 스키마는 백엔드 실행 후 `http://127.0.0.1:8000/docs`에서 확인합니다.

**공통 규칙**

- 성공 응답: `{"success": true, "data": ..., "message": ...}` (`GET /health` 제외)
- 업무 오류 응답: `{"success": false, "error": {"code": "...", "message": "..."}}`
- 인증 🔒: 로그인 시 발급되는 `omni_session` 쿠키가 필요하며, 없거나 만료되면 401을 반환합니다.
- `/auth`의 POST 요청은 `/auth/signup`을 제외하고 `X-Omni-Request: 1` 헤더가 필요합니다.
- 🔒 POST API는 `/auth/withdraw`를 제외하고 본문에 `user_id`, `revision`을 포함하며, 다른 창에서 먼저 변경됐으면 409를 반환합니다.

**시스템**

| 메서드 | 경로 | 설명 | 응답 |
| --- | --- | --- | --- |
| GET | `/health` | HAProxy 헬스 체크 | `{"status": "ok", "revision": "<실행 중인 커밋, 없으면 null>"}` |

**사용자 — `/api/v1/user`**

| 메서드 | 경로 | 인증 | 설명 | 주요 요청 | 응답 `data` |
| --- | --- | :---: | --- | --- | --- |
| GET | `/products` | | 상품 카드 페이지 조회, `page` 생략 시 기존 전체 카탈로그 | `page`(1부터), `page_size`(1~20), `sort`, `category_id`·`brand`(반복), `theme`, `tool`, `detail`(호환용) | 페이지는 `items`, `total`, `brands`, `page`, `page_size`. 전체는 `categories`, `products`(원본 리뷰수 `source_review_count` 포함), `links` |
| GET | `/products/stock` | | 상품별 최신 온라인 재고(중앙·지역 물류센터 재고 합계) 조회 | `ids` (쉼표로 구분, 최대 100개) | 상품 ID별 수량 |
| GET | `/products/{pid}/stats` | | 상품 상세·리뷰 집계 조회 | `pid` | MongoDB 설정 시 컬렉션 `cdc_shop_product`의 `product`, `detail_image_urls`, `reviews_capped`와 `cdc_shop_review`의 리뷰 건수를 합산한 `reviews`, `cdc_shop_product_disclosure`의 `disclosure` 반환. 저장된 `detail_image_urls`가 없으면 상품 ID로 계산해 반환. 상품이 없으면 `data: null`, 고시가 없으면 `disclosure: null`, MongoDB 오류 시 503. SQL 전용 환경은 `likes`, `stock`도 포함 |
| GET | `/products/{pid}/reviews` | | 상품 리뷰 목록 (CDC 문서 최신순, 동일 시각은 리뷰 번호 내림차순) | `limit`(1~50, 기본 10), `offset` | 열람 가능한 리뷰 수 `total`, 해당 리뷰 평점 `average`, 현재 페이지 `items` |
| GET | `/products/{pid}/questions` | | 공개 상품 Q&A 목록 (MongoDB 설정 시 `cdc_shop_product_question`, 공개 문의 뒤에 예시 표시) | `limit`(1~50, 기본 10), `offset` | `total`, `items` (회원 작성자 마스킹, 예시의 `id`는 음수) |
| GET | `/search/products` | | 매장 재고·상품 Q&A 등 상품 검색 | `q`(필수), `sort`, `category_id`, `brand`, `include_categories`, `page`, `page_size` | `items`(`source_review_count` 포함), `total`, `page`, `page_size` (MariaDB, 기본 `rank`는 상품명 일치 우선) |
| GET | `/search/storefront/products` | | 판매 페이지 메인 상품 검색·자동완성 | `q`(필수), `sort`(`source_reviews`는 상품명 일치 우선·원본 리뷰수 내림차순), `category_id`, `brand`, `include_categories`, `page`, `page_size` | `items`, `total`, `page`, `page_size` (기본 MariaDB, ES 사용 시 검색·정렬은 ES와 현재 재고·화면 집계는 MariaDB, 정확한 결과 0건일 때 ES는 3~12자 단어의 오타 1자 허용, ES 오류 503, 10,000건 조회 범위 초과 400) |
| GET | `/search/stores` | | DB 오프라인 매장 검색 (코드·이름·주소·권역·시, `stock_product_id`가 있으면 그 상품 매장 재고 많은 순) | `q`, `region`, `city`, `stock_product_id`, `page`, `page_size` | `items`(매장 ID `ST-…`), `total`, `page`, `page_size` |
| GET | `/search/faq` | | 자주 묻는 질문 검색 | `q` | 질문·답변 목록 |
| GET | `/store-stock/stores` | | 쇼핑몰 매장 목록 (관심·선호 매장 선택과 재고 조회 공통) | - | 매장 목록 |
| GET | `/store-stock/stores/{store_code}` | | 매장의 상품별 재고 (매장이 없으면 404) | `store_code` | 상품 ID별 수량 |
| GET | `/store-stock/stores/{store_code}/scene` | | 3D 매장 규모와 가상 방문 고객 수·실행 상태 조회 | `store_code` | `size`, `visitor_count`, `running` |
| GET | `/store-stock/products/{product_id}` | | 상품의 매장별 재고 | `product_id` | 매장 코드별 수량 |
| POST | `/auth/signup` | | 회원가입 (201) | `email`, `password`(영문·특수문자 포함 8~128자) | `null` |
| POST | `/auth/login` | | 로그인, 세션 쿠키 발급 (8시간) | `email`, `password` | 회원 정보 |
| GET | `/auth/session` | | 현재 로그인 회원 조회 | - | 회원 정보 (비로그인은 `null`), 주문마다 직접 취소 가능 여부 `cancellable` |
| GET | `/auth/delivery-addresses` | 🔒 | 본인의 최근 주문 배송지 조회 (8002, 8000 통합 앱에도 포함) | 세션 쿠키 | 최근 주문 20건에서 중복을 제외한 주소 최대 3건; 비로그인 401, private/no-store |
| GET | `/auth/orders/search` | 🔒 | 내 주문 검색 | `start`, `end`, `keyword`, `status`, `claims`, `page`, `page_size` | `items`(직접 취소 가능 여부 `cancellable` 포함), `total`, `page`, `page_size` |
| POST | `/auth/logout` | | 로그아웃, 쿠키 삭제 | - | `null` |
| POST | `/auth/withdraw` | 🔒 | 회원탈퇴 (배송이 끝나지 않았거나 반품·교환을 처리 중인 주문이 있으면 409 `ORDER_IN_PROGRESS`) | `password` | `null` |
| POST | `/auth/preferences` | 🔒 | 이름·찜·장바구니·배송지·관심 매장·재입고 알림 저장 (매장 ID는 DB 매장 `ST-…`, 없는 매장은 400, 기본 매장은 빠져 있어도 관심 매장에 유지) | `name`, `cart`, `likes`, `favorites`, `alerts`, `addresses` | `revision` |
| POST | `/auth/behavior` | | 회원·비회원 행동 수집 (8002, 통합 앱 8000에도 포함). `X-Omni-Request: 1` 필수 | `events`(1~20건): 이벤트·익명/세션 ID, UTC 시각, 유입 경로, 배너 ID·이름 또는 행동별 필드 | Kafka ack 후 202, `accepted_event_ids`, `stage: kafka`, `kafka_published: true`, `records`(topic/key/partition/offset); 장애 시 503, DB·LOT 변경 없음 |
| POST | `/auth/profile` | 🔒 | 회원정보 수정 (`preferred_store_id`는 DB 매장 `ST-…`) | `name`, `age`, `gender`, `preferred_store_id` | 회원 정보 |
| POST | `/auth/password` | 🔒 | 비밀번호 변경 후 전체 로그아웃 | `current`, `new_password`(영문·특수문자 포함 8~128자) | `null` |
| POST | `/auth/checkout` | 🔒 | 장바구니 주문 (배송지 우편번호 거리순으로 재고가 있는 물류센터 한 곳에서 출고, 없으면 409) | `address`, `amount`, `method` | 회원 정보 |
| POST | `/auth/direct-checkout` | 🔒 | 상품 바로 주문 (출고 규칙은 장바구니 주문과 같음) | `direct`(`id`, `quantity`), `address`, `amount`, `method` | 회원 정보 |
| POST | `/auth/claim` | 🔒 | 주문 취소·반품·교환 신청 (취소: 배송 중·배송 완료는 400, 출고 작업이 있는 주문은 피킹·포장 중에도 409) | `order`, `action` | 회원 정보 |
| POST | `/auth/review` | 🔒 | 리뷰 등록, `edit=true`면 본인 리뷰 수정, `remove=true`면 삭제 (동시 지정 불가) | `order`, `id`, `stars`, `body`, `remove`, `edit` | 회원 정보 |
| POST | `/auth/inquiry` | 🔒 | 1:1 문의·상품 Q&A 등록 | `category`, `product`, `title`, `body`, `public` | 회원 정보 |

- **회원 정보**: 프로필과 `revision`, 주문, 장바구니, 찜, 배송지, 관심 매장, 재입고 알림, 리뷰, 문의, 활동 내역을 포함합니다.

**관리자 공통 인증 — `/api/v1/admin`**

- 관리자 로그인으로 발급되는 `omni_admin_session` 쿠키가 필요하며, 없거나 만료되면 401을 반환합니다. 고객 로그인과는 별개입니다.
- 쿠키로 인증하는 POST 요청은 `X-Omni-Request: 1` 헤더도 필요합니다. (없으면 400)
- 남은 사용처가 없는지 확인할 때까지 기존 키도 허용합니다. 이제 이 키를 쓰는 화면은 없습니다. 거점별 재고는 `Authorization: Bearer {WAREHOUSE_ADMIN_KEY}`, 나머지는 `X-Admin-Token: {ADMIN_API_TOKEN}`입니다.
- `GET /warehouses/locations`만 인증 없이 열려 있습니다. 이제 부르는 화면이 없어, 화면 배포가 끝나면 막을 예정입니다.

**관리자 · 로그인 — `/api/v1/admin/auth`**

| 메서드 | 경로 | 설명 | 주요 요청 |
| --- | --- | --- | --- |
| POST | `/login` | 로그인, 세션 쿠키 발급 (기본 1시간, 연장 없음). 실패 401, 5번 틀리면 15분 잠금 | `email`, `password` |
| GET | `/session` | 로그인한 관리자 `admin_id`, `name`과 남은 시간 `expires_in`(초) 조회. `/login`도 같은 값을 반환 (로그인하지 않았으면 401) | - |
| POST | `/logout` | 로그아웃, 쿠키 삭제 | - |

**관리자 · 거점별 재고 — `/api/v1/admin/warehouses`**

| 메서드 | 경로 | 설명 | 주요 요청 |
| --- | --- | --- | --- |
| GET | `/locations` | 거점 위치 목록 (인증 불필요) | - |
| GET | `/inventory` | 거점별 재고·수용량·지연 현황. 활성화 시 재고 합계를 MongoDB에서 우선 조회 | - |
| GET | `/products` | 재고 조회용 상품 검색 | `q` (선택) |
| GET | `/products/totals` | 요청한 상품의 전국 재고 합계 (상품 번호별 수량) | `ids`(쉼표로 구분, 최대 100개) |
| GET | `/products/{product_id}` | 상품의 거점별 재고 분포 | `product_id` |
| GET | `/{warehouse_id}/stock` | 거점의 상품별 재고. 전국 합계는 `/products/totals`로 따로 조회 | `warehouse_id` |

**관리자 · 주문 관리 — `/api/v1/admin/orders`**

| 메서드 | 경로 | 설명 | 주요 요청 |
| --- | --- | --- | --- |
| GET | `(기본 경로)` | 전체 주문 목록 (출고 센터 ID·이름, 출고 작업 상태 `shipment_status` 포함. 출고 작업이 없으면 `null`) | `stage`(0~3), `claim_status`, `limit`, `offset` (모두 선택) |
| POST | `/{order_id}/stage` | 주문을 다음 단계로 변경 (단계가 이미 바뀌었거나 출고 작업이 있는 주문이면 409) | `expected_stage` |
| POST | `/{order_id}/claim` | 반품·교환 신청 처리 (반품 완료 시 출고한 물류센터로 재고 복구) | `decision`(`완료`, `거절`) |

**관리자 · 문의 관리 — `/api/v1/admin/inquiries`**

| 메서드 | 경로 | 설명 | 주요 요청 |
| --- | --- | --- | --- |
| GET | `(기본 경로)` | 1:1 문의·상품 Q&A 목록 | `answered`, `limit`, `offset`, `before_id` (모두 선택) |
| GET | `/{inquiry_id}` | 문의 상세 (없으면 404) | `inquiry_id` |
| POST | `/{inquiry_id}/answer` | 답변 등록·수정 (답변이 먼저 바뀌었으면 409) | `answer`, `expected_answer` |

**관리자 · 상품 등록 — `/api/v1/admin/products`**

[Kafka 설정과 재발행 방법](backend/README.md#관리자-상품-등록)을 참고하세요.

| 메서드 | 경로 | 설명 | 주요 요청 |
| --- | --- | --- | --- |
| GET | `/options` | 하위 카테고리와 입고 가능한 물류센터 조회 | - |
| POST | `(기본 경로)` | 상품·재고·상품정보제공고시 등록 후 상품과 고시를 Kafka 메시지 하나로 발행 (201 `product_id`, `published`, 코드 중복 409) | `source_goods_no`, `brand_name`, `product_name`, `category_id`, `list_price`, `sale_price`, `warehouse_id`, `quantity`, `disclosure`(고시 13개 항목, 모두 필수), 선택 `image_url`, `flags` |
| POST | `/{product_id}/publish` | OMNI 상품과 고시 재조회 후 메시지 재발행 (`product_id`, `published`) | `product_id` |

**관리자 · 재고 관리 — `/api/v1/admin/inventory`**

| 메서드 | 경로 | 설명 | 주요 요청 |
| --- | --- | --- | --- |
| POST | `/lot-operations` | 관리자 LOT 입고·출고·이동. 입출고는 중앙 물류센터만 가능, 중복 요청 방지와 LOT 이력 반환 | `request_id`, `action`, `warehouse_id`, `to_warehouse_id`(이동), `product_id`, `quantity` |
| POST | `/store-scenes/{store_code}` | 관리자 인증으로 지점의 3D 매장 규모와 가상 방문 고객 수 변경 | `store_code`, `size`, `visitor_count` |
| POST | `/store-scenes/visitors/all` | 관리자 인증으로 전국 오프라인 매장의 가상 방문 고객 수 변경 | `visitor_count` (0~20) |
| POST | `/store-scenes/visitors/random` | 관리자 인증으로 소형·중형·대형 매장에 지정 범위 내 가상 방문 고객 수를 각각 무작위 배정 | `small`, `medium`, `large`의 `minimum`·`maximum` (0~20) |
| GET | `/store-scenes` | 관리자 인증으로 오프라인 매장의 주소·규모·고객 수·실행 상태 목록 조회 | - |
| POST | `/store-scenes/{store_code}/simulation` | 관리자 인증으로 해당 매장 시뮬레이션을 시작·중지 | `store_code`, `running` |
| POST | `/store-scenes/simulation/all` | 관리자 인증으로 전체 매장 시뮬레이션을 시작·중지 | `running` |
| GET | `/integrated-stock/warehouses/{warehouse_id}` | 거점별 LOT 수량·상태·조회 시각·페이지 정보. 활성화 시 MongoDB 우선, MariaDB 대체 조회 | `warehouse_id`, 선택 `q`, `status`, `threshold`, `limit`, `offset` |
| GET | `/integrated-stock/products/{product_id}` | 전국 LOT 수량, 거점별 수량·상태, 가까운 보유 매장 · 활성화 시 MongoDB 우선, MariaDB 대체 조회 | `product_id`, 선택 `warehouse_id`, `threshold` |
| POST | `/receipts` | 물류센터 입고 (매장·허브 400, 없는 거점 404) | `warehouse_id`, `items`(`product_id`, `quantity` 1~1,000,000) |
| POST | `/adjustments` | 거점 재고 조정, 증감 수량 (0 미만이 되면 409, 전체 롤백) | `warehouse_id`, `items`(`product_id`, `quantity` ±) |
| POST | `/transfers` | 물류센터 → 다른 거점 이동 (상품 총재고 유지, 재고 부족 409) | `from_warehouse_id`, `to_warehouse_id`, `items` |
| GET | `/movements` | 재고 이동 이력, 최근순 (`transfer_id` 포함) | `warehouse_id`, `product_id`, `reason`, `order_id`, `limit`, `offset` (모두 선택) |

**관리자 · 출고 작업 — `/api/v1/admin/shipments`**

변경 API는 작업한 관리자를 남기므로 관리자 로그인이 필요합니다(공용 토큰은 401). 가상 물류센터(센터 운영)의 `실제 주문` 카드에서 사용하며, 스위치를 바꾸는 `PUT /settings`에 연결된 화면은 없습니다. [작업 규칙과 스위치](backend/README.md#출고-작업-피킹포장출고)를 참고하세요.

| 메서드 | 경로 | 설명 | 주요 요청 |
| --- | --- | --- | --- |
| GET | `(기본 경로)` | 출고 작업 목록, 상품별 LOT 포함 (상태를 지정하지 않으면 출고 전 작업) | `warehouse_id`, `status`, `limit`, `offset` (모두 선택) |
| POST | `/claim` | 이 센터에서 처리할 작업 하나를 2분 동안 맡기. 다시 호출하면 연장, 없으면 `null` | `warehouse_id` |
| POST | `/{shipment_id}/events` | 맡은 작업의 다음 단계 기록 (같은 요청 반복은 `changed: false`, 순서가 틀리거나 맡지 않았으면 409) | `event_type`(`PICKING_STARTED`~`SHIPPING_COMPLETED`) |
| GET | `/settings` | 스위치, 마지막 변경, 자동 작업자 동작 여부, 단계별 작업 시간 | - |
| PUT | `/settings` | 스위치 켜기·끄기 (자동 작업자가 멈춰 있으면 켜기 409) | `enabled` |

**관리자 · 물류 네트워크 — `/api/v1/admin/logistics-network`**

| 메서드 | 경로 | 설명 | 주요 요청 |
| --- | --- | --- | --- |
| GET | `/overview` | 거점 수, 운행 차량 수, 지연 건수 요약 | - |
| GET | `/facilities` | 거점 목록 | `facility_type`, `region`, `keyword` (모두 선택) |
| GET | `/facilities/{facility_id}` | 거점 상세 (없으면 404) | `facility_id` |
| GET | `/facilities/{facility_id}/summary` | 거점 재고·당일 입출고 요약 (없으면 404) | `facility_id` |
| GET | `/routes` | 운송 경로 목록 | `origin_facility_id`, `destination_facility_id` (모두 선택) |
| GET | `/vehicles` | 차량 목록 | `status` (선택) |

**관리자 · 데이터 분석 — `/api/v1/admin/analytics`**

공통 요청: `start_date`, `end_date`(필수, `YYYY-MM-DD`), `facility_id`, `facility_type`, `region`(선택)

| 메서드 | 경로 | 설명 | 추가 요청 |
| --- | --- | --- | --- |
| GET | `/summary` | 핵심 지표와 이상 징후 건수 | - |
| GET | `/facility-comparison` | 거점별 지표 비교 | - |
| GET | `/facility-productivity` | 거점별 처리 생산성 | - |
| GET | `/delivery-delays` | 거점별 배송 지연율 | - |
| GET | `/replenishment-efficiency` | 매장 재고 보충 효율 | - |
| GET | `/demand-forecast` | 수요 예측 | `horizon_days`(1~30, 기본 7), `sku_id` (모두 선택) |
| GET | `/anomalies` | 이상 징후 목록 | - |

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
| MariaDB 장애 | DB 복구 및 데이터 정합성 확인 | |
| Elasticsearch 장애 | 검색 서비스 복구 및 색인 정합성 확인 | |
| Jenkins 배포 실패 | 기존 서비스 유지 및 배포 재시도 | |
| HAProxy 장애 | 로드밸런서 복구 | |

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

Node.js 24에서 필요한 애플리케이션을 독립 실행합니다.

```sh
cd frontend/shop
npm ci
npm run dev
```

고객 사이트는 `http://localhost:5173/`입니다. 관리자는 별도 터미널에서 `frontend/admin`으로 이동하여 같은 명령을 실행하면 `http://localhost:5174/admin/network`에서 확인할 수 있습니다. 각 앱의 `npm test`와 `npm run build`가 해당 앱만 검증·빌드하며 결과는 각 디렉터리의 `dist/`에 생성됩니다.

가상 물류센터는 `frontend/warehouse`에서 같은 명령으로 실행합니다. 기본 포트가 고객 사이트와 같은 5173이므로 함께 실행할 때는 `npm run dev -- --port 5175`처럼 포트를 지정합니다. 운영에는 `🖥️ Frontend` + `🏭 Warehouse` 라벨로 배포합니다.

센터 운영 모드(`/?center=DC-01`~`DC-05`)는 실제 재고를 사용합니다. 백엔드를 8000번 포트(다른 포트면 `OMNI_DEV_API_PORT`)로 실행하고, 관리자 사이트(5174번 포트)에서 로그인합니다. **입고·출고를 등록하면 연결된 DB의 재고와 쇼핑몰 주문 가능 수량이 바로 바뀝니다.**

자세한 구성은 [고객 README](frontend/shop/README.md), [관리자 README](frontend/admin/README.md), [가상 물류센터 README](frontend/warehouse/README.md)를 참고합니다.

### 배포

서버 구성은 [2-1 전체 아키텍처](#2-1-전체-아키텍처)를 참고합니다. 배포 순서는 [배포 가이드](docs/deploy_guide.md)를 따릅니다.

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
| PR 라벨 | 작업 영역 라벨을 모두 지정, 프론트엔드는 `🛍️ Shop`·`🛠️ Admin`·`🏭 Warehouse`로 앱 구분 ([목록](docs/git_convention.md#pr-라벨), [배포 규칙](AGENTS.md#deployment-rules)) | `🖥️ Frontend` + `🛍️ Shop` |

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
| [frontend/shop/README.md](frontend/shop/README.md) | 고객 사이트 설치·실행·기능·테스트 |
| [frontend/admin/README.md](frontend/admin/README.md) | 관리자 설치·실행·물류·분석·테스트 |
| [pipeline/README.md](pipeline/README.md) | 데이터 파이프라인 |
| [infra/README.md](infra/README.md) | 인프라·배포 |
| [metadata/README.md](metadata/README.md) | 데이터 명세 |
| [docs/git_convention.md](docs/git_convention.md) | GitHub 협업 및 커밋 컨벤션 |
| [docs/deploy_guide.md](docs/deploy_guide.md) | 배포 순서와 문제 발생 시 처리 (팀원·AI 공통) |
| [docs/stock_query_speed_report.md](docs/stock_query_speed_report.md) | 온라인 재고 조회 속도 개선 전후 비교 |
| [docs/AGENTS.md](docs/AGENTS.md) | 프로젝트 개요와 개발·안전 규칙 |
| [meetings/](meetings/) | 데일리 회의록 |
