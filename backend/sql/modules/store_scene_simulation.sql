-- Apply to an existing store_scenes table before deploying simulation controls.
ALTER TABLE store_scenes
    ADD COLUMN IF NOT EXISTS simulation_running TINYINT UNSIGNED NOT NULL DEFAULT 1
        CHECK (simulation_running IN (0, 1));
