import sqlite3
import subprocess
import sys
import os
import uuid
from pathlib import Path
from datetime import datetime, timezone


# ============================================================
# MICROSOFT LEARN PDF COLLECTOR V2.4
# TRANSACTION & RECOVERY TEST
#
# IMPORTANT:
# - Original V2.4 database is READ-ONLY.
# - All tests run on a temporary database copy.
# - No schema modifications.
# - No PDF downloads.
# - Temporary test database is deleted after testing.
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

SOURCE_DB = BASE_DIR / "Database" / "download_v2_4.sqlite3"

RESULTS_DIR = BASE_DIR / "Tests" / "Results"

EXPECTED_TABLES = {
    "download_queue",
    "download_attempts",
    "download_events",
    "download_sessions",
}

PREFIX = "TEST_V2_4_RECOVERY_"


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def verify(condition, message):
    if not condition:
        raise RuntimeError(f"TEST FAILED: {message}")

    print(f"PASS: {message}")


def connect_rw(path):
    return sqlite3.connect(
        path.resolve().as_uri() + "?mode=rw",
        uri=True,
        timeout=10
    )


def get_counts(conn):
    return {
        table: conn.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]
        for table in sorted(EXPECTED_TABLES)
    }


def create_test_copy(source, destination):

    source_conn = sqlite3.connect(
        source.resolve().as_uri() + "?mode=ro",
        uri=True
    )

    destination_conn = sqlite3.connect(destination)

    try:
        source_conn.backup(destination_conn)
        destination_conn.commit()

    finally:
        destination_conn.close()
        source_conn.close()


def crash_worker(database_path):
    """
    Simulates abrupt process termination while
    a SQLite transaction is still active.

    os._exit intentionally bypasses normal cleanup.
    This runs ONLY against the temporary test copy.
    """

    conn = connect_rw(Path(database_path))

    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("BEGIN IMMEDIATE")

    conn.execute("""
        INSERT INTO download_sessions (
            started_at,
            status,
            notes
        )
        VALUES (?, 'running', ?)
    """, (
        timestamp(),
        PREFIX + "CRASH_WORKER"
    ))

    # Simulate sudden process termination.
    # No commit and no graceful connection close.
    os._exit(73)


def remove_test_files(path):

    candidates = [
        path,
        Path(str(path) + "-journal"),
        Path(str(path) + "-wal"),
        Path(str(path) + "-shm"),
    ]

    for item in candidates:
        try:
            if item.exists():
                item.unlink()
        except OSError as error:
            print(f"WARNING: Could not remove {item}: {error}")


def main():

    print("=" * 70)
    print("V2.4 TRANSACTION & RECOVERY TEST")
    print("=" * 70)

    if not SOURCE_DB.is_file():
        print(f"STOP: Source database not found: {SOURCE_DB}")
        return 1

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # Unique disposable test database.
    test_db = RESULTS_DIR / (
        f"transaction_recovery_test_{uuid.uuid4().hex}.sqlite3"
    )

    print(f"\nSource database: {SOURCE_DB}")
    print(f"Temporary test database: {test_db}")

    try:

        # ----------------------------------------------------
        # 1. CREATE SAFE TEST COPY
        # ----------------------------------------------------

        create_test_copy(SOURCE_DB, test_db)

        verify(
            test_db.is_file(),
            "Temporary test database created"
        )

        conn = connect_rw(test_db)

        conn.execute("PRAGMA foreign_keys = ON")

        verify(
            conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1,
            "Foreign keys enabled"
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

        initial_integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        verify(
            initial_integrity == "ok",
            "Initial test-copy integrity"
        )

        baseline_counts = get_counts(conn)

        print("\nBaseline record counts:")
        for table, count in baseline_counts.items():
            print(f"  {table}: {count}")

        # ----------------------------------------------------
        # 2. COMMIT TEST
        # ----------------------------------------------------

        conn.execute("BEGIN")

        conn.execute("""
            INSERT INTO download_sessions (
                started_at,
                status,
                notes
            )
            VALUES (?, 'completed', ?)
        """, (
            timestamp(),
            PREFIX + "COMMIT"
        ))

        conn.commit()

        committed_count = conn.execute("""
            SELECT COUNT(*)
            FROM download_sessions
            WHERE notes = ?
        """, (PREFIX + "COMMIT",)).fetchone()[0]

        verify(
            committed_count == 1,
            "COMMIT persisted test record"
        )

        # Confirm persistence after closing and reopening.
        conn.close()

        conn = connect_rw(test_db)

        committed_count = conn.execute("""
            SELECT COUNT(*)
            FROM download_sessions
            WHERE notes = ?
        """, (PREFIX + "COMMIT",)).fetchone()[0]

        verify(
            committed_count == 1,
            "COMMIT persisted after database reopen"
        )

        # Remove committed test record.
        conn.execute("BEGIN")

        conn.execute("""
            DELETE FROM download_sessions
            WHERE notes = ?
        """, (PREFIX + "COMMIT",))

        conn.commit()

        verify(
            get_counts(conn) == baseline_counts,
            "Committed test record cleaned up"
        )

        # ----------------------------------------------------
        # 3. ROLLBACK TEST
        # ----------------------------------------------------

        conn.execute("BEGIN")

        conn.execute("""
            INSERT INTO download_sessions (
                started_at,
                status,
                notes
            )
            VALUES (?, 'running', ?)
        """, (
            timestamp(),
            PREFIX + "ROLLBACK"
        ))

        before_rollback = conn.execute("""
            SELECT COUNT(*)
            FROM download_sessions
            WHERE notes = ?
        """, (PREFIX + "ROLLBACK",)).fetchone()[0]

        verify(
            before_rollback == 1,
            "Rollback test record exists inside transaction"
        )

        conn.rollback()

        after_rollback = conn.execute("""
            SELECT COUNT(*)
            FROM download_sessions
            WHERE notes = ?
        """, (PREFIX + "ROLLBACK",)).fetchone()[0]

        verify(
            after_rollback == 0,
            "ROLLBACK removed uncommitted record"
        )

        # ----------------------------------------------------
        # 4. SAVEPOINT / PARTIAL ROLLBACK
        # ----------------------------------------------------

        conn.execute("BEGIN")

        conn.execute("""
            INSERT INTO download_sessions (
                started_at,
                status,
                notes
            )
            VALUES (?, 'running', ?)
        """, (
            timestamp(),
            PREFIX + "SAVEPOINT_OUTER"
        ))

        conn.execute("SAVEPOINT inner_test")

        conn.execute("""
            INSERT INTO download_sessions (
                started_at,
                status,
                notes
            )
            VALUES (?, 'running', ?)
        """, (
            timestamp(),
            PREFIX + "SAVEPOINT_INNER"
        ))

        conn.execute("ROLLBACK TO inner_test")
        conn.execute("RELEASE inner_test")

        conn.commit()

        outer_count = conn.execute("""
            SELECT COUNT(*)
            FROM download_sessions
            WHERE notes = ?
        """, (PREFIX + "SAVEPOINT_OUTER",)).fetchone()[0]

        inner_count = conn.execute("""
            SELECT COUNT(*)
            FROM download_sessions
            WHERE notes = ?
        """, (PREFIX + "SAVEPOINT_INNER",)).fetchone()[0]

        verify(
            outer_count == 1,
            "Savepoint preserved outer transaction"
        )

        verify(
            inner_count == 0,
            "Savepoint rolled back inner transaction only"
        )

        # Clean up committed outer test record.
        conn.execute("BEGIN")

        conn.execute("""
            DELETE FROM download_sessions
            WHERE notes = ?
        """, (PREFIX + "SAVEPOINT_OUTER",))

        conn.commit()

        verify(
            get_counts(conn) == baseline_counts,
            "Savepoint test data cleaned up"
        )

        # ----------------------------------------------------
        # 5. INTERRUPTED TRANSACTION RECOVERY
        # ----------------------------------------------------

        conn.close()

        print("\nStarting simulated crash test...")

        process = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--crash-worker",
                str(test_db.resolve())
            ],
            capture_output=True,
            text=True,
            timeout=30
        )

        verify(
            process.returncode == 73,
            "Crash worker terminated at expected point"
        )

        print(
            f"Crash worker exit code: {process.returncode}"
        )

        # SQLite should recover the interrupted transaction
        # when this new connection opens the test database.
        conn = connect_rw(test_db)

        conn.execute("PRAGMA foreign_keys = ON")

        recovered_count = conn.execute("""
            SELECT COUNT(*)
            FROM download_sessions
            WHERE notes = ?
        """, (PREFIX + "CRASH_WORKER",)).fetchone()[0]

        verify(
            recovered_count == 0,
            "Interrupted transaction was rolled back"
        )

        # ----------------------------------------------------
        # 6. REOPEN AND FINAL VERIFICATION
        # ----------------------------------------------------

        conn.close()

        conn = connect_rw(test_db)

        conn.execute("PRAGMA foreign_keys = ON")

        verify(
            get_counts(conn) == baseline_counts,
            "All original test-copy record counts preserved"
        )

        verify(
            conn.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0] == "ok",
            "Final integrity check"
        )

        fk_errors = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        verify(
            len(fk_errors) == 0,
            "Final foreign key check"
        )

        conn.close()
        conn = None

        print("\nFinal baseline record counts:")
        for table, count in baseline_counts.items():
            print(f"  {table}: {count}")

        print("\n" + "=" * 70)
        print("TRANSACTION & RECOVERY TEST: ALL TESTS PASSED")
        print("COMMIT: PASS")
        print("ROLLBACK: PASS")
        print("SAVEPOINT: PASS")
        print("INTERRUPTED TRANSACTION RECOVERY: PASS")
        print("DATABASE REOPEN: PASS")
        print("INTEGRITY: OK")
        print("FOREIGN KEY ERRORS: 0")
        print("SOURCE DATABASE: NOT MODIFIED BY TEST OPERATIONS")
        print("=" * 70)

        return 0

    finally:

        if "conn" in locals() and conn is not None:
            conn.close()

        remove_test_files(test_db)

        print("\nTemporary test database cleanup completed.")


if __name__ == "__main__":

    if len(sys.argv) == 3 and sys.argv[1] == "--crash-worker":
        crash_worker(sys.argv[2])

    try:
        sys.exit(main())

    except Exception as error:
        print("\nTRANSACTION & RECOVERY TEST STOPPED.")
        print(f"ERROR: {error}")
        sys.exit(1)
