ALTER TABLE stock_movements
    ADD COLUMN IF NOT EXISTS transfer_id CHAR(32) NULL,
    ADD INDEX IF NOT EXISTS ix_sm_transfer (transfer_id);
