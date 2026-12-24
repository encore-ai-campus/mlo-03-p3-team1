# 운영 서비스가 python -m app.consumers.kafka_to_mongo 로 실행하는 연결 파일입니다. 코드는 services/product/consumers에 있습니다.
from services.product.consumers.kafka_to_mongo import main

if __name__ == "__main__":
    raise SystemExit(main())
