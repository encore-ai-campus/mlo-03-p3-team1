-- 리뷰 공개용 고유 번호. 공유 DB에는 승인 후 한 번만 적용한다.
-- 상품 상세 리뷰 목록이 회원 ID·주문번호를 노출하지 않고 리뷰를 구분하는 데 쓴다. 기존 리뷰에는 자동으로 번호가 붙는다.
ALTER TABLE reviews ADD COLUMN IF NOT EXISTS review_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT UNIQUE;
