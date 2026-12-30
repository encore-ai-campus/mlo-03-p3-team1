-- 온라인 주문의 출고 작업. 상태 변경은 common/shipment/workflow.py만 한다.
-- 코드보다 먼저 적용한다. 스위치가 꺼져 있어도 회원·주문 요청이 shipments를 조회한다.
-- 시각은 모두 UTC다. 이름·주소·연락처는 저장하지 않는다.

-- 주문 하나의 출고 작업과 현재 상태.
-- order_id에는 외래 키를 두지 않는다. 회원 탈퇴로 주문이 지워져도 작업과 집계를 유지한다.
CREATE TABLE IF NOT EXISTS shipments (
    shipment_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT UNSIGNED NOT NULL,
    warehouse_id VARCHAR(32) NOT NULL,
    status ENUM('REQUESTED', 'PICKING', 'PICKED', 'PACKING', 'PACKED', 'SHIPPED', 'DELIVERED', 'CANCELED') NOT NULL,
    status_changed_at DATETIME(6) NOT NULL,
    item_count SMALLINT UNSIGNED NOT NULL,
    total_quantity INT UNSIGNED NOT NULL,
    promised_ship_at DATETIME(6) NOT NULL,
    claimed_by BIGINT UNSIGNED NULL,          -- 3D 창고에서 맡은 관리자
    claimed_until DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_shipments_order (order_id),
    KEY ix_shipments_work (status, warehouse_id, status_changed_at),
    CONSTRAINT fk_shipments_warehouse FOREIGN KEY (warehouse_id) REFERENCES warehouse (warehouse_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 피킹 지시. 한 상품이 두 LOT로 나뉘면 두 줄이다. LOT 이력이 없는 주문은 lot_id가 비어 있다.
CREATE TABLE IF NOT EXISTS shipment_items (
    shipment_id BIGINT UNSIGNED NOT NULL,
    line_no SMALLINT UNSIGNED NOT NULL,
    product_id BIGINT UNSIGNED NOT NULL,
    lot_id BIGINT UNSIGNED NULL,
    quantity INT UNSIGNED NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (shipment_id, line_no),
    KEY ix_shipment_items_lot (lot_id),
    CONSTRAINT fk_shipment_items_shipment FOREIGN KEY (shipment_id) REFERENCES shipments (shipment_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 작업 이벤트 원본. 추가만 한다. 칼럼 이름은 Debezium Outbox 변환의 기본값이다.
CREATE TABLE IF NOT EXISTS logistics_outbox (
    id CHAR(36) CHARACTER SET ascii PRIMARY KEY,
    aggregatetype VARCHAR(32) NOT NULL,
    aggregateid VARCHAR(32) NOT NULL,
    type VARCHAR(32) NOT NULL,
    payload JSON NOT NULL,
    created_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_logistics_outbox_event (aggregateid, type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 센터별 작업 인원. 자동 작업자(2단계)가 동시에 처리할 양을 정할 때 쓴다.
CREATE TABLE IF NOT EXISTS warehouse_workforce (
    warehouse_id VARCHAR(32) NOT NULL,
    task ENUM('PICKING', 'PACKING', 'SHIPPING') NOT NULL,
    worker_count SMALLINT UNSIGNED NOT NULL,
    PRIMARY KEY (warehouse_id, task),
    CONSTRAINT fk_warehouse_workforce_warehouse FOREIGN KEY (warehouse_id) REFERENCES warehouse (warehouse_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 스위치와 운영 설정. 행이 없으면 출고 작업은 꺼져 있다.
CREATE TABLE IF NOT EXISTS logistics_settings (
    setting_key VARCHAR(64) CHARACTER SET ascii PRIMARY KEY,
    setting_value VARCHAR(255) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    updated_by BIGINT UNSIGNED NULL           -- 바꾼 관리자
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
