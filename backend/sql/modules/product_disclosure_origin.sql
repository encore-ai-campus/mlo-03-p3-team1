-- 제공고시 출처. 공유 DB에는 승인 후 한 번만 적용한다. (product_disclosures.sql로 새로 만든 DB에는 이미 포함)
-- 기존 고시는 모두 스크립트가 만든 예시라 기본값 GENERATED가 된다. 관리자가 입력한 고시만 ADMIN으로 저장한다.
ALTER TABLE product_disclosures
    ADD COLUMN IF NOT EXISTS origin ENUM('GENERATED','ADMIN') NOT NULL DEFAULT 'GENERATED'
    AFTER customer_service_phone;
