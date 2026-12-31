-- Apply before enabling the shipment LOT reservation flow.
CREATE TABLE IF NOT EXISTS shipment_lot_reservations (
    shipment_id BIGINT UNSIGNED NOT NULL PRIMARY KEY,
    state ENUM('RESERVED', 'FINALIZED', 'RELEASED', 'RESTORED') NOT NULL,
    changed_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    CONSTRAINT fk_shipment_lot_reservation_shipment
        FOREIGN KEY (shipment_id) REFERENCES shipments (shipment_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS shipment_lot_reserved_stock (
    warehouse_id VARCHAR(32) NOT NULL,
    product_id BIGINT UNSIGNED NOT NULL,
    lot_id BIGINT UNSIGNED NOT NULL,
    quantity INT UNSIGNED NOT NULL,
    PRIMARY KEY (warehouse_id, product_id, lot_id),
    CONSTRAINT fk_shipment_lot_reserved_stock_lot
        FOREIGN KEY (warehouse_id, product_id, lot_id)
        REFERENCES warehouse_lot_stock (warehouse_id, product_id, lot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Existing movement IDs stay in the lower range. Preserve the CDC primary key.
CREATE TABLE IF NOT EXISTS lot_movement_ids (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY
) ENGINE=InnoDB AUTO_INCREMENT=1099511627776;

ALTER TABLE warehouse_lot_stock
    DROP FOREIGN KEY fk_warehouse_lot_stock_warehouse_product,
    ADD CONSTRAINT fk_warehouse_lot_stock_warehouse
        FOREIGN KEY (warehouse_id) REFERENCES warehouse (warehouse_id);

ALTER TABLE stock_lot_movements
    DROP FOREIGN KEY fk_stock_lot_movements_movement,
    ADD COLUMN warehouse_id VARCHAR(32) NULL,
    ADD COLUMN order_id BIGINT UNSIGNED NULL,
    ADD COLUMN reason VARCHAR(32) NULL,
    ADD COLUMN occurred_at DATETIME(6) NULL,
    ADD COLUMN transfer_id VARCHAR(32) NULL,
    ADD KEY ix_lot_movement_warehouse_time (warehouse_id, occurred_at, movement_id),
    ADD KEY ix_lot_movement_order (order_id, movement_id);
