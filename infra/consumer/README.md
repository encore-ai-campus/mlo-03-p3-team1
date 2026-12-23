# Kafka → MongoDB 컨슈머

`add_product` 메시지를 읽어 MongoDB에 저장하는 상시 실행 서비스입니다. 코드는 [`backend/app/consumers/kafka_to_mongo.py`](../../backend/app/consumers/kafka_to_mongo.py)이고, FastAPI 서버에서 API와 별도의 systemd 서비스 `omni_mongo_consumer`로 실행합니다.

## 저장 방식

- 메시지 하나를 문서 하나로 저장합니다. `_id`는 `토픽:파티션:오프셋`이고, 상품 정보와 제공고시는 `value`에 들어갑니다.
- MongoDB 저장이 끝난 뒤에만 Kafka 오프셋을 커밋합니다. 중간에 멈춰도 다시 시작하면 이어서 읽고, 같은 메시지를 다시 읽어도 중복 저장하지 않습니다.
- 관리자 화면에서 메시지를 재발행하면 오프셋이 다른 새 메시지이므로 같은 상품의 문서가 하나 더 생깁니다. 상품별 최신 문서는 `value.product_id`로 찾아 `offset`이 가장 큰 것을 사용합니다(현재 파티션 1개 기준).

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
journalctl -u omni_mongo_consumer -f          # "저장 N건, 중복 건너뜀 N건"
sudo systemctl restart omni_mongo_consumer    # .env나 컨슈머 코드를 바꾼 뒤
sudo systemctl disable --now omni_mongo_consumer   # 중지
```

- Jenkins 백엔드 배포는 이 서비스를 재시작하지 않습니다. 컨슈머 코드가 바뀌면 배포 후 직접 재시작합니다.
- `requirements-consumer.txt`가 바뀌면 설치 스크립트를 다시 실행합니다.
- Kafka나 MongoDB에 연결하지 못하면 종료하고 10초 뒤 다시 시작합니다.
