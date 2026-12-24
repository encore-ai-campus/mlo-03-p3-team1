# 3D 가상 물류센터

React·Three.js 독립 애플리케이션입니다. 설치·실행·테스트·빌드는 이 디렉터리에서 수행합니다. 라우터 없이 쿼리로 모드를 구분합니다.

| 모드 | 경로 | 데이터 |
| --- | --- | --- |
| 자유 플레이 | `/` | 번들 시드 데이터 (백엔드 불필요) |
| 센터 운영 | `/?center=DC-01` ~ `DC-05` | 실제 재고 API |

`?npcs=41`처럼 NPC 수를 바꿀 수 있습니다(기본 6명, 최대 41명).

## 실행

Node.js 24를 사용합니다. 테스트에는 22.12 이상이 필요합니다.

```sh
cd frontend/warehouse
npm ci
npm run dev -- --port 5175
```

개발 주소는 `http://localhost:5175/`입니다. 포트를 지정하지 않으면 고객 사이트와 같은 5173을 씁니다.

### 센터 운영 모드

**입고·출고를 등록하면 연결된 DB의 재고와 쇼핑몰 주문 가능 수량이 바로 바뀝니다.**

1. `backend/.env`의 DB 접속 정보와 `WAREHOUSE_ADMIN_KEY`, `ADMIN_API_TOKEN`을 채웁니다. 두 키가 비어 있으면 연결할 수 없습니다.
2. 기본 API(8000)와 상품 API(8002)를 실행합니다. 포트를 바꾸면 각각 `OMNI_DEV_API_PORT`, `OMNI_DEV_PRODUCT_API_PORT`로 지정합니다. 공유 DB를 쓰는 로컬 백엔드는 `ORDER_STAGE_INTERVAL_SECONDS=0`으로 두어 주문 단계 자동 진행을 끄는 것을 권장합니다.
3. `/?center=DC-01`에 접속해 재고 조회 키(`WAREHOUSE_ADMIN_KEY`)와 관리자 토큰(`ADMIN_API_TOKEN`)을 입력합니다. 저장하지 않으므로 새로고침하면 다시 입력합니다.

## 테스트와 빌드

```sh
npm test
npm run build
```

## 배포

운영 주소는 `https://admin.omni.o-r.kr/warehouse/`이며 끝의 `/`까지 입력합니다. PR에 `🖥️ Frontend`와 `🏭 Warehouse` 라벨을 붙여 `main`에 머지하면 Jenkins가 두 Nginx 서버에 배포합니다. 라벨이 없으면 배포하지 않습니다. 검증과 복구 방식은 [Jenkins 배포 문서](../../infra/jenkins/frontend/README.md#가상-물류센터-배포)를 참고합니다.

하위 경로로 배포하므로 운영 빌드에는 `--base=/warehouse/`가 필요합니다. Git Bash는 이 값을 Windows 경로로 바꾸므로 직접 빌드할 때는 PowerShell을 쓰거나 앞에 `MSYS_NO_PATHCONV=1`을 붙입니다.

화면·API 기준 명세는 [루트 README](../../README.md#2-6-화면-명세)에서 관리합니다.
