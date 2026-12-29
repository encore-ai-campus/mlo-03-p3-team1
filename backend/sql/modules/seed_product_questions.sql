-- Run once after the Source and Sink are ready. A retry preserves existing examples.
USE umni;
SET NAMES utf8mb4;

INSERT INTO product_questions
    (is_example, question_id, product_id, created_at, category, title, body, answer, answered_at)
SELECT 1, p.product_id, p.product_id, CURRENT_TIMESTAMP, '상품',
       CASE MOD(p.product_id, 3)
           WHEN 0 THEN '상품 용량은 어디에서 확인할 수 있나요?'
           WHEN 1 THEN '성분과 사용 시 주의사항은 어디에서 확인하나요?'
           ELSE '권장 사용 방법은 어디에서 확인하나요?'
       END,
       CONCAT(LEFT(p.product_name, 200), ' 구매 전에 상세 정보를 확인하고 싶어요.'),
       '상품 상세의 상품정보 제공고시와 실제 상품 포장 안내를 확인해 주세요.',
       CURRENT_TIMESTAMP
FROM products p
WHERE (SELECT COUNT(*) FROM products) = 11332
ON DUPLICATE KEY UPDATE question_id = product_questions.question_id;
