# OMNI Vue 3 프론트엔드

Node.js 24 환경에서 `frontend/`로 이동해 최초 한 번 `npm ci`를 실행합니다.
`npm run dev`로 개발 서버를 시작하고 `npm test`로 빌드와 테스트를 실행합니다.

## 화면별 소스 위치

- `src/stores/` — 엄니도영 고객 쇼핑몰의 화면, 컴포넌트, 스타일 및 서비스. 정적 이미지는 기존 URL을 유지하기 위해 `public/shop/`에 둡니다.
- `src/admin/` — 관리자 네트워크와 분석 화면
- `src/router/index.js` — 공통 라우터. 배포 확인용 `/server` 화면은 `src/views/home/ServerNumber.vue`에 둡니다.

## 관리자 화면 공동 작업

- 지도는 `/api/v1/admin/warehouses/locations`에서 2026년 9월 소상공인시장진흥공단 상가정보 기반 매장과 모의 물류 거점을 가져옵니다. API 연결 실패 시 안내와 함께 기존 모의 지도를 표시합니다. 매장 배송 경로는 같은 권역의 가까운 실제 매장으로 끝점을 조정한 시연용 경로입니다.
- 상태는 정상(올리브 그린), 재고 부족(코랄), 재고 과잉(노랑), 배송 지연(보라)으로 표시합니다. 마커를 가리키거나 선택해 상태를 확인합니다.
- [재고 API 설정](../backend/warehouse.md) 후 지도에서 관리자 조회 키를 입력합니다. 키는 페이지 메모리에만 유지합니다. 상품명·브랜드·ID로 조회한 뒤 상품을 선택하면 보유 수량순으로 거점을 표시합니다. 상세에서 거점별 모의 배분과 상품 전체 재고를 구분합니다. 재고 잠금 시 키와 조회 결과를 비웁니다.

관리자 네트워크는 [리얼리티 뷰 참고 글](https://www.hugowellbeing.com/entry/테슬라-화면이-GTA가-됐다-FSD-v15-리얼리티-뷰)의 차량 후방 시점을 참고한 Three.js 주간 주행 화면으로 시작합니다. WebGL 2를 사용할 수 없거나 분석 화면에서 특정 거점으로 돌아오면 지도를 먼저 표시합니다.

- 주행 화면에서 차량을 선택하고 진행 막대를 움직여 노선의 원하는 구간을 봅니다. 드래그로 좌우 시점을 바꾸고 카메라 버튼으로 후방과 상공을 전환합니다. 기본 진행률은 시연용 31%이며 도착하면 정지합니다.
- 분할 화면은 선택한 차량의 진행률을 지도와 공유합니다. 지도에서는 권역, 거점, 노선, 운영 알림을 조회합니다.
- 주행 화면에 남은 거리, 한국 시간 기준 도착 예정 시각과 운송 상태를 표시합니다. 실제 배차표가 없어 시뮬레이션 기준 속도로 도착 시각을 추정합니다. 배송 지연 상태인 목적지는 15분 지연으로 시작합니다.
- 지도에서 거점을 선택하면 큰 상세 창이 열립니다. 기존 관리자 조회 키를 입력한 후 입출고 내역과 상품별 재고를 조회합니다. 시작일·종료일(양쪽 포함), 입고·출고, 상품명·브랜드·상품 ID로 검색할 수 있습니다.
- 현재 DB에 입출고 원장이 없어 조회 시점의 거점별 상품 배분 재고에서 최근 30일 내역을 역산합니다. 현재 보유한 상품만 포함되는 모의 자료이며 전표로 저장되지 않습니다. 배분 재고가 바뀌면 모의 이력도 달라질 수 있습니다.
- 지도에서 권역·거점 유형·운영 상태와 이름 또는 ID를 조합해 검색합니다. 거점 상세의 수용량과 입고 일정, 출고 대기는 시연용이며 적재율 90% 이상을 재고 과잉으로 표시합니다. 실적 미집계와 재고 미보관은 0과 구분합니다.
- 선택 거점에 도착하는 차량은 올리브 그린 입고, 출발하는 차량은 코랄 출고입니다. 그 외 간선은 도착지 입고, 매장 배송은 출발지 출고 기준입니다. 확대하거나 차량을 선택하면 출발지와 도착지를 표시합니다.
- 지도 확대 시 브라우저가 화면 범위의 OpenStreetMap 타일을 요청합니다. 외부 연결이 불가능하면 내장 지형과 도로를 사용합니다.
- 노선 길이와 회전 방향은 경로 좌표에서 계산합니다. 3D 도로의 곡률은 제한되며 주변 건물, 가로수, 교통은 절차적으로 생성한 가상 환경입니다. 실제 현장 영상이나 차량 센서 데이터는 사용하지 않습니다.

[관리자 홈](http://localhost:5173/admin)은 전국 물류 네트워크로 연결됩니다. `/`는 [엄니도영 고객용 스토어](shop_guide.md)이며 배포 서버 번호는 `/server`에서 확인합니다.

| 담당 | 경로 | 전용 디렉터리 | 작업 범위 |
| --- | --- | --- | --- |
| A · Level 1 | `/admin/network` | `src/admin/network/` | 거점 지도, 차량과 경로, 검색, 알림, 거점 요약 |
| B · Level 4 | `/admin/analytics` | `src/admin/analytics/` | 하위 탭 3개: 분석 요약(`/admin/analytics`), 지도 연동 관제(`/monitor`), 운영 계획 그리드(`/plan`) |

- 동일한 기준 커밋에서 각자 브랜치를 만들고 전용 디렉터리 안에 컴포넌트, 로직, 스타일을 추가합니다. 개별 테스트는 해당 디렉터리에 두고 서로의 화면 모듈을 직접 가져오지 않습니다.
- 공통 메뉴는 `src/admin/AdminLayout.vue`, 스타일은 `admin.css`, 라우팅은 `src/router/index.js`에서 관리합니다. 공통 변경은 별도 PR로 조율합니다.
- 두 화면은 `src/admin/shared/simulation.js`의 읽기 전용 거점 정보를 공유합니다. 선택한 거점은 `?facility=DC-02`처럼 ID로 전달합니다. ID가 없거나 유효하지 않으면 지도는 전국의 중앙센터를, 분석은 전국 집계를 표시합니다.
- 네트워크는 Deck.gl의 WebMercatorViewport와 Canvas 2D로 17개 시도와 도로망을 표시합니다. 권역을 누르면 지역센터와 매장이 나타납니다. 운송 탭에서 차량을 선택해 개별 노선을 확대할 수 있습니다. 재생 속도는 모의 시간 기준이며 동작 줄이기 설정 시 정지 상태로 시작합니다.
- [올리브영 국내 매장 수](https://corp.oliveyoung.com/ko/about/business)와 [2026년 7월 MFC 현황](https://corp.oliveyoung.com/ko/newsroom/press/132)을 참고해 매장 1,360개와 지역센터 25개를 배치했습니다. 권역별 중앙센터 6개와 기존 대전 허브·부산 터미널은 별도입니다. 거점별 배분·좌표·차량은 모의 데이터이며 실제 매장 주소나 실시간 GPS 정보가 아닙니다.
- `korea.json` 경계는 [geoBoundaries gbOpen KOR ADM1](https://www.geoboundaries.org/api/current/gbOpen/KOR/ADM1/)의 Natural Earth 2021 자료(공개 도메인, KOR-ADM1-68945753)입니다. `terrain.webp`는 [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)의 고도값으로 생성한 음영 기복도입니다. [출처 및 이용 조건](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)
- `roads.json`과 `network.json`은 [Geofabrik 대한민국 추출본](https://download.geofabrik.de/asia/south-korea.html)을 가공한 데이터로 © OpenStreetMap contributors, [ODbL 1.0](https://www.openstreetmap.org/copyright)이 적용됩니다. 2026-12-18 기준 주요 도로의 연결성과 일방통행을 반영해 거점을 도로 노드에 배치하고 도로 등급별 가중치와 최단 경로로 노선을 구성했습니다. 회전 제한, 공사, 실시간 교통은 반영하지 않으며 내비게이션 용도로 사용할 수 없습니다.
- 네트워크에서 인천은 지역 물류센터로 분류하고 분석 연동 ID `WH-01`을 유지합니다. 강릉·천안·제주·서귀포는 네트워크 전용 예시로 분석 링크가 없습니다. 수요는 거점별 처리 수요이며 전국 합계에는 여러 거점에서 처리한 물량이 중복될 수 있습니다. 내일 수요는 최근 3일 평균입니다.
- `npm run build:user`는 `dist_user/`에 쇼핑몰만, `npm run build:admin`은 `dist_admin/`에 관리자만 빌드합니다. 관리자 전용 도메인의 루트는 `/admin/network`로 연결됩니다. 기존 통합 모드와 [Nginx 전환 절차](../infra/nginx/README.md)를 구분합니다. 현재 관리자 시뮬레이션은 공개 화면이며 실제 데이터 연동 시 서버에서 관리자 권한을 검증해야 합니다.
- 지도 연동 관제는 `simulation.js` 거점의 최근 7일 값 앞에 거점 ID로 고정한 난수 7일을 붙여 14일 추이를 보여 주고, 지도 경계와 좌표는 네트워크 화면의 `korea.json`·`routes.js`를 씁니다. 운영 계획 그리드의 계획 값과 물류비 예산(2억 5천만 원)은 시연용이며 화면에서만 바뀌고 저장되지 않습니다. 백엔드 분석 API를 연동할 때는 `dashboard_data.js`의 반환 형태만 맞춰 교체합니다.
- 통합 확인은 원주 센터 선택 → 거점 데이터 분석 → 비교표의 원주 센터 클릭 순서로 진행합니다. 두 화면에서 같은 거점이 선택되어야 합니다.

### 배포 서버 구분 (`server_number.txt`)

Jenkins 프론트엔드 배포(`infra/jenkins/frontend/Jenkinsfile`)가 서버마다 `/var/www/html/server_number.txt`를 `서버번호 IP뒷자리` 형식으로 만듭니다. 탭 제목과 홈 화면이 모두 이 파일 하나를 읽습니다.

| 서버 | IP | `server_number.txt` | 탭 제목 | 홈 화면 |
| --- | --- | --- | --- | --- |
| Nginx-01 (Blue) | 192.168.0.125 | `1 125` | `물류 관리 테스트 Frontend (OMNI #1 · .125)` | `1` |
| Nginx-02 (Green) | 192.168.0.126 | `2 126` | `물류 관리 테스트 Frontend (OMNI #2 · .126)` | `2` |

- `index.html`: 로드 시 한 번 읽어 탭 제목 끝에 붙입니다. 서버 번호만 있으면 `(OMNI #1)`, 파일이 없거나 형식이 다르면 제목을 그대로 둡니다(로컬 개발 환경 포함).
- `src/views/home/ServerNumber.vue`: 2초마다 읽어 첫 번째 값(서버 번호)만 표시합니다.

모든 서버에 같은 `index.html`이 배포되므로 번호는 HTML이 아니라 이 파일에서 읽습니다. 배포할 때마다 Jenkins가 다시 만들므로 서버에서 직접 고치지 않고, `frontend/public/`에도 추가하지 않습니다.

배포 후에는 각 서버에 직접 요청해 번호 파일과 배포된 빌드를 확인합니다.

```sh
curl http://192.168.0.125/server_number.txt   # 1 125
curl http://192.168.0.126/server_number.txt   # 2 126
curl -s http://192.168.0.125/ | grep -o '<!-- omni [^ ]* -->'   # 배포된 커밋-빌드 번호
```

## 디렉터리 구성

| 경로 | 역할 |
| --- | --- |
| `index.html` | Vue 앱이 표시될 영역과 진입 스크립트 지정 |
| `src/main.js` | Vue 앱 생성, 라우터 등록, 전역 스타일 적용 |
| `src/App.vue` | 공통 화면 구조와 현재 경로에 해당하는 화면 표시 |
| `src/router/index.js` | 경로와 화면 연결, 현재 홈 화면 정의 |
| `public/images/` | URL로 직접 참조하는 정적 이미지 |
| `src/assets/images/`, `src/assets/icons/` | 컴포넌트에서 불러오는 이미지와 아이콘 |
| `src/assets/styles/reset.css` | 브라우저 기본 여백과 입력 요소 스타일 정리 |
| `src/assets/styles/main.css` | 전역 글꼴, 색상, 본문 너비와 여백 설정 |
| `src/components/{common,layout}/` | 공통 UI와 레이아웃 컴포넌트 |
| `src/components/{product,inventory,logistics}/` | 상품, 재고, 물류 화면에서 재사용하는 컴포넌트 |
| `src/views/{home,product,inventory,order,logistics,dashboard}/` | 홈, 상품, 재고, 주문, 물류, 대시보드 페이지 |
| `src/stores/` | 여러 화면에서 공유하는 상태 관리 |
| `src/services/` | 백엔드 API 호출과 응답 처리 |
| `src/utils/` | 공통 유틸리티 함수 |

### 빈 폴더 관리

Git은 빈 폴더를 추적하지 않으므로 아직 소스 코드나 이미지가 없는 폴더에 빈 파일인 `.gitkeep`을 추가했습니다. 이 파일을 함께 커밋하면 팀원이 저장소를 내려받을 때도 같은 디렉터리 구조가 유지됩니다.

`.gitkeep`은 관례적으로 사용하는 파일명입니다. 해당 폴더에 Git이 추적하는 파일을 추가하면 그 폴더의 `.gitkeep`은 삭제해도 됩니다.
