import sqlite3
from pathlib import Path
from datetime import datetime, timezone
import sys


# ============================================================
# MICROSOFT LEARN PDF COLLECTOR V2.4
# DATABASE CONSTRAINT TEST
#
# Tests:
# 1. UNIQUE
# 2. CHECK constraints
# 3. FOREIGN KEY constraints
# 4. ON DELETE RESTRICT
#
# All writes are rolled back.
# No schema modification.
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "Database" / "download_v2_4.sqlite3"

EXPECTED_TABLES = {
    "download_queue",
    "download_attempts",
    "download_events",
    "download_sessions",
}

PREFIX = "TEST_V2_4_CONSTRAINT_"


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def verify(condition, message):
    if not condition:
        raise RuntimeError(f"TEST FAILED: {message}")

    print(f"PASS: {message}")


def expect_rejection(conn, label, sql, params=()):
    """
    An invalid operation must raise sqlite3.IntegrityError.
    Each test is isolated with a SAVEPOINT.
    """

    conn.execute("SAVEPOINT constraint_test")

    try:
        conn.execute(sql, params)

    except sqlite3.IntegrityError:
        conn.execute("ROLLBACK TO constraint_test")
        conn.execute("RELEASE constraint_test")
        print(f"PASS: REJECTED - {label}")
        return

    except Exception:
        conn.execute("ROLLBACK TO constraint_test")
        conn.execute("RELEASE constraint_test")
        raise

    else:
        conn.execute("ROLLBACK TO constraint_test")
        conn.execute("RELEASE constraint_test")
        raise RuntimeError(
            f"TEST FAILED: Database accepted invalid data: {label}"
        )


def insert_queue(conn, suffix, **overrides):
    now = timestamp()

    values = {
        "source_toc_url": "https://example.invalid/test-toc.json",
        "pdf_url": f"https://example.invalid/{PREFIX}{suffix}.pdf",
        "filename": f"{PREFIX}{suffix}.pdf",
        "expected_size": 1024,
        "downloaded_size": 0,
        "status": "pending",
        "priority": 0,
        "attempt_count": 0,
        "max_attempts": 5,
        "created_at": now,
        "updated_at": now,
    }

    values.update(overrides)

    columns = ", ".join(values.keys())
    placeholders = ", ".join("?" for _ in values)

    cursor = conn.execute(
        f"INSERT INTO download_queue ({columns}) "
        f"VALUES ({placeholders})",
        tuple(values.values())
    )

    return cursor.lastrowid


def main():

    print("=" * 68)
    print("V2.4 DATABASE CONSTRAINT TEST")
    print("=" * 68)

    if not DB_PATH.is_file():
        print(f"STOP: Database not found: {DB_PATH}")
        return 1

    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=rw",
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
            "Initial integrity check"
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
            "Expected four tables found"
        )

        original_counts = {
            table: conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in sorted(EXPECTED_TABLES)
        }

        print("\nOriginal record counts:")
        for table, count in original_counts.items():
            print(f"  {table}: {count}")

        conn.execute("BEGIN IMMEDIATE")

        try:
            now = timestamp()

            # ------------------------------------------------
            # VALID TEST PARENTS
            # ------------------------------------------------

            session_cursor = conn.execute("""
                INSERT INTO download_sessions (
                    started_at,
                    status,
                    notes
                )
                VALUES (?, 'running', ?)
            """, (now, PREFIX + "SESSION"))

            session_id = session_cursor.lastrowid

            queue_id = insert_queue(
                conn,
                "BASE"
            )

            attempt_cursor = conn.execute("""
                INSERT INTO download_attempts (
                    download_id,
                    started_at,
                    result
                )
                VALUES (?, ?, 'running')
            """, (queue_id, now))

            attempt_id = attempt_cursor.lastrowid

            event_cursor = conn.execute("""
                INSERT INTO download_events (
                    download_id,
                    session_id,
                    event_type,
                    event_time,
                    details
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                queue_id,
                session_id,
                "TEST_EVENT",
                now,
                PREFIX + "EVENT"
            ))

            event_id = event_cursor.lastrowid

            verify(
                session_id and queue_id and attempt_id and event_id,
                "Valid parent and child test records created"
            )

            # =================================================
            # 1. UNIQUE CONSTRAINT
            # =================================================

            expect_rejection(
                conn,
                "Duplicate pdf_url",
                """
                INSERT INTO download_queue (
                    pdf_url,
                    filename,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    f"https://example.invalid/{PREFIX}BASE.pdf",
                    PREFIX + "DUPLICATE.pdf",
                    now,
                    now
                )
            )

            # =================================================
            # 2. STATUS CHECK CONSTRAINTS
            # =================================================

            expect_rejection(
                conn,
                "Invalid download_queue status",
                """
                UPDATE download_queue
                SET status = ?
                WHERE download_id = ?
                """,
                ("invalid_status", queue_id)
            )

            expect_rejection(
                conn,
                "Invalid download_sessions status",
                """
                UPDATE download_sessions
                SET status = ?
                WHERE session_id = ?
                """,
                ("invalid_status", session_id)
            )

            expect_rejection(
                conn,
                "Invalid download_attempts result",
                """
                UPDATE download_attempts
                SET result = ?
                WHERE attempt_id = ?
                """,
                ("invalid_result", attempt_id)
            )

            # =================================================
            # 3. SIZE AND ATTEMPT CHECK CONSTRAINTS
            # =================================================

            expect_rejection(
                conn,
                "Negative expected_size",
                """
                UPDATE download_queue
                SET expected_size = -1
                WHERE download_id = ?
                """,
                (queue_id,)
            )

            expect_rejection(
                conn,
                "Negative downloaded_size",
                """
                UPDATE download_queue
                SET downloaded_size = -1
                WHERE download_id = ?
                """,
                (queue_id,)
            )

            expect_rejection(
                conn,
                "downloaded_size greater than expected_size",
                """
                UPDATE download_queue
                SET downloaded_size = 2048
                WHERE download_id = ?
                """,
                (queue_id,)
            )

            expect_rejection(
                conn,
                "Negative attempt_count",
                """
                UPDATE download_queue
                SET attempt_count = -1
                WHERE download_id = ?
                """,
                (queue_id,)
            )

            expect_rejection(
                conn,
                "max_attempts equal to zero",
                """
                UPDATE download_queue
                SET max_attempts = 0
                WHERE download_id = ?
                """,
                (queue_id,)
            )

            # =================================================
            # 4. SHA-256 CHECK CONSTRAINT
            # =================================================

            expect_rejection(
                conn,
                "Invalid SHA-256 length",
                """
                UPDATE download_queue
                SET sha256 = ?
                WHERE download_id = ?
                """,
                ("abc123", queue_id)
            )

            expect_rejection(
                conn,
                "Invalid SHA-256 characters",
                """
                UPDATE download_queue
                SET sha256 = ?
                WHERE download_id = ?
                """,
                ("g" * 64, queue_id)
            )

            # Valid SHA-256 should be accepted.
            valid_hash = "a" * 64

            conn.execute("""
                UPDATE download_queue
                SET sha256 = ?
                WHERE download_id = ?
            """, (valid_hash, queue_id))

            verify(
                conn.execute("""
                    SELECT sha256
                    FROM download_queue
                    WHERE download_id = ?
                """, (queue_id,)).fetchone()[0] == valid_hash,
                "Valid SHA-256 accepted"
            )

            # =================================================
            # 5. OTHER CHECK CONSTRAINTS
            # =================================================

            expect_rejection(
                conn,
                "Negative bytes_received",
                """
                UPDATE download_attempts
                SET bytes_received = -1
                WHERE attempt_id = ?
                """,
                (attempt_id,)
            )

            expect_rejection(
                conn,
                "Negative duration_seconds",
                """
                UPDATE download_attempts
                SET duration_seconds = -1
                WHERE attempt_id = ?
                """,
                (attempt_id,)
            )

            # =================================================
            # 6. FOREIGN KEY CONSTRAINTS
            # =================================================

            expect_rejection(
                conn,
                "Attempt references missing download_id",
                """
                INSERT INTO download_attempts (
                    download_id,
                    started_at,
                    result
                )
                VALUES (?, ?, 'running')
                """,
                (999999999, now)
            )

            expect_rejection(
                conn,
                "Event references missing download_id",
                """
                INSERT INTO download_events (
                    download_id,
                    event_type,
                    event_time
                )
                VALUES (?, ?, ?)
                """,
                (999999999, "TEST", now)
            )

            expect_rejection(
                conn,
                "Event references missing session_id",
                """
                INSERT INTO download_events (
                    session_id,
                    event_type,
                    event_time
                )
                VALUES (?, ?, ?)
                """,
                (999999999, "TEST", now)
            )

            # =================================================
            # 7. ON DELETE RESTRICT
            # =================================================

            expect_rejection(
                conn,
                "Cannot delete queue parent while attempt exists",
                """
                DELETE FROM download_queue
                WHERE download_id = ?
                """,
                (queue_id,)
            )

            expect_rejection(
                conn,
                "Cannot delete queue parent while event exists",
                """
                DELETE FROM download_queue
                WHERE download_id = ?
                """,
                (queue_id,)
            )

            expect_rejection(
                conn,
                "Cannot delete session parent while event exists",
                """
                DELETE FROM download_sessions
                WHERE session_id = ?
                """,
                (session_id,)
            )

            # ------------------------------------------------
            # FINAL ROLLBACK
            # ------------------------------------------------

            conn.rollback()

            print("\nAll constraint tests completed.")
            print("Transaction rolled back.")

            final_counts = {
                table: conn.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]
                for table in sorted(EXPECTED_TABLES)
            }

            verify(
                final_counts == original_counts,
                "Original record counts preserved"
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
            for table, count in final_counts.items():
                print(f"  {table}: {count}")

            print("\n" + "=" * 68)
            print("CONSTRAINT TEST: ALL TESTS PASSED")
            print("INVALID DATA: REJECTED")
            print("VALID SHA-256: ACCEPTED")
            print("TRANSACTION: ROLLED BACK")
            print("ORIGINAL DATA: PRESERVED")
            print("=" * 68)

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
        print("\nCONSTRAINT TEST STOPPED.")
        print(f"ERROR: {error}")
        sys.exit(1)
