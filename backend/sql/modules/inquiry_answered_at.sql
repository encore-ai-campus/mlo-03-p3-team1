-- 문의 답변 시각. 공유 DB에는 승인 후 한 번만 적용한다. (inquiries.category와 같이 기존 테이블에 칼럼을 더한다)
-- 답변을 등록·수정할 때마다 마지막 답변 시각을 기록한다. 이 칼럼 이전에 저장된 답변은 NULL로 둔다.
ALTER TABLE inquiries ADD COLUMN IF NOT EXISTS answered_at TIMESTAMP NULL DEFAULT NULL;
