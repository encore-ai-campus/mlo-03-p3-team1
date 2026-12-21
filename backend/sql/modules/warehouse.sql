CREATE TABLE IF NOT EXISTS warehouse (
    warehouse_id VARCHAR(32) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    facility_type VARCHAR(32) NOT NULL,
    region_id TINYINT UNSIGNED NOT NULL CHECK (region_id BETWEEN 1 AND 6),
    address VARCHAR(255),
    longitude DECIMAL(10,7) NOT NULL CHECK (longitude BETWEEN 124 AND 132),
    latitude DECIMAL(10,7) NOT NULL CHECK (latitude BETWEEN 33 AND 39),
    source VARCHAR(32) NOT NULL,
    capacity INT UNSIGNED NOT NULL CHECK (capacity > 0),
    delayed_count INT UNSIGNED NOT NULL DEFAULT 0,
    INDEX ix_warehouse_region (region_id, facility_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS warehouse_stock (
    warehouse_id VARCHAR(32) NOT NULL,
    product_id BIGINT UNSIGNED NOT NULL,
    quantity INT UNSIGNED NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (warehouse_id, product_id),
    INDEX ix_ws_product (product_id, quantity),
    CONSTRAINT fk_ws_warehouse FOREIGN KEY (warehouse_id) REFERENCES warehouse(warehouse_id),
    CONSTRAINT fk_ws_product FOREIGN KEY (product_id) REFERENCES product_stock(product_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
