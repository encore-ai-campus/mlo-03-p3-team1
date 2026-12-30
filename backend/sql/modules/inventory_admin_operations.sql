-- Apply after inventory_lots.sql and before the inventory API release.
ALTER TABLE stock_movements
    ADD COLUMN IF NOT EXISTS transfer_id CHAR(32) NULL,
    ADD INDEX IF NOT EXISTS ix_sm_transfer (transfer_id);

-- Replace the existing column-level CHECK while preserving the reason values.
ALTER TABLE stock_movements MODIFY COLUMN reason VARCHAR(16) NOT NULL
    CHECK (reason IN ('입고', '주문 출고', '취소 복구', '반품 복구', '이동', '조정', '출고'));

CREATE TABLE IF NOT EXISTS inventory_admin_operations (
    request_id CHAR(32) PRIMARY KEY,
    request_json JSON NOT NULL,
    result_json JSON NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
