-- 상품 Q&A 공개 여부. 공유 DB에는 승인 후 한 번만 적용한다.
-- 회원이 작성할 때 공개를 선택한 상품 Q&A만 상품 상세에 표시한다. 기존 문의와 1:1 문의는 비공개(0)로 둔다.
ALTER TABLE inquiries ADD COLUMN IF NOT EXISTS is_public BOOLEAN NOT NULL DEFAULT FALSE;
