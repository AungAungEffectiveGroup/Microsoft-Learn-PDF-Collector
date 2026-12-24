import sqlite3
from pathlib import Path
from datetime import datetime, timezone
import sys


# ============================================================
# MICROSOFT LEARN PDF COLLECTOR V2.4
# CRUD DATABASE TEST
#
# IMPORTANT:
# - Uses V2.4 database only.
# - Does not create or modify the schema.
# - All test writes are rolled back.
# - Existing database records are preserved.
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

DB_PATH = BASE_DIR / "Database" / "download_v2_4.sqlite3"

EXPECTED_TABLES = {
    "download_queue",
    "download_attempts",
    "download_events",
    "download_sessions",
}

TEST_PREFIX = "TEST_V2_4_CRUD_"


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def verify(condition, message):
    if not condition:
        raise RuntimeError(f"TEST FAILED: {message}")

    print(f"PASS: {message}")


def main():

    print("=" * 65)
    print("V2.4 CRUD TEST")
    print("=" * 65)

    print(f"Database: {DB_PATH}")

    if not DB_PATH.is_file():
        print("STOP: V2.4 database not found.")
        return 1

    # Open existing database only. Never create a new database.
    connection_uri = DB_PATH.as_uri() + "?mode=rw"

    conn = sqlite3.connect(
        connection_uri,
        uri=True,
        timeout=10
    )

    try:
        conn.execute("PRAGMA foreign_keys = ON")

        verify(
            conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1,
            "Foreign keys enabled"
        )

        verify(
            conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "Initial database integrity"
        )

        tables = {
            row[0]
            for row in conn.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                  AND name NOT LIKE 'sqlite_%'
            """)
        }

        verify(
            tables == EXPECTED_TABLES,
            "Expected four V2.4 tables found"
        )

        # Record original counts for rollback verification.
        original_counts = {}

        for table in sorted(EXPECTED_TABLES):
            original_counts[table] = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

        print("\nOriginal record counts:")
        for table, count in sorted(original_counts.items()):
            print(f"  {table}: {count}")

        # Start an isolated transaction.
        conn.execute("BEGIN IMMEDIATE")

        try:
            now = timestamp()

            # ------------------------------------------------
            # CREATE: Session
            # ------------------------------------------------

            cursor = conn.execute("""
                INSERT INTO download_sessions (
                    started_at,
                    status,
                    total_queued,
                    notes
                )
                VALUES (?, 'running', 1, ?)
            """, (
                now,
                TEST_PREFIX + "SESSION"
            ))

            session_id = cursor.lastrowid

            verify(session_id is not None, "CREATE session")

            # ------------------------------------------------
            # CREATE: Queue record
            # ------------------------------------------------

            test_pdf_url = (
                "https://example.invalid/"
                + TEST_PREFIX
                + "document.pdf"
            )

            cursor = conn.execute("""
                INSERT INTO download_queue (
                    source_toc_url,
                    pdf_url,
                    filename,
                    expected_size,
                    downloaded_size,
                    status,
                    priority,
                    attempt_count,
                    max_attempts,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                "https://example.invalid/test-toc.json",
                test_pdf_url,
                TEST_PREFIX + "document.pdf",
                1024,
                0,
                "pending",
                0,
                0,
                5,
                now,
                now
            ))

            download_id = cursor.lastrowid

            verify(download_id is not None, "CREATE queue record")

            # ------------------------------------------------
            # CREATE: Download attempt
            # ------------------------------------------------

            cursor = conn.execute("""
                INSERT INTO download_attempts (
                    download_id,
                    started_at,
                    bytes_received,
                    result
                )
                VALUES (?, ?, ?, ?)
            """, (
                download_id,
                now,
                0,
                "running"
            ))

            attempt_id = cursor.lastrowid

            verify(attempt_id is not None, "CREATE attempt record")

            # ------------------------------------------------
            # CREATE: Event
            # ------------------------------------------------

            cursor = conn.execute("""
                INSERT INTO download_events (
                    download_id,
                    session_id,
                    event_type,
                    event_time,
                    details
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                download_id,
                session_id,
                "TEST_CREATED",
                now,
                TEST_PREFIX + "EVENT"
            ))

            event_id = cursor.lastrowid

            verify(event_id is not None, "CREATE event record")

            # ------------------------------------------------
            # READ
            # ------------------------------------------------

            queue_row = conn.execute("""
                SELECT pdf_url, filename, status
                FROM download_queue
                WHERE download_id = ?
            """, (download_id,)).fetchone()

            verify(
                queue_row is not None
                and queue_row[0] == test_pdf_url
                and queue_row[1] == TEST_PREFIX + "document.pdf"
                and queue_row[2] == "pending",
                "READ queue record"
            )

            attempt_row = conn.execute("""
                SELECT download_id, result
                FROM download_attempts
                WHERE attempt_id = ?
            """, (attempt_id,)).fetchone()

            verify(
                attempt_row == (download_id, "running"),
                "READ attempt record"
            )

            event_row = conn.execute("""
                SELECT download_id, session_id, event_type
                FROM download_events
                WHERE event_id = ?
            """, (event_id,)).fetchone()

            verify(
                event_row == (
                    download_id,
                    session_id,
                    "TEST_CREATED"
                ),
                "READ event record"
            )

            # ------------------------------------------------
            # UPDATE
            # ------------------------------------------------

            conn.execute("""
                UPDATE download_queue
                SET status = 'downloading',
                    downloaded_size = 512,
                    attempt_count = 1,
                    updated_at = ?
                WHERE download_id = ?
            """, (timestamp(), download_id))

            updated_queue = conn.execute("""
                SELECT status, downloaded_size, attempt_count
                FROM download_queue
                WHERE download_id = ?
            """, (download_id,)).fetchone()

            verify(
                updated_queue == ("downloading", 512, 1),
                "UPDATE queue record"
            )

            conn.execute("""
                UPDATE download_sessions
                SET total_bytes = 512,
                    notes = ?
                WHERE session_id = ?
            """, (
                TEST_PREFIX + "UPDATED",
                session_id
            ))

            updated_session = conn.execute("""
                SELECT total_bytes, notes
                FROM download_sessions
                WHERE session_id = ?
            """, (session_id,)).fetchone()

            verify(
                updated_session == (
                    512,
                    TEST_PREFIX + "UPDATED"
                ),
                "UPDATE session record"
            )

            # ------------------------------------------------
            # DELETE
            # Delete child records before parent records.
            # ------------------------------------------------

            conn.execute("""
                DELETE FROM download_events
                WHERE event_id = ?
            """, (event_id,))

            verify(
                conn.execute("""
                    SELECT COUNT(*)
                    FROM download_events
                    WHERE event_id = ?
                """, (event_id,)).fetchone()[0] == 0,
                "DELETE event record"
            )

            conn.execute("""
                DELETE FROM download_attempts
                WHERE attempt_id = ?
            """, (attempt_id,))

            verify(
                conn.execute("""
                    SELECT COUNT(*)
                    FROM download_attempts
                    WHERE attempt_id = ?
                """, (attempt_id,)).fetchone()[0] == 0,
                "DELETE attempt record"
            )

            conn.execute("""
                DELETE FROM download_queue
                WHERE download_id = ?
            """, (download_id,))

            verify(
                conn.execute("""
                    SELECT COUNT(*)
                    FROM download_queue
                    WHERE download_id = ?
                """, (download_id,)).fetchone()[0] == 0,
                "DELETE queue record"
            )

            conn.execute("""
                DELETE FROM download_sessions
                WHERE session_id = ?
            """, (session_id,))

            verify(
                conn.execute("""
                    SELECT COUNT(*)
                    FROM download_sessions
                    WHERE session_id = ?
                """, (session_id,)).fetchone()[0] == 0,
                "DELETE session record"
            )

            # ------------------------------------------------
            # ROLLBACK: Preserve the original database state.
            # ------------------------------------------------

            conn.rollback()

            print("\nTransaction rolled back successfully.")

            # ------------------------------------------------
            # FINAL VERIFICATION
            # ------------------------------------------------

            final_counts = {}

            for table in sorted(EXPECTED_TABLES):
                final_counts[table] = conn.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]

            verify(
                final_counts == original_counts,
                "Original record counts preserved after rollback"
            )

            verify(
                conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0] == "ok",
                "Final database integrity"
            )

            fk_errors = conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            verify(
                len(fk_errors) == 0,
                "Final foreign key check"
            )

            print("\nFinal record counts:")
            for table, count in sorted(final_counts.items()):
                print(f"  {table}: {count}")

            print("\n" + "=" * 65)
            print("CRUD TEST: ALL TESTS PASSED")
            print("DATABASE: ORIGINAL DATA PRESERVED")
            print("TEST TRANSACTION: ROLLED BACK")
            print("=" * 65)

            return 0

        except Exception:
            conn.rollback()
            raise

    finally:
        conn.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print("\nCRUD TEST STOPPED.")
        print(f"ERROR: {error}")
        sys.exit(1)
