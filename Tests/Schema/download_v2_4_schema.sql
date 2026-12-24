-- ============================================================
-- MICROSOFT LEARN OFFICIAL PDF COLLECTOR
-- V2.4 DATABASE SCHEMA
-- DESIGN VERSION: 1
-- ============================================================

PRAGMA foreign_keys = ON;

BEGIN TRANSACTION;

-- ============================================================
-- TABLE 1: DOWNLOAD SESSIONS
-- ============================================================

CREATE TABLE IF NOT EXISTS download_sessions (

    session_id INTEGER PRIMARY KEY AUTOINCREMENT,

    started_at TEXT NOT NULL,
    finished_at TEXT,

    status TEXT NOT NULL DEFAULT 'running'
        CHECK (
            status IN (
                'running',
                'completed',
                'interrupted',
                'failed',
                'cancelled'
            )
        ),

    total_queued INTEGER NOT NULL DEFAULT 0
        CHECK (total_queued >= 0),

    total_completed INTEGER NOT NULL DEFAULT 0
        CHECK (total_completed >= 0),

    total_failed INTEGER NOT NULL DEFAULT 0
        CHECK (total_failed >= 0),

    total_skipped INTEGER NOT NULL DEFAULT 0
        CHECK (total_skipped >= 0),

    total_bytes INTEGER NOT NULL DEFAULT 0
        CHECK (total_bytes >= 0),

    notes TEXT

);


-- ============================================================
-- TABLE 2: DOWNLOAD QUEUE
-- ============================================================

CREATE TABLE IF NOT EXISTS download_queue (

    download_id INTEGER PRIMARY KEY AUTOINCREMENT,

    source_toc_url TEXT,

    pdf_url TEXT NOT NULL UNIQUE,

    filename TEXT NOT NULL,

    expected_size INTEGER
        CHECK (
            expected_size IS NULL
            OR expected_size >= 0
        ),

    downloaded_size INTEGER NOT NULL DEFAULT 0
        CHECK (downloaded_size >= 0),

    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (
            status IN (
                'pending',
                'downloading',
                'paused',
                'retry_wait',
                'interrupted',
                'validating',
                'completed',
                'failed',
                'skipped'
            )
        ),

    priority INTEGER NOT NULL DEFAULT 0,

    attempt_count INTEGER NOT NULL DEFAULT 0
        CHECK (attempt_count >= 0),

    max_attempts INTEGER NOT NULL DEFAULT 5
        CHECK (max_attempts > 0),

    etag TEXT,

    last_modified TEXT,

    temp_path TEXT,

    final_path TEXT,

    sha256 TEXT
        CHECK (
            sha256 IS NULL
            OR (
                length(sha256) = 64
                AND sha256 NOT GLOB '*[^0-9a-f]*'
            )
        ),

    created_at TEXT NOT NULL,

    updated_at TEXT NOT NULL,

    downloaded_at TEXT,

    last_error TEXT,

    CHECK (
        expected_size IS NULL
        OR downloaded_size <= expected_size
    )

);


-- ============================================================
-- TABLE 3: DOWNLOAD ATTEMPTS
-- ============================================================

CREATE TABLE IF NOT EXISTS download_attempts (

    attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,

    download_id INTEGER NOT NULL,

    started_at TEXT NOT NULL,

    finished_at TEXT,

    http_status INTEGER,

    content_type TEXT,

    bytes_received INTEGER NOT NULL DEFAULT 0
        CHECK (bytes_received >= 0),

    duration_seconds REAL
        CHECK (
            duration_seconds IS NULL
            OR duration_seconds >= 0
        ),

    result TEXT NOT NULL
        CHECK (
            result IN (
                'running',
                'success',
                'failed',
                'interrupted',
                'cancelled'
            )
        ),

    error_type TEXT,

    error_message TEXT,

    FOREIGN KEY (download_id)
        REFERENCES download_queue(download_id)
        ON DELETE RESTRICT

);


-- ============================================================
-- TABLE 4: DOWNLOAD EVENTS
-- ============================================================

CREATE TABLE IF NOT EXISTS download_events (

    event_id INTEGER PRIMARY KEY AUTOINCREMENT,

    download_id INTEGER,

    session_id INTEGER,

    event_type TEXT NOT NULL,

    event_time TEXT NOT NULL,

    details TEXT,

    FOREIGN KEY (download_id)
        REFERENCES download_queue(download_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (session_id)
        REFERENCES download_sessions(session_id)
        ON DELETE RESTRICT

);


-- ============================================================
-- INDEXES
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_queue_status_priority
ON download_queue(status, priority DESC, download_id);

CREATE INDEX IF NOT EXISTS idx_queue_created_at
ON download_queue(created_at);

CREATE INDEX IF NOT EXISTS idx_attempts_download_id
ON download_attempts(download_id);

CREATE INDEX IF NOT EXISTS idx_attempts_result
ON download_attempts(result);

CREATE INDEX IF NOT EXISTS idx_events_download_id
ON download_events(download_id);

CREATE INDEX IF NOT EXISTS idx_events_session_id
ON download_events(session_id);

CREATE INDEX IF NOT EXISTS idx_events_event_time
ON download_events(event_time);

CREATE INDEX IF NOT EXISTS idx_sessions_status
ON download_sessions(status);


-- ============================================================
-- DATABASE VERSION
-- ============================================================

PRAGMA user_version = 1;

COMMIT;

-- ============================================================
-- END OF V2.4 DATABASE SCHEMA
-- ============================================================
