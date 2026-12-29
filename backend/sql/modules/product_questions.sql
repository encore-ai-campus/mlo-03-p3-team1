-- Apply after inquiry_public.sql and inquiry_answered_at.sql.
USE umni;

CREATE TABLE IF NOT EXISTS product_questions (
    is_example BOOLEAN NOT NULL,
    question_id BIGINT UNSIGNED NOT NULL,
    product_id BIGINT UNSIGNED NOT NULL,
    created_at TIMESTAMP NOT NULL,
    category VARCHAR(40),
    title VARCHAR(80) NOT NULL,
    body VARCHAR(1000) NOT NULL,
    answer TEXT,
    answered_at TIMESTAMP NULL,
    PRIMARY KEY (is_example, question_id),
    KEY ix_product_questions_product (product_id, is_example, question_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

DELIMITER //
CREATE OR REPLACE TRIGGER product_questions_after_insert AFTER INSERT ON inquiries
FOR EACH ROW
BEGIN
    IF NEW.is_public AND NEW.product_id IS NOT NULL THEN
        INSERT INTO product_questions
        VALUES (0, NEW.inquiry_id, NEW.product_id, NEW.created_at, NEW.category,
                NEW.title, NEW.body, NEW.answer, NEW.answered_at);
    END IF;
END//

CREATE OR REPLACE TRIGGER product_questions_after_update AFTER UPDATE ON inquiries
FOR EACH ROW
BEGIN
    IF NEW.is_public AND NEW.product_id IS NOT NULL THEN
        INSERT INTO product_questions
        VALUES (0, NEW.inquiry_id, NEW.product_id, NEW.created_at, NEW.category,
                NEW.title, NEW.body, NEW.answer, NEW.answered_at)
        ON DUPLICATE KEY UPDATE product_id = VALUES(product_id), created_at = VALUES(created_at),
            category = VALUES(category), title = VALUES(title), body = VALUES(body),
            answer = VALUES(answer), answered_at = VALUES(answered_at);
    ELSEIF OLD.is_public AND OLD.product_id IS NOT NULL THEN
        DELETE FROM product_questions WHERE is_example = 0 AND question_id = OLD.inquiry_id;
    END IF;
END//

CREATE OR REPLACE TRIGGER product_questions_after_delete AFTER DELETE ON inquiries
FOR EACH ROW
BEGIN
    DELETE FROM product_questions WHERE is_example = 0 AND question_id = OLD.inquiry_id;
END//

-- InnoDB cascades do not execute triggers on inquiries.
CREATE OR REPLACE TRIGGER product_questions_before_user_delete BEFORE DELETE ON users
FOR EACH ROW
BEGIN
    DELETE pq FROM product_questions pq
    JOIN inquiries q ON pq.is_example = 0 AND pq.question_id = q.inquiry_id
    WHERE q.user_id = OLD.user_id;
END//

CREATE OR REPLACE TRIGGER product_questions_before_product_delete BEFORE DELETE ON products
FOR EACH ROW
BEGIN
    DELETE FROM product_questions WHERE is_example = 1 AND product_id = OLD.product_id;
END//
DELIMITER ;
