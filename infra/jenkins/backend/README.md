# 백엔드 Jenkins 자동 배포

GitHub PR이 `main`에 머지되면 Jenkins 작업 `mlo-01/backend`(`192.168.0.251:8080`)가
머지된 PR의 라벨을 확인하고 라벨에 맞는 FastAPI 서버로 배포합니다.
배포 후 HAProxy(`192.168.0.124`) 트래픽을 새로 배포한 서버로 전환합니다.

| PR 라벨 | 배포 대상 (Publish Over SSH 이름) |
| --- | --- |
| `⚙️ Backend` + `🔵 Blue` | `mlo-01-fastapi-blue` |
| `⚙️ Backend` + `🟢 Green` | `mlo-01-fastapi-green` |
| `⚙️ Backend` + `🔵 Blue` + `🟢 Green` | 대기 서버 배포 → 트래픽 전환 → 기존 활성 서버 배포 |
| 그 외 | 배포하지 않음 (빌드 설명에 `배포 대상 아님` 표시) |

| 배포 대상 | 순서와 HAProxy 트래픽 |
| --- | --- |
| blue 또는 green 한 대 | 배포 후 그 서버로 전환 (이미 활성이면 유지) |
| blue와 green 모두 | ① 대기 서버 배포 → ② 대기 서버로 전환 → ③ 기존 활성 서버 배포 |
| 배포 실패 | 그 뒤 단계는 진행하지 않음 |

blue와 green을 함께 배포할 때 예시 (현재 blue 활성):

1. green(128)에 배포하고 헬스 체크. 실패하면 green을 롤백하고 중단합니다. 트래픽은 계속 blue입니다.
2. 트래픽을 green으로 전환. 실패하면 HAProxy 설정을 복구하고 중단합니다. blue는 배포하지 않습니다.
3. 이제 대기 서버가 된 blue(127)에 배포. 실패하면 blue를 롤백하고 빌드를 실패 처리합니다.
   트래픽은 이미 새 버전인 green에 있으므로 서비스에는 영향이 없습니다.

라벨은 이모지를 빼고 영문 단어(`backend`, `blue`, `green`)로 판단합니다.
PR마다 따로 판단하므로, 다른 PR의 라벨이 섞여 배포 대상이 되지 않습니다.
(예: Frontend+Blue PR과 Backend+Green PR이 함께 들어오면 green에만 배포)

## 파일

| 파일 | 실행 위치 | 역할 |
| --- | --- | --- |
| `Jenkinsfile` | Jenkins | PR 라벨 조회, 배포 대상 판단, 소스 패키징, Publish Over SSH 전송 |
| `deploy_backend.sh` | FastAPI 서버 (`test`) | 릴리스 설치, 가상환경 준비, 재시작, 헬스 체크, 실패 시 롤백 |
| `setup_backend_server.sh` | FastAPI 서버 (`sudo`, 최초 1회) | 배포 디렉터리, `.env`, systemd 서비스, sudoers 설정 |
| `switch_backend_traffic.py` | HAProxy 서버 (`root`) | `fastapi-server` 활성 서버 전환, 전환 확인, 실패 시 설정 복구 |
| `tests/test_switch_backend_traffic.py` | Linux 아무 곳 | 전환 스크립트 테스트 (운영 설정 사용 안 함) |

## 배포 흐름

1. `main`에 새 커밋이 생기면 빌드가 시작됩니다.
   - GitHub 웹훅(`/github-webhook/`, push 이벤트)을 받거나, 2분마다 저장소를 확인(`pollSCM`)합니다.
2. 직전 성공 빌드 이후 `main`에 들어온 커밋(최대 20개)을 GitHub API
   `GET /repos/{저장소}/commits/{커밋}/pulls`로 조회해 머지된 PR과 라벨을 찾습니다.
   Credential `github-api-token`이 있으면 로그인한 요청으로 보냅니다. 없으면 인증 없이 호출하는데,
   같은 공인 IP를 쓰는 PC를 모두 합쳐 시간당 60회로 제한되어 `403 rate limit exceeded`로 실패할 수 있습니다.
3. 라벨로 배포 대상을 정하고, 대상이 있으면 `python3 -m compileall`로 `app`, `common`, `services`의 문법을 검사하고
   전환 스크립트 테스트(`tests/`)를 실행합니다. 테스트가 실패하면 배포하지 않습니다.
4. `backend/`를 테스트(모든 `tests` 폴더와 `conftest.py`), `.env` 를 제외하고 `backend_release.tar.gz`로 묶습니다.
5. 배포 전에 HAProxy stats(`http://192.168.0.124:9000/stats;csv`)에서 `fastapi-server`의 활성 서버(`MAINT`가 아닌 서버)를 확인해
   배포 순서를 정합니다. 활성 서버가 한 대가 아니면 배포하지 않고 실패합니다.
6. 배포 전에 대상 서버의 SSH 포트(22) 연결을 확인합니다. 실패하면 10초 간격으로 최대 6번 시도하고,
   끝내 연결되지 않으면 배포하지 않고 실패 처리합니다. 배포 자체는 재시도하지 않습니다.
   (확인 주소는 `Jenkinsfile`의 `SSH_HOSTS`, 횟수와 간격은 `SSH_CHECK_RETRIES`, `SSH_CHECK_DELAY`)
7. Publish Over SSH로 접속 계정 홈의 `omni_backend/incoming/<빌드번호-커밋>/`에 전송한 뒤 `deploy_backend.sh`를 실행합니다.
   - 현재 SSH 설정은 `root`로 접속합니다. 이때는 파일을 `/home/test/omni_backend/incoming/`으로 옮기고
     소유자를 `test`로 바꾼 뒤 `runuser -u test`로 실행합니다. `test`로 접속하면 그대로 실행합니다.
8. 서버에서 다음 순서로 처리합니다.
   - `releases/<릴리스>`에 압축 해제, `shared/.env` 연결
   - `requirements.txt`가 같으면 기존 가상환경 재사용, 다르면 새로 생성
   - `import app.main` 검사 실패 시 현재 서비스를 그대로 두고 종료
   - `current` 링크 전환 후 `systemctl restart omni_backend`
   - `GET /health` 응답과 8000번 포트를 연 프로세스가 서비스인지 확인 (최대 30초)
   - 실패하면 직전 릴리스로 되돌리고 Jenkins 빌드를 실패 처리
   - 성공하면 최근 릴리스 5개만 남기고 정리
9. 트래픽 전환 대상 서버 배포가 끝나면 Publish Over SSH `mlo-01-haproxy`(root)로 `switch_backend_traffic.py`를 실행합니다.
   스크립트 파일은 올리지 않고 `python3 - <대상 IP>` heredoc으로 넘깁니다. 자세한 동작은 아래 [HAProxy 트래픽 전환](#haproxy-트래픽-전환)을 참고하세요.

서버 디렉터리 구성은 다음과 같습니다.

```text
/home/test/omni_backend/
├── current -> releases/<릴리스>
├── releases/<빌드번호-커밋>/   # app/, common/, services/, requirements.txt, venv -> shared/venvs/<해시>, .env -> shared/.env
├── incoming/                  # Jenkins 전송 파일 (성공 시 삭제)
└── shared/
    ├── .env                   # DB 접속 정보 (권한 600, Git에 올리지 않음)
    └── venvs/<requirements 해시>/
```

## 최초 설정

### 1. FastAPI 서버 (127, 128 각각)

현재 수동으로 실행 중인 `uvicorn main:app`(root)을 종료하고 systemd 서비스로 바꿉니다.
한 서버씩 진행하고, 설정 직후 해당 서버 배포를 실행해야 다운타임이 짧습니다.

```sh
scp infra/jenkins/backend/setup_backend_server.sh test@192.168.0.127:/tmp/
ssh test@192.168.0.127
sudo bash /tmp/setup_backend_server.sh
vi /home/test/omni_backend/shared/.env   # DB 접속 정보 입력
```

수동 uvicorn을 유지하려면 `sudo STOP_LEGACY=0 bash /tmp/setup_backend_server.sh`로 실행합니다.
이 경우 8000번 포트가 겹쳐 배포가 실패하므로 첫 배포 전에 직접 종료해야 합니다.

### 2. Jenkins

작업 `mlo-01/backend`는 **Pipeline script from SCM**으로 저장소의 `Jenkinsfile`을 읽습니다 (2026-12-24 설정 확인).

| 항목 | 값 |
| --- | --- |
| Definition | Pipeline script from SCM |
| Script Path | `infra/jenkins/backend/Jenkinsfile` |

- `Jenkinsfile`을 바꾸려면 수정한 뒤 PR로 `main`에 머지합니다. Jenkins 화면에 따로 붙여 넣지 않습니다.
- 사용 플러그인: GitHub, Git, Publish Over SSH, Pipeline, Timestamper, Credentials Binding (모두 설치되어 있음)
- 사용 Credential: `github-api-token` (PR 라벨 조회용), `discord-webhook-url` (실패 알림용). 공개 저장소라 체크아웃에는 Credential을 쓰지 않습니다.
- `github-api-token` 등록: GitHub에서 fine-grained personal access token을 Repository access **Public repositories (read-only)**로 만들고 추가 권한은 주지 않습니다.
  Jenkins `mlo-01` 폴더의 Credentials에 종류 Secret text, ID `github-api-token`으로 저장합니다. frontend 작업도 같은 토큰을 씁니다.
  토큰이 만료되면 라벨 조회가 401로 실패하므로 새 토큰으로 바꾸거나, 급하면 Credential을 삭제하고 다시 빌드합니다.
- 빌드가 실패·불안정·중단(30분 타임아웃 포함)으로 끝나면 `post { unsuccessful }`에서 Discord로 알립니다.
  webhook URL은 `mlo-01` 폴더 Credential `discord-webhook-url`(Secret text)에서 읽고 저장소에는 두지 않습니다.
  Credential이 없거나 전송에 실패하면 콘솔에 `Discord 알림 전송 실패`만 남기고 빌드 결과는 바꾸지 않습니다.
- 트래픽 전환은 frontend 작업이 쓰는 Publish Over SSH 서버 `mlo-01-haproxy`(root)를 함께 사용합니다.
- Publish Over SSH 서버 `mlo-01-fastapi-blue`, `mlo-01-fastapi-green`은 `root`로 접속하고
  Remote Directory가 비어 있습니다(업로드 위치 `/root/omni_backend/incoming/`).
  Remote Directory를 지정하면 업로드 경로가 달라지므로 `REMOTE_DEPLOY_DIR`도 함께 수정해야 합니다.
- 배포 스크립트와 서비스는 `DEPLOY_USER`(`test`) 계정으로 실행하고 `DEPLOY_ROOT`(`/home/test/omni_backend`)를 사용합니다.
- Jenkins 에이전트에는 `python3`만 있고 `python3-venv`가 없어서, Jenkins에서는 가상환경 없이
  문법 검사만 합니다. 패키지 설치와 import 검사는 배포 서버에서 합니다.
- `deploy_backend.sh`는 체크아웃한 `main`에서 가져오므로, 이 폴더가 `main`에 머지되어야 배포됩니다.

### 3. GitHub 웹훅 (선택)

웹훅이 없어도 2분 간격 확인으로 동작합니다. 바로 배포하려면 저장소 Settings → Webhooks에서 추가합니다.

- Payload URL: `http://<GitHub에서 접근 가능한 Jenkins 주소>/github-webhook/`
- Content type: `application/json`
- Events: `Just the push event`

`192.168.0.251`은 사설 IP라 GitHub에서 직접 접근할 수 없습니다.
외부에서 접근할 수 있는 주소(포트포워딩, 리버스 프록시, 터널)가 있을 때만 설정합니다.

## HAProxy 트래픽 전환

`/etc/haproxy/haproxy.cfg`의 `backend fastapi-server`는 두 서버 중 한 대만 `disabled` 없이 둡니다.
전환은 `server` 줄 두 개의 `disabled` 표시만 서로 바꾸고 `systemctl reload haproxy`로 적용합니다.
(frontend 작업도 같은 방식으로 `nginx-server`를 전환하므로, Runtime API만으로 바꾸면 frontend 작업의 reload 때 되돌아갑니다)

```text
backend fastapi-server
    server Fastapi-01 192.168.0.127:8000 check            # 활성
    server Fastapi-02 192.168.0.128:8000 check disabled   # 대기
```

`switch_backend_traffic.py <대상 IP>`의 처리 순서입니다.

1. frontend 작업이 HAProxy 점검 후 전환 전 단계에 있으면 끝날 때까지 기다립니다 (최대 3분).
   - frontend 상태 파일(`/run/omni-frontend-*.json`)이 마지막 frontend 백업(`haproxy.cfg.omni-<ns>.bak`)보다 새로우면 진행 중으로 봅니다.
   - frontend 백업은 `cp -a`로 만들어 수정 시각이 원본과 같으므로, 생성 시각은 파일 이름의 ns 값으로 판단합니다.
2. 설정 파일에서 활성 서버를 확인하고, 대상이 이미 활성이면 `UP` 상태만 확인하고 끝냅니다.
3. Runtime API(`/run/haproxy/admin.sock`)에서 대기 서버가 `MAINT`인지, 대상 서버의 `GET /health`가 정상인지 확인합니다.
4. 바꾼 설정을 임시 파일로 만들어 `haproxy -c`로 검사합니다.
5. 설정이 그사이 바뀌지 않았는지 확인하고 `haproxy.cfg.omni-backend-<시각>.bak`로 백업한 뒤 설정을 바꿔 reload 합니다. (백업은 최근 10개 유지)
6. 30초 안에 대상 서버 `UP`, 이전 서버 `MAINT`가 되지 않으면 백업으로 되돌리고 빌드를 실패 처리합니다.

설정 형식이 예상과 다르면(서버 이름·주소 불일치, 두 대 모두 활성, `backup` 옵션 등) 아무것도 바꾸지 않고 실패합니다.
같은 서버의 다른 포트를 쓰는 백엔드(예: `search-server`의 8001)는 전환 대상이 아니므로 그대로 둡니다. 다른 백엔드에서 FastAPI 서버의 8000 포트를 쓰면 실패합니다.
같은 시각에 frontend 작업이 HAProxy를 점검하고 있었다면 frontend 작업이 `Stale plan`으로 실패할 수 있으니 그때는 frontend 작업을 다시 실행합니다.

HAProxy 서버에서 직접 실행하거나 바뀔 내용만 확인할 수 있습니다.

```sh
sudo python3 switch_backend_traffic.py 192.168.0.128 --dry-run   # 검사만, 설정 변경 없음
sudo python3 switch_backend_traffic.py 192.168.0.128             # 전환
echo "show stat" | sudo nc -U /run/haproxy/admin.sock | grep fastapi-server | cut -d, -f1,2,18
```

### 전환 스크립트 테스트

표준 라이브러리 `unittest`만 사용하며, `fcntl`이 필요해 Linux에서 실행합니다. (Windows에서는 모두 건너뜀)
설정 파일과 frontend 상태·백업 파일은 임시 디렉터리를 쓰고, `haproxy -c`·reload, Runtime API, 헬스 체크는 가짜 함수로 대신합니다.

```sh
python3 -m unittest discover -s infra/jenkins/backend/tests -v
```

Jenkins 빌드에서도 배포 대상이 있을 때 `전환 스크립트 테스트` 단계로 자동 실행합니다 (약 10초).

- 설정 파싱과 전환 설정 생성: 두 `server` 줄만 바뀌는지, 왕복 전환 시 원본과 같은지, 잘못된 설정 거부
- frontend 작업과 겹칠 때: frontend 점검 중이면 기다린 뒤 최신 설정 위에서 전환, 이미 끝났거나(`cp -a` 백업) 오래된 상태 파일이면 대기 없음, 최대 대기 후 진행
- 그 외: `--dry-run`, 이미 활성인 서버 지정, 전환 확인 실패 시 설정 복구

## 배포 후 점검

배포한 서버, 이전 활성 서버, 운영 주소(`https://www.omni.o-r.kr`)에 같은 읽기 요청을 보내 상태 코드와 응답이 같은지 비교합니다.
두 서버의 코드가 의도적으로 다르게 응답하는 배포라면 바뀐 API만 따로 확인합니다.

| 확인 | 요청 | 정상 |
| --- | --- | --- |
| 앱 구동 | `GET /health` (서버에 직접) | 200 |
| Elasticsearch | `GET /api/v1/user/search/storefront/products?q=크림` | 200 |
| MariaDB | `GET /api/v1/user/search/products?q=크림`, `GET /api/v1/user/products/stock?ids=2` | 200 |
| MongoDB | `GET /api/v1/user/products/2/stats` | 200, `data.review_board` 있음 |
| 인증 | `GET /api/v1/user/auth/orders/search`, `GET /api/v1/admin/orders` (로그인·토큰 없이) | 401 |

메인 검색은 Elasticsearch가 아니라 MariaDB로 처리해도 200을 반환하므로 상태 코드만으로는 구분할 수 없습니다.

- MariaDB에는 있고 색인에는 없는 상품 이름으로 두 검색 API를 함께 호출합니다. 메인 검색에만 결과가 없으면 Elasticsearch가 처리한 것입니다. (2026-12-24 기준 `온빛담`: 메인 0건, MariaDB 4건)
- 운영 주소의 검색 API(`/api/v1/user/search/` 전체)는 HAProxy가 `search-server`(8001)로 보냅니다. 이 작업으로 배포한 앱의 검색은 서버의 8000 포트에 직접 요청해 확인합니다.
- 배포 전에 검색어와 정렬을 바꿔 가며 상품 ID, 순서, 총건수, 재고를 저장해 두고 배포 후 같은지 비교합니다.

로그인이 필요한 기능을 바꾼 배포는 승인된 테스트 계정으로 확인합니다. 바꾼 데이터는 원래대로 되돌립니다.

- 주문 단계: 단계가 바뀔 만큼 시간이 지난 주문이 있는 계정으로, 세션을 먼저 조회하지 않고 로그인합니다. 로그인 응답, 직후 세션 조회, 상태별 주문 검색의 단계가 모두 같아야 합니다.
- 기본 매장: 기본 매장을 뺀 관심 매장 목록을 저장하고 세션을 다시 조회합니다. 기본 매장이 그대로이고 관심 매장 목록에도 있어야 합니다.

이상이 있으면 이전 서버에 직전 버전이 남아 있으므로, 먼저 [HAProxy 트래픽 전환](#haproxy-트래픽-전환)으로 트래픽을 되돌린 다음 원인을 확인합니다.
두 서버에 이미 같은 버전을 배포했다면 트래픽을 되돌려도 버전이 바뀌지 않으므로, 아래 수동 롤백으로 직전 릴리스를 실행합니다.

## 확인 및 수동 롤백

```sh
systemctl status omni_backend
journalctl -u omni_backend -n 50
readlink /home/test/omni_backend/current
cat /home/test/omni_backend/current/REVISION
```

직전 릴리스로 직접 되돌릴 때는 다음과 같이 실행합니다.

```sh
ln -sfn /home/test/omni_backend/releases/<이전 릴리스> /home/test/omni_backend/current
sudo systemctl restart omni_backend
curl -i http://127.0.0.1:8000/health
```
