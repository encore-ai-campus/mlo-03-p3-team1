# OMNI 프론트엔드

| 애플리케이션 | 문서 | 개발 주소 | 빌드 결과 |
| --- | --- | --- | --- |
| 엄니도영 고객 쇼핑몰 | [shop/README.md](shop/README.md) | http://localhost:5173 | `shop/dist/` |
| OMNI 관리자 | [admin/README.md](admin/README.md) | http://localhost:5174 | `admin/dist/` |
| 3D 가상 물류센터 (React) | [warehouse/README.md](warehouse/README.md) | http://localhost:5173 (쇼핑몰과 동시 실행 시 `--port` 지정) | `warehouse/dist/` |
| 3D 오프라인 매장 (Three.js) | [offline_store/README.md](offline_store/README.md) | http://localhost:5176 | `offline_store/dist/` |

각 디렉터리는 독립적인 package.json, lockfile, Vite 설정, 테스트, 자산을 가집니다. 필요한 앱 디렉터리에서 `npm ci`, `npm run dev`, `npm test`, `npm run build`를 실행합니다. 이 디렉터리에는 통합 앱이나 공통 npm 실행 설정이 없습니다.

- [화면·API 기준 명세](../README.md#2-6-화면-명세)
