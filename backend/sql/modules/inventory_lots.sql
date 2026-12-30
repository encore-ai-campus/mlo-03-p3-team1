-- LOT inventory schema proposal. Apply only after the DB change is approved.
-- No existing table is altered. Creating these tables does not enable LOT accounting.
-- A controlled backfill and application cutover are required before they become authoritative.

CREATE TABLE IF NOT EXISTS inventory_lots (
    lot_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    product_id BIGINT UNSIGNED NOT NULL,
    lot_code VARCHAR(64) NOT NULL,
    supplier_lot_code VARCHAR(64) NULL,
    source_receipt_id VARCHAR(128) NULL,
    received_on DATE NULL,
    manufactured_on DATE NULL,
    expires_on DATE NULL,
    date_status ENUM('UNKNOWN', 'GENERATED', 'VERIFIED') NOT NULL,
    receipt_unit_cost DECIMAL(13,2) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (lot_id),
    UNIQUE KEY uq_inventory_lots_product_code (product_id, lot_code),
    UNIQUE KEY uq_inventory_lots_source_receipt (source_receipt_id),
    UNIQUE KEY uq_inventory_lots_product_id (product_id, lot_id),
    KEY ix_inventory_lots_expiry (expires_on, product_id),
    CONSTRAINT fk_inventory_lots_product FOREIGN KEY (product_id)
        REFERENCES products (product_id),
    CONSTRAINT ck_inventory_lots_dates CHECK (
        manufactured_on IS NULL OR expires_on IS NULL OR manufactured_on <= expires_on
    ),
    CONSTRAINT ck_inventory_lots_verified CHECK (
        date_status = 'UNKNOWN' OR
        (date_status = 'GENERATED' AND received_on IS NOT NULL) OR
        (date_status = 'VERIFIED' AND supplier_lot_code IS NOT NULL
         AND received_on IS NOT NULL AND expires_on IS NOT NULL)
    ),
    CONSTRAINT ck_inventory_lots_unit_cost CHECK (
        receipt_unit_cost IS NULL OR receipt_unit_cost >= 0
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- The sum of this table by (warehouse_id, product_id) must equal warehouse_stock.
CREATE TABLE IF NOT EXISTS warehouse_lot_stock (
    warehouse_id VARCHAR(32) NOT NULL,
    product_id BIGINT UNSIGNED NOT NULL,
    lot_id BIGINT UNSIGNED NOT NULL,
    quantity INT UNSIGNED NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (warehouse_id, product_id, lot_id),
    KEY ix_warehouse_lot_stock_lot (lot_id, warehouse_id),
    CONSTRAINT fk_warehouse_lot_stock_warehouse_product
        FOREIGN KEY (warehouse_id, product_id)
        REFERENCES warehouse_stock (warehouse_id, product_id),
    CONSTRAINT fk_warehouse_lot_stock_product_lot
        FOREIGN KEY (product_id, lot_id)
        REFERENCES inventory_lots (product_id, lot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- One existing stock movement can be split across multiple LOTs.
-- The signed sum by movement_id must equal stock_movements.quantity.
CREATE TABLE IF NOT EXISTS stock_lot_movements (
    movement_id BIGINT UNSIGNED NOT NULL,
    product_id BIGINT UNSIGNED NOT NULL,
    lot_id BIGINT UNSIGNED NOT NULL,
    quantity INT NOT NULL,
    PRIMARY KEY (movement_id, lot_id),
    KEY ix_stock_lot_movements_lot (lot_id, movement_id),
    CONSTRAINT fk_stock_lot_movements_movement FOREIGN KEY (movement_id)
        REFERENCES stock_movements (movement_id),
    CONSTRAINT fk_stock_lot_movements_product_lot FOREIGN KEY (product_id, lot_id)
        REFERENCES inventory_lots (product_id, lot_id),
    CONSTRAINT ck_stock_lot_movements_nonzero CHECK (quantity <> 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
