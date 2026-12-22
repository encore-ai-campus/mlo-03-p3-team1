-- 매장 체계를 DB 거점(warehouse의 오프라인 매장)으로 통일한다. 매장 ID는 warehouse.warehouse_id(VARCHAR(32))다.
-- 새 DB: users.sql·member_preferences.sql이 이미 VARCHAR(32)로 만들므로 warehouse.sql 다음에 이 파일을 적용해 외래 키만 더한다.
-- 기존 DB: 옛 숫자 매장 ID를 옮겨야 하므로 이 파일을 직접 실행하지 않고 python -m scripts.unify_store_ids로 적용한다.
--          스크립트가 칼럼 형식 변경(MODIFY) → 데이터 이전 → 외래 키 추가(ADD CONSTRAINT) 순서로 이 문장들을 실행한다.
ALTER TABLE user_favorite_stores MODIFY store_id VARCHAR(32) NOT NULL;
ALTER TABLE restock_alerts MODIFY store_id VARCHAR(32) NOT NULL;
ALTER TABLE users MODIFY preferred_store_id VARCHAR(32) NULL;
ALTER TABLE user_favorite_stores ADD CONSTRAINT fk_ufs_store FOREIGN KEY (store_id) REFERENCES warehouse(warehouse_id);
ALTER TABLE restock_alerts ADD CONSTRAINT fk_ra_store FOREIGN KEY (store_id) REFERENCES warehouse(warehouse_id);
ALTER TABLE users ADD CONSTRAINT fk_users_store FOREIGN KEY (preferred_store_id) REFERENCES warehouse(warehouse_id) ON DELETE SET NULL;
