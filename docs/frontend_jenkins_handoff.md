# 고객·관리자 독립 프론트엔드 Jenkins 적용 가이드

## 빌드 계약

| 항목 | 고객 쇼핑몰 | 관리자 |
| --- | --- | --- |
| 작업 디렉터리 | `frontend/shop` | `frontend/admin` |
| 설치 | `npm ci` | `npm ci` |
| 검증 | `npm test` | `npm test` |
| 빌드 | `npm run build` | `npm run build` |
| 결과 | `frontend/shop/dist` | `frontend/admin/dist` |
| 도메인 | `www.omni.o-r.kr` | `admin.omni.o-r.kr` |
| 시작 경로 | `/` | `/` → `/admin/network` |
| 개발 포트 | 5173 | 5174 |

Node.js 24와 각 앱의 package-lock.json을 사용합니다. 루트 frontend에는 package.json이 없으므로 `cd frontend && npm ci`는 실행할 수 없습니다. 기존 Jenkins 스크립트는 아래 경로를 적용하기 전에는 이 구조를 빌드할 수 없습니다. 배포 작업이 활성화된 main에 통합할 때는 이 빌드 계약과 파이프라인을 함께 맞춰야 합니다.

## 수정할 파일과 항목

| 파일 | 기존 참조 | 적용할 참조·동작 |
| --- | --- | --- |
| `infra/jenkins/frontend/Jenkinsfile`, Vue build 단계 | `cd frontend`, `npm ci`, 모드별 build | 저장소 루트에서 앱별 `npm --prefix frontend/shop ci`, `npm --prefix frontend/admin ci`, 각 `npm test` 실행 |
| 같은 파일, 홈 초기화 검증 | `frontend/tests/storefront_startup.test.js` | `frontend/shop/tests/storefront_startup.test.js`; shop 작업 디렉터리 기준 실행 |
| 같은 파일, 고객 빌드 선택 | `OMNI_SPLIT_FRONTEND`, `build:user`, `mv dist_user dist`, 통합 build 분기 | 고객은 항상 `frontend/shop/dist`; 관리자 산출물과 혼합하지 않음 |
| 같은 파일, 고객 HTML 해시 | `frontend/dist/index.html` | `frontend/shop/dist/index.html` |
| 같은 파일, 고객 파일 검증 명령 | `cd frontend/dist` | `cd frontend/shop/dist` |
| 같은 파일, 관리자 검증 | `check_admin.sh frontend/dist_admin/index.html` | `check_admin.sh frontend/admin/dist/index.html` (배포 직후 및 최종 검증 모두) |
| `infra/jenkins/frontend/admin/Jenkinsfile` | `cd frontend`, `npm run build:admin` | `cd frontend/admin`, `npm ci`, `npm test` |
| `infra/jenkins/frontend/admin/deploy.groovy` | `frontend/dist_admin` | `frontend/admin/dist` (작업 경로, manifest 해시, sourceFiles, removePrefix 모두) |
| `infra/jenkins/frontend/test_pipeline.groovy` | 기존 빌드 명령·dist_admin 검증 | 새 앱별 명령·산출물 경로 기대값으로 갱신 |
| `infra/jenkins/frontend/README.md`, `infra/nginx/README.md` | 통합 빌드 및 build:user/admin 안내 | 독립 앱 빌드 경로·실제 배포 동작과 일치하도록 갱신 |

### 작업 디렉터리 변경 시 주의

고객 업로드 임시 경로는 저장소 루트의 `omni-upload` 계약을 유지합니다. 예전 `cd frontend` 아래의 `../omni-upload`를 `cd frontend/shop`에서 그대로 실행하면 frontend/omni-upload가 되어 SSH 전송 소스와 달라집니다. 저장소 루트 기준 명령을 쓰거나 경로를 명시합니다.

```sh
# 저장소 루트에서 실행하는 빌드·검증 예시
npm --prefix frontend/shop ci
npm --prefix frontend/shop test
npm --prefix frontend/admin ci
npm --prefix frontend/admin test
# npm test는 해당 앱의 production build를 포함합니다.
test -s frontend/shop/dist/index.html
test -s frontend/admin/dist/index.html
```

고객 릴리스 주석은 `frontend/shop/dist/index.html`에 `<!-- omni COMMIT-BUILD -->`, 관리자 주석은 `frontend/admin/dist/index.html`에 `<!-- omni-admin COMMIT-BUILD -->` 형식으로 유지합니다. 실제 값은 기존 RELEASE 변수를 사용합니다. 고객 HTML 이름 변경, 파일 목록 검증, 업로드, 관리자 manifest 생성·검증은 기존 절차를 유지합니다.

## Jenkins 대시보드와 서버

- 저장소 Pipeline script 경로는 현재 `infra/jenkins/frontend/Jenkinsfile`, 관리자 수동 작업은 `infra/jenkins/frontend/admin/Jenkinsfile`입니다. 소스 폴더가 나뉘어도 Script Path를 frontend/shop 등으로 바꾸는 것은 아닙니다.
- 현재 Publish Over SSH 이름·SSH Credentials·Remote Directory·웹 루트·HAProxy ACL·TLS·인증서는 폴더 분리로 바뀌지 않습니다. 기존 값을 그대로 사용하고 새 Credential을 만들지 않습니다.
- 기존 프론트 Job은 고객과 관리자 배포를 함께 수행합니다. 소스 분리만으로 Job·서버가 독립 배포되는 것은 아닙니다. Job을 독립시킬 경우 트리거·라벨·동시 실행 잠금·각 도메인 검증 범위를 별도로 정의해야 합니다.
- 현재 Blue/Green 라벨은 대상 서버를 뜻합니다. 고객·관리자 서비스 구분 라벨이 아닙니다. 앱을 독립 배포하려면 기존 라벨 판별을 그대로 재사용할지 확인합니다.
- Nginx의 고객·관리자 document root는 현재 설정을 먼저 확인합니다. 앱 산출물은 서로 다른 웹 루트에만 복사하고, `/api/` 라우팅·HTTPS·SPA fallback을 유지합니다.
- 고객 `/server`는 기존 `server_number.txt`를 사용합니다. 관리자에서도 `/server`를 제공하려면 관리자 웹 루트에 식별 파일을 생성하는 기존 절차 유무를 확인합니다. 해당 파일을 저장소 public 폴더에 고정하지 않습니다.

## 적용 검증과 복구

1. 두 앱을 각각 npm ci/test로 검증하고 다른 앱이 없는 환경에서도 빌드되는지 확인합니다.
2. 파이프라인 경로 모의 테스트와 기존 HAProxy·배포 검증 테스트를 실행합니다.
3. 대기 서버부터 배포하고 실제 활성 상태를 확인한 뒤 기존 Blue-Green 절차로 전환합니다. 두 서버를 동시에 중단하지 않습니다.
4. 고객 도메인의 상품·회원 화면, 관리자 도메인의 지도·주문·문의 및 직접 URL 새로고침을 확인합니다. HTML 릴리스·JS 응답·관리자 manifest를 대조합니다.
5. 실패 시 기존 릴리스와 HAProxy 복구 절차를 사용합니다. 이전 산출물은 보관하며 기존 서버를 초기화하거나 웹 루트를 일괄 삭제하지 않습니다.

이 문서는 적용 지침입니다. 문서 작성으로 Jenkins 작업이나 운영 서버 설정이 변경되지는 않습니다.
