# Vue 3 프론트엔드

사용자 화면을 구성하고 사용자 입력을 처리하는 코드를 관리합니다. 현재 구현된 화면은 홈(`/`) 하나입니다. Vue Router가 홈 경로를 처리하고 화면에 **물류 관리**라는 제목을 표시합니다. 백엔드나 DB를 실행하지 않아도 확인할 수 있습니다.

## 설치 및 실행

현재 저장소에는 `package.json`과 Vite 설정 파일이 없습니다. 아래는 로컬에서 처음 실행하기 위해 두 파일을 만들고 개발 환경을 구성하는 방법입니다.

Node.js 24와 npm을 설치한 뒤 `frontend/`에서 다음 명령을 실행합니다.

```sh
npm init -y
npm install vue@3 vue-router@4
npm install -D vite@7 @vitejs/plugin-vue@6
npm pkg set scripts.dev=vite
```

Vue 단일 파일 컴포넌트(`.vue`)를 사용할 수 있도록 `frontend/vite.config.mjs`를 만들고 다음 내용을 작성합니다.

```js
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
})
```

초기 설정을 마치면 다음 명령으로 개발 서버를 실행합니다. 이후에는 이 명령만 실행하면 됩니다.

```sh
npm run dev
```

## 동작 확인

브라우저에서 [http://localhost:5173/](http://localhost:5173/)를 엽니다. 포트가 이미 사용 중이면 터미널의 `Local` 항목에 표시된 주소를 사용합니다.

브라우저 탭과 본문에 **물류 관리**가 표시되면 정상입니다. 현재 홈 화면은 API 요청을 보내지 않습니다.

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
