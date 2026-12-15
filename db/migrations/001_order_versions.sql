ALTER TABLE orders
    ADD COLUMN IF NOT EXISTS order_version INTEGER NOT NULL DEFAULT 0 CHECK (order_version >= 0),
    ADD COLUMN IF NOT EXISTS last_send_id UUID;
