CREATE TABLE IF NOT EXISTS report_event_outbox (
    report_id UUID PRIMARY KEY,
    payload JSONB NOT NULL,
    published_at TIMESTAMPTZ
);
