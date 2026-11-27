-- SQLite schema for the KYB decision agent, Session 1.
-- One row per case, plus one row per director.
-- List fields are stored as JSON text.

CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    ground_truth_label TEXT NOT NULL
        CHECK (ground_truth_label IN ('Approve', 'Review', 'Reject')),
    expected_decision TEXT NOT NULL,
    expected_reason_codes TEXT NOT NULL,
    legal_name TEXT NOT NULL,
    registration_number TEXT NOT NULL UNIQUE,
    country TEXT NOT NULL,
    incorporation_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'dissolved')),
    activity_code TEXT NOT NULL,
    documents_present TEXT NOT NULL,
    documents_missing TEXT NOT NULL,
    documents_expired TEXT NOT NULL,
    expected_monthly_volume INTEGER NOT NULL,
    expected_countries TEXT NOT NULL,
    sanctions_match_type TEXT NOT NULL
        CHECK (sanctions_match_type IN ('none', 'name_only', 'confirmed')),
    sanctions_match_detail TEXT,
    registry_match TEXT NOT NULL
        CHECK (registry_match IN ('exact', 'partial', 'mismatch')),
    registry_note TEXT
);

CREATE TABLE IF NOT EXISTS directors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases (case_id),
    full_name TEXT NOT NULL,
    date_of_birth TEXT NOT NULL,
    nationality TEXT NOT NULL,
    role TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cases_label
    ON cases (ground_truth_label);
CREATE INDEX IF NOT EXISTS idx_directors_case
    ON directors (case_id);
