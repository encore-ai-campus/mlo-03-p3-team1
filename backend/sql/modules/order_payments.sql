-- 모의 결제 기록. 실제 결제대행(PG) 연동 전까지 주문마다 결제수단과 모의 승인번호를 남긴다.
-- 공유 DB에는 승인 후 한 번만 적용한다. orders(users.sql)가 먼저 있어야 한다.
-- 주문 취소 시 refunded_at에 환불 시각을 기록한다. 카드번호 등 결제 정보는 저장하지 않는다.
CREATE TABLE IF NOT EXISTS order_payments (
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,   -- 모의 결제 승인 시각
    user_id BIGINT UNSIGNED NOT NULL,
    order_id BIGINT UNSIGNED NOT NULL,
    method ENUM('카드','계좌이체','간편결제') NOT NULL,
    approval_no CHAR(12) NOT NULL,                            -- 모의 승인번호 (무작위 16진수 12자리)
    amount BIGINT UNSIGNED NOT NULL,
    refunded_at TIMESTAMP NULL DEFAULT NULL,
    PRIMARY KEY(user_id,order_id),
    FOREIGN KEY(user_id,order_id) REFERENCES orders(user_id,order_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
