CREATE TABLE IF NOT EXISTS failure_records (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    failure_type        TEXT NOT NULL,
    robot_task          TEXT NOT NULL,
    cause               TEXT,
    attempted_solutions TEXT,
    outcome             TEXT,
    source              TEXT NOT NULL,
    source_type         TEXT NOT NULL DEFAULT 'arxiv',
    keywords            TEXT[],
    arxiv_id            TEXT,
    paper_title         TEXT,
    created_at          TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS failure_records_fts ON failure_records
    USING gin(to_tsvector('english',
        coalesce(cause,'') || ' ' ||
        coalesce(robot_task,'') || ' ' ||
        coalesce(failure_type,'')
    ));

-- Enable RLS and allow public reads (no user data in this table)
ALTER TABLE failure_records ENABLE ROW LEVEL SECURITY;

CREATE POLICY "allow_public_read" ON failure_records
    FOR SELECT USING (true);

CREATE POLICY "allow_service_insert" ON failure_records
    FOR INSERT WITH CHECK (true);
