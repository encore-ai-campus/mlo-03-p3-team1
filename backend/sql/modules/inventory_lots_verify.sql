-- Read-only cutover checks. Each query must return zero rows after backfill/cutover.

-- Missing or mismatched LOT quantity at a warehouse/product.
SELECT ws.warehouse_id, ws.product_id, ws.quantity AS warehouse_quantity,
       COALESCE(ls.lot_quantity, 0) AS lot_quantity
FROM warehouse_stock AS ws
LEFT JOIN (
    SELECT warehouse_id, product_id, SUM(quantity) AS lot_quantity
    FROM warehouse_lot_stock
    GROUP BY warehouse_id, product_id
) AS ls ON ls.warehouse_id = ws.warehouse_id AND ls.product_id = ws.product_id
WHERE ws.quantity <> COALESCE(ls.lot_quantity, 0);

-- New movement rows without matching LOT movements, or with mismatched quantities.
-- Set @LOT_CUTOVER_MOVEMENT_ID to the first movement created by the LOT-aware app.
-- An unset variable returns one error row instead of a false pass.
SELECT NULL AS movement_id, NULL AS movement_quantity, NULL AS lot_quantity
WHERE @LOT_CUTOVER_MOVEMENT_ID IS NULL
UNION ALL
SELECT sm.movement_id, sm.quantity AS movement_quantity,
       COALESCE(lm.lot_quantity, 0) AS lot_quantity
FROM stock_movements AS sm
LEFT JOIN (
    SELECT movement_id, SUM(quantity) AS lot_quantity
    FROM stock_lot_movements
    GROUP BY movement_id
) AS lm ON lm.movement_id = sm.movement_id
WHERE sm.movement_id >= @LOT_CUTOVER_MOVEMENT_ID
  AND sm.quantity <> COALESCE(lm.lot_quantity, 0);

-- A movement must not refer to a LOT belonging to another product.
SELECT lm.movement_id, lm.product_id, sm.product_id AS stock_product_id
FROM stock_lot_movements AS lm
JOIN stock_movements AS sm ON sm.movement_id = lm.movement_id
WHERE lm.product_id <> sm.product_id;

-- Invalid chronology or a VERIFIED LOT with missing observed data.
SELECT lot_id, product_id, lot_code
FROM inventory_lots
WHERE (manufactured_on IS NOT NULL AND expires_on IS NOT NULL
       AND manufactured_on > expires_on)
   OR (date_status = 'VERIFIED' AND
       (supplier_lot_code IS NULL OR received_on IS NULL OR expires_on IS NULL));
