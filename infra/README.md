서비스 실행과 배포에 필요한 인프라 설정을 관리합니다.

| 경로 | 내용 |
| --- | --- |
| [`nginx/`](nginx/README.md) | www·admin 가상 호스트, 분리 빌드와 배포, DNS·인증서 전환 및 복구 |
| [`consumer/`](consumer/README.md) | Kafka 상품 메시지를 MongoDB에 저장하는 상시 실행 서비스 |
| [`kafka_connect/`](kafka_connect/README.md) | MariaDB 상품 CDC를 별도 MongoDB 컬렉션에 적재하는 Kafka Connect Sink |
| [`jenkins/backend/`](jenkins/backend/README.md) | PR 머지 시 FastAPI Blue/Green 서버 자동 배포, 서비스별 배포 대상과 트래픽 전환 (Jenkins) |
| [`jenkins/frontend/`](jenkins/frontend/README.md) | PR 머지 시 Vue 빌드를 Nginx Blue/Green 서버에 자동 배포 (Jenkins) |
