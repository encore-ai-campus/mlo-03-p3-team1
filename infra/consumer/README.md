# Kafka → MongoDB 컨슈머

> **2026-12-31부터 운영하지 않습니다.** Kafka에 `add_product` 토픽이 없어 재시작만 반복했고, 이 토픽은 폐기하기로 했습니다. 두 서버에서 `systemctl disable --now omni_mongo_consumer`로 멈추고 자동 실행을 껐습니다. 파일과 설정은 그대로 있습니다.

`add_product` 메시지를 읽어 MongoDB에 저장하는 상시 실행 서비스입니다. 코드는 [`backend/services/product/consumers/kafka_to_mongo.py`](../../backend/services/product/consumers/kafka_to_mongo.py)에 있고, FastAPI 서버에서 API와 별도의 systemd 서비스 `omni_mongo_consumer`가 연결 파일(`python -m app.consumers.kafka_to_mongo`)로 실행합니다.

## 저장 방식

- 메시지 하나를 문서 하나로 저장합니다. `_id`는 `토픽:파티션:오프셋`이고, 상품 정보와 제공고시는 `value`에 들어갑니다.
- 모든 메시지를 저장하거나 실패 컬렉션에 보관한 뒤에만 Kafka 오프셋을 커밋합니다. 중간에 멈춰도 다시 시작하면 이어서 읽습니다.
- `_id`, 키, 헤더, 내용, 발행 시각이 모두 같은 문서가 이미 있을 때만 중복으로 건너뜁니다.
- 관리자 화면에서 메시지를 재발행하면 오프셋이 다른 새 메시지이므로 같은 상품의 문서가 하나 더 생깁니다. 상품별 최신 문서는 `value.product_id`로 찾아 `offset`이 가장 큰 것을 사용합니다(현재 파티션 1개 기준).

## 저장할 수 없는 메시지

문서 검증 규칙 위반, 다른 고유 인덱스와의 충돌처럼 다시 시도해도 실패하는 메시지는 같은 DB의 `<MONGO_COLLECTION>_failed` 컬렉션에 보관하고 다음 메시지를 처리합니다. 실패가 없으면 이 컬렉션은 만들어지지 않습니다. 연결 장애, 권한 오류, 알 수 없는 오류는 보관하지 않고 재시작해 다시 시도합니다.

보관할 때마다 서비스 로그에 `저장할 수 없는 메시지를 ...에 보관` 오류가 남습니다. 문서에는 토픽·파티션·오프셋, 변환하지 않은 `key`·`headers`·`value`(바이너리), 실패 사유 `reason`이 들어 있습니다.

```js
// mongosh에서 최근 실패 확인
db.getCollection("<MONGO_COLLECTION>_failed").find().sort({ failed_at: -1 }).limit(10)
  .forEach(d => print(d._id, d.reason, d.value ? d.value.toString("utf8") : null))
```

재처리할 때는 `reason`의 원인(검증 규칙, 인덱스 등)을 먼저 해결합니다. 그다음 관리자 API `POST /api/v1/admin/products/{product_id}/publish`로 메시지를 다시 발행하고, 정상 저장을 확인한 뒤 실패 문서를 삭제합니다. 이 API는 관리자 화면에서 등록한 `OMNI` 상품만 재발행합니다.

토픽을 지웠다가 다시 만들면 오프셋이 0부터 시작해 기존 `_id`와 겹칩니다. 이때 새 메시지는 누락되지 않고 실패 컬렉션에 보관되므로, 토픽을 다시 만들 때는 `MONGO_COLLECTION`도 새 이름으로 바꿉니다.

## 설치

이 코드가 포함된 백엔드를 배포한 뒤, FastAPI 서버 **한 대**에서 진행합니다.

1. `/home/test/omni_backend/shared/.env`에 아래 값을 추가합니다. `KAFKA_BOOTSTRAP_SERVERS`는 이미 있으면 그대로 둡니다. 실제 계정과 비밀번호는 Git에 올리지 않습니다.

   ```text
   KAFKA_BOOTSTRAP_SERVERS=192.168.0.131:9092
   KAFKA_TOPICS=add_product
   KAFKA_GROUP_ID=product-mongo-writer
   MONGO_HOST=192.168.0.132
   MONGO_PORT=27017
   MONGO_USER=
   MONGO_PASSWORD=
   MONGO_AUTH_SOURCE=admin
   MONGO_DB=
   MONGO_COLLECTION=
   ```

   - MongoDB 계정은 `root` 대신 대상 DB에만 `readWrite` 권한이 있는 계정을 사용합니다.
   - `KAFKA_GROUP_ID`는 검색용 Logstash 등 다른 컨슈머와 겹치지 않아야 합니다. 겹치면 메시지를 나눠 가져가 서로 누락됩니다.

2. 저장소의 스크립트를 서버에 올려 실행합니다.

   ```sh
   scp infra/consumer/setup_consumer_server.sh test@<서버 주소>:/tmp/
   ssh test@<서버 주소>
   sudo bash /tmp/setup_consumer_server.sh
   ```

두 서버에 모두 설치해도 같은 그룹이라 파티션 1개를 한 대만 읽고, 그 서버가 멈추면 다른 서버가 이어받습니다.

## 운영

```sh
systemctl status omni_mongo_consumer
journalctl -u omni_mongo_consumer -f          # "저장 N건, 중복 건너뜀 N건, 실패 보관 N건"
sudo systemctl restart omni_mongo_consumer    # .env나 컨슈머 코드를 바꾼 뒤
sudo systemctl disable --now omni_mongo_consumer   # 중지
```

- Jenkins 백엔드 배포는 이 서비스를 재시작하지 않습니다. 컨슈머 코드가 바뀌면 배포 후 직접 재시작합니다.
- `requirements-consumer.txt`가 바뀌면 설치 스크립트를 다시 실행합니다.
- `실패 보관` 로그가 있으면 위의 재처리 방법을 따릅니다.
- Kafka나 MongoDB에 연결하지 못하면 종료하고 10초 뒤 다시 시작합니다.
