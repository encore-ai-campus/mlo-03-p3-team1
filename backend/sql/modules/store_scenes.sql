-- Apply after warehouse.sql.
CREATE TABLE IF NOT EXISTS store_scenes (
    warehouse_id VARCHAR(32) PRIMARY KEY,
    size VARCHAR(8) NOT NULL CHECK (size IN ('small', 'medium', 'large')),
    visitor_count TINYINT UNSIGNED NOT NULL CHECK (visitor_count <= 20),
    CONSTRAINT fk_store_scene_warehouse FOREIGN KEY (warehouse_id)
        REFERENCES warehouse(warehouse_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
