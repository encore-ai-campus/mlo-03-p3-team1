-- 제공고시 출처. 공유 DB에는 승인 후 한 번만 적용한다. (product_disclosures.sql로 새로 만든 DB에는 이미 포함)
-- 적용 시점에 있던 고시는 스크립트가 만든 값이지만, 팀 결정에 따라 관리자가 입력한 것(ADMIN)으로 둔다.
ALTER TABLE product_disclosures
    ADD COLUMN IF NOT EXISTS origin ENUM('GENERATED','ADMIN') NOT NULL DEFAULT 'ADMIN'
    AFTER customer_service_phone;

-- 이후 스크립트가 새로 만드는 고시는 예시(GENERATED)로 저장한다. 다시 실행해도 기존 값은 바뀌지 않는다.
ALTER TABLE product_disclosures ALTER COLUMN origin SET DEFAULT 'GENERATED';
