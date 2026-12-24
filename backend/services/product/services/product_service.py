import json
import logging
from functools import lru_cache

from kafka import KafkaProducer
from kafka.errors import KafkaError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from common.core.config import get_settings
from common.core.exceptions import ConflictException, InvalidRequestException, NotFoundException

from ..repositories import product_repository as products

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def producer():
    brokers = get_settings().kafka_bootstrap_servers
    if not brokers:
        raise RuntimeError("KAFKA_BOOTSTRAP_SERVERS 미설정")
    return KafkaProducer(bootstrap_servers=brokers.split(","), acks="all",
                         api_version_auto_timeout_ms=2500, max_block_ms=3000,
                         request_timeout_ms=3000, retries=1)


def publish(event):
    payload = json.dumps(event, ensure_ascii=False).encode()
    producer().send("add_product", key=str(event["product_id"]).encode(), value=payload).get(timeout=6)


def options(engine):
    with engine.connect() as conn:
        return products.options(conn)


def register(engine, data):
    try:
        with engine.begin() as conn:
            choices = products.options(conn)
            if not any(c.category_id == data.category_id for c in choices["categories"]):
                raise InvalidRequestException("하위 카테고리를 선택해 주세요.")
            if not any(w.warehouse_id == data.warehouse_id for w in choices["centers"]):
                raise InvalidRequestException("입고 가능한 물류센터를 선택해 주세요.")
            pid = products.insert_product(conn, data)
            if not products.verified_product(conn, pid):
                raise ConflictException("재고 검증에 실패해 등록을 취소했습니다.")
    except IntegrityError as exc:
        if exc.orig.args[0] == 1062 or "UNIQUE constraint failed" in str(exc.orig):
            raise ConflictException("이미 등록된 상품 코드입니다.") from exc
        raise
    return notify(engine, pid, created=True)


def notify(engine, pid, *, created=False):
    # 커밋 이후 새 트랜잭션에서 확인한다. 발행 실패로 상품을 다시 생성하지 않는다.
    try:
        with engine.connect() as conn:
            event = products.verified_product(conn, pid)
    except SQLAlchemyError:
        logger.exception("상품 저장 확인 실패 product_id=%s", pid)
        return {"product_id": pid, "published": False}
    if not event:
        if created:
            logger.error("커밋 후 상품과 재고 불일치 product_id=%s", pid)
            return {"product_id": pid, "published": False}
        raise NotFoundException("상품과 재고를 확인할 수 없습니다.")
    try:
        publish(event)
    except (KafkaError, RuntimeError, OSError, ValueError):
        logger.exception("add_product 발행 미확인 product_id=%s", pid)
        return {"product_id": pid, "published": False}
    return {"product_id": pid, "published": True}
