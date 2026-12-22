-- 상품 ID당 Elasticsearch에 적재할 검색 문서 한 행을 저장한다.
-- 승인된 테스트 MariaDB에서 적용한 뒤 상품 한 건으로 먼저 검증한다.
CREATE TABLE product_search_documents (
    product_id BIGINT UNSIGNED NOT NULL,
    document JSON NOT NULL,
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (product_id),
    CONSTRAINT fk_product_search_documents_product
        FOREIGN KEY (product_id) REFERENCES products (product_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
