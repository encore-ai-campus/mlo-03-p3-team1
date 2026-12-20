-- 상품 카탈로그(카테고리·상품) 테이블 초안입니다.
-- 승인 전에는 DB에 적용하지 않습니다. (AGENTS.md: 사용자 승인 없이 DB 구조를 변경하지 않는다)
-- 대상 DB: umni (utf8mb4 / utf8mb4_general_ci)
--
-- 카테고리는 docs/product_category.txt의 11개 대분류와 하위 품목을 그대로 담습니다.
--   category_id = 대분류 순번 * 100 (예: 스킨케어 100, 마스크팩 200)
--   하위 품목   = 대분류 ID + 하위 순번 (예: 스킨케어 > 스킨/토너 101)
-- 상품 데이터는 scripts/extract_oliveyoung_har.py가 HAR에서 추출한 JSON을 적재합니다.

-- 카테고리: 대분류(depth 1)와 하위 품목(depth 2)
CREATE TABLE product_categories (
    category_id INT UNSIGNED NOT NULL PRIMARY KEY,
    parent_id INT UNSIGNED NULL,
    category_name VARCHAR(50) NOT NULL,
    depth TINYINT UNSIGNED NOT NULL,
    sort_order SMALLINT UNSIGNED NOT NULL,
    source_disp_cat_no VARCHAR(20) NULL,            -- 원본 사이트의 진열 카테고리 번호 (HAR에서 확인되면 채움)
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_product_categories_parent FOREIGN KEY (parent_id) REFERENCES product_categories (category_id),
    CONSTRAINT uq_product_categories_name UNIQUE (parent_id, category_name),
    CONSTRAINT ck_product_categories_depth CHECK (depth IN (1, 2))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- 상품: 원본 상품번호 기준으로 한 번만 저장하고, 다시 적재하면 가격·리뷰 등을 갱신한다.
CREATE TABLE products (
    product_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    category_id INT UNSIGNED NOT NULL,              -- 대표 하위 카테고리 (처음 수집된 카테고리)
    source VARCHAR(20) NOT NULL DEFAULT 'OLIVEYOUNG',
    source_goods_no VARCHAR(30) NOT NULL,
    brand_name VARCHAR(100) NOT NULL,
    product_name VARCHAR(300) NOT NULL,
    list_price INT UNSIGNED NOT NULL,               -- 정가 (할인이 없으면 판매가와 같음)
    sale_price INT UNSIGNED NOT NULL,               -- 수집 시점 판매가
    rating_pct DECIMAL(5, 2) NULL,                  -- 별점 막대 너비(%) = 평점/5 * 100
    review_count INT UNSIGNED NULL,
    review_count_capped BOOLEAN NOT NULL DEFAULT FALSE,  -- 화면에 999+처럼 상한만 보였는지
    flags VARCHAR(200) NULL,                        -- 혜택 표시 (쉼표 구분: 쿠폰,증정,오늘드림)
    image_url VARCHAR(500) NULL,                    -- 이미지 파일은 저장하지 않고 URL만 보관
    collected_at DATETIME NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_products_category FOREIGN KEY (category_id) REFERENCES product_categories (category_id),
    CONSTRAINT uq_products_source UNIQUE (source, source_goods_no),
    CONSTRAINT ck_products_price CHECK (sale_price <= list_price),
    INDEX ix_products_category (category_id),
    INDEX ix_products_brand (brand_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- 상품-카테고리 진열: 같은 상품이 여러 카테고리(예: 스킨케어 > 크림, 더모 코스메틱 > 스킨케어)에 진열될 수 있다.
CREATE TABLE product_category_links (
    product_id BIGINT UNSIGNED NOT NULL,
    category_id INT UNSIGNED NOT NULL,
    display_rank INT UNSIGNED NULL,                 -- 수집한 목록 페이지에서의 순위
    collected_at DATETIME NOT NULL,
    PRIMARY KEY (product_id, category_id),
    CONSTRAINT fk_product_category_links_product FOREIGN KEY (product_id) REFERENCES products (product_id) ON DELETE CASCADE,
    CONSTRAINT fk_product_category_links_category FOREIGN KEY (category_id) REFERENCES product_categories (category_id),
    INDEX ix_product_category_links_category (category_id, display_rank)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
