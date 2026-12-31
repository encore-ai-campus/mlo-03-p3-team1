-- 쇼핑몰 이벤트 원본. 주문과 같은 트랜잭션에서 추가만 하고, Debezium이 읽어 event_shop_*로 발행한다.
-- 코드보다 먼저 적용한다. 이 테이블이 없으면 모든 주문이 실패한다.
-- 칼럼 이름은 Debezium Outbox 변환의 기본값이다. 이름·주소·연락처는 저장하지 않는다.
-- 외래 키를 두지 않는다. 회원 탈퇴로 주문이 지워져도 이벤트 원본을 유지한다.
CREATE TABLE IF NOT EXISTS shop_outbox (
    id CHAR(36) CHARACTER SET ascii PRIMARY KEY,   -- event_id
    aggregatetype VARCHAR(32) NOT NULL,            -- 'order' → event_shop_order
    aggregateid VARCHAR(32) NOT NULL,              -- order_id, 메시지 키
    type VARCHAR(32) NOT NULL,                     -- ORDER_PLACED
    payload JSON NOT NULL,
    created_at DATETIME(6) NOT NULL,               -- UTC
    UNIQUE KEY uq_shop_outbox_event (aggregatetype, aggregateid, type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
