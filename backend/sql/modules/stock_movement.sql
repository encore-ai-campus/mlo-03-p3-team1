-- 재고 이동 이력. 재고를 바꾸는 코드는 common/stock/ledger.py의 change_stock만 쓰고,
-- 이 함수가 거점 재고(warehouse_stock), 상품 총재고(product_stock), 이력을 한 트랜잭션에서 함께 바꾼다.
-- quantity는 증감 수량(출고는 음수, 입고·복구는 양수)이고, order_id는 주문과 관련된 변경에만 채운다.
CREATE TABLE IF NOT EXISTS stock_movements (
    movement_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    warehouse_id VARCHAR(32) NOT NULL,
    product_id BIGINT UNSIGNED NOT NULL,
    quantity INT NOT NULL CHECK (quantity <> 0),
    reason VARCHAR(16) NOT NULL CHECK (reason IN ('입고', '주문 출고', '취소 복구', '반품 복구', '이동', '조정', '출고')),
    order_id BIGINT UNSIGNED NULL,
    transfer_id CHAR(32) NULL,
    INDEX ix_sm_transfer (transfer_id),
    INDEX ix_sm_product (product_id, created_at),
    INDEX ix_sm_warehouse (warehouse_id, created_at),
    INDEX ix_sm_order (order_id),
    CONSTRAINT fk_sm_warehouse FOREIGN KEY (warehouse_id) REFERENCES warehouse(warehouse_id),
    CONSTRAINT fk_sm_product FOREIGN KEY (product_id) REFERENCES product_stock(product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
