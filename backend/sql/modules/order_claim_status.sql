-- 취소·반품·교환 처리 상태. 공유 DB에는 승인 후 한 번만 적용한다. (users.sql로 새로 만든 DB에는 이미 포함)
-- 취소는 신청 즉시 완료되고, 반품·교환은 관리자가 완료 또는 거절로 처리한다.
ALTER TABLE order_claims
    ADD COLUMN IF NOT EXISTS status ENUM('신청','완료','거절') NOT NULL DEFAULT '신청',
    ADD COLUMN IF NOT EXISTS processed_at TIMESTAMP NULL DEFAULT NULL;

-- 기존 취소 건은 신청 시점에 이미 재고 복원·환불까지 끝났으므로 완료로 맞춘다.
UPDATE order_claims SET status='완료', processed_at=created_at
WHERE claim_type='취소' AND status='신청';
