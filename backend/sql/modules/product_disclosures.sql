-- 상품별 상품정보 제공고시. 기존 products 행과 1:1로 연결한다.
CREATE TABLE IF NOT EXISTS product_disclosures (
    product_id BIGINT UNSIGNED NOT NULL PRIMARY KEY,
    volume_or_weight VARCHAR(300) NOT NULL,
    product_specification VARCHAR(200) NOT NULL,
    shelf_life VARCHAR(200) NOT NULL,
    directions TEXT NOT NULL,
    manufacturer VARCHAR(200) NOT NULL,
    responsible_seller VARCHAR(200) NOT NULL,
    customized_seller VARCHAR(200) NOT NULL,
    country_of_origin VARCHAR(100) NOT NULL,
    ingredients TEXT NOT NULL,
    functional_cosmetic_status VARCHAR(200) NOT NULL,
    precautions TEXT NOT NULL,
    quality_guarantee TEXT NOT NULL,
    customer_service_phone VARCHAR(30) NOT NULL,
    -- GENERATED: 스크립트가 만든 화면용 예시, ADMIN: 관리자가 등록 화면에서 입력
    origin ENUM('GENERATED','ADMIN') NOT NULL DEFAULT 'GENERATED',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_product_disclosures_product
        FOREIGN KEY (product_id) REFERENCES products (product_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
