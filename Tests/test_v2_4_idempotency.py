import sqlite3
import hashlib
import uuid
import sys

from pathlib import Path
from datetime import datetime, timezone


# ============================================================
# MICROSOFT LEARN PDF COLLECTOR V2.4
# IDEMPOTENCY TEST
#
# Original V2.4 DB:
#   READ-ONLY
#
# Temporary test DB:
#   Repeated schema initialization
#
# Tests:
# 1. Schema initialization repeatability
# 2. Table and index duplication prevention
# 3. Schema definition stability
# 4. user_version stability
# 5. Data preservation
# 6. Repeated verification
#
# No PDF downloads.
# No schema modification to original DB.
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

SOURCE_DB = BASE_DIR / "Database" / "download_v2_4.sqlite3"

SCHEMA_FILE = (
    BASE_DIR
    / "Tests"
    / "Schema"
    / "download_v2_4_schema.sql"
)

RESULTS_DIR = BASE_DIR / "Tests" / "Results"

EXPECTED_TABLES = {
    "download_queue",
    "download_attempts",
    "download_events",
    "download_sessions",
}

EXPECTED_INDEXES = {
    "idx_queue_status_priority",
    "idx_queue_created_at",
    "idx_attempts_download_id",
    "idx_attempts_result",
    "idx_events_download_id",
    "idx_events_session_id",
    "idx_events_event_time",
    "idx_sessions_status",
}

PREFIX = "TEST_V2_4_IDEMPOTENCY_"


def verify(condition, message):
    if not condition:
        raise RuntimeError(f"TEST FAILED: {message}")

    print(f"PASS: {message}")


def connect_readonly(path):
    return sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro",
        uri=True,
        timeout=10
    )


def connect_readwrite(path):
    return sqlite3.connect(
        path.resolve().as_uri() + "?mode=rw",
        uri=True,
        timeout=10
    )


def get_schema_snapshot(conn):

    rows = conn.execute("""
        SELECT type, name, tbl_name, sql
        FROM sqlite_master
        WHERE type IN ('table', 'index')
          AND name NOT LIKE 'sqlite_%'
        ORDER BY type, name
    """).fetchall()

    return tuple(rows)


def get_schema_counts(conn):

    tables = {
        row[0]
        for row in conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
        """)
    }

    indexes = {
        row[0]
        for row in conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
              AND name NOT LIKE 'sqlite_%'
        """)
    }

    return tables, indexes


def get_record_counts(conn):

    return {
        table: conn.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]
        for table in sorted(EXPECTED_TABLES)
    }


def get_user_version(conn):
    return conn.execute("PRAGMA user_version").fetchone()[0]


def verify_database(conn, label):

    verify(
        conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok",
        f"{label}: Integrity check"
    )

    verify(
        len(conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()) == 0,
        f"{label}: Foreign key check"
    )

    tables, indexes = get_schema_counts(conn)

    verify(
        tables == EXPECTED_TABLES,
        f"{label}: Exactly four expected tables"
    )

    verify(
        indexes == EXPECTED_INDEXES,
        f"{label}: Exactly eight expected indexes"
    )


def create_test_copy(source, destination):

    source_conn = connect_readonly(source)
    destination_conn = sqlite3.connect(destination)

    try:
        source_conn.backup(destination_conn)
        destination_conn.commit()

    finally:
        destination_conn.close()
        source_conn.close()


def remove_test_files(path):

    for item in [
        path,
        Path(str(path) + "-journal"),
        Path(str(path) + "-wal"),
        Path(str(path) + "-shm"),
    ]:
        try:
            if item.exists():
                item.unlink()
        except OSError as error:
            print(f"WARNING: Could not remove {item}: {error}")


def main():

    print("=" * 70)
    print("V2.4 IDEMPOTENCY TEST")
    print("=" * 70)

    if not SOURCE_DB.is_file():
        print(f"STOP: Source database not found: {SOURCE_DB}")
        return 1

    if not SCHEMA_FILE.is_file():
        print(f"STOP: Approved schema file not found: {SCHEMA_FILE}")
        return 1

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    schema_sql = SCHEMA_FILE.read_text(encoding="utf-8")

    schema_hash = hashlib.sha256(
        schema_sql.encode("utf-8")
    ).hexdigest()

    print(f"\nSource database: {SOURCE_DB}")
    print(f"Schema file: {SCHEMA_FILE}")
    print(f"Schema SHA-256: {schema_hash}")

    test_db = RESULTS_DIR / (
        f"idempotency_test_{uuid.uuid4().hex}.sqlite3"
    )

    try:

        # ----------------------------------------------------
        # 1. ORIGINAL DATABASE BASELINE
        # ----------------------------------------------------

        source = connect_readonly(SOURCE_DB)

        source_baseline_schema = get_schema_snapshot(source)
        source_baseline_counts = get_record_counts(source)
        source_baseline_version = get_user_version(source)

        verify_database(source, "Original source database")

        print("\nOriginal database counts:")
        for table, count in source_baseline_counts.items():
            print(f"  {table}: {count}")

        source.close()

        # ----------------------------------------------------
        # 2. CREATE TEMPORARY DATABASE COPY
        # ----------------------------------------------------

        create_test_copy(SOURCE_DB, test_db)

        verify(
            test_db.is_file(),
            "Temporary test database created"
        )

        conn = connect_readwrite(test_db)
        conn.execute("PRAGMA foreign_keys = ON")

        verify_database(conn, "Initial test copy")

        initial_schema = get_schema_snapshot(conn)
        initial_counts = get_record_counts(conn)
        initial_version = get_user_version(conn)

        verify(
            initial_schema == source_baseline_schema,
            "Test copy schema matches original"
        )

        verify(
            initial_counts == source_baseline_counts,
            "Test copy records match original"
        )

        verify(
            initial_version == source_baseline_version,
            "Test copy user_version matches original"
        )

        conn.close()

        # ----------------------------------------------------
        # 3. FIRST SCHEMA INITIALIZATION
        # ----------------------------------------------------

        print("\nRunning schema initialization: FIRST RUN")

        conn = connect_readwrite(test_db)
        conn.execute("PRAGMA foreign_keys = ON")

        conn.executescript(schema_sql)

        first_schema = get_schema_snapshot(conn)
        first_counts = get_record_counts(conn)
        first_version = get_user_version(conn)

        verify_database(conn, "After first initialization")

        verify(
            first_schema == initial_schema,
            "First initialization did not change schema"
        )

        verify(
            first_counts == initial_counts,
            "First initialization preserved records"
        )

        verify(
            first_version == initial_version,
            "First initialization preserved user_version"
        )

        conn.close()

        # ----------------------------------------------------
        # 4. SECOND SCHEMA INITIALIZATION
        # ----------------------------------------------------

        print("\nRunning schema initialization: SECOND RUN")

        conn = connect_readwrite(test_db)
        conn.execute("PRAGMA foreign_keys = ON")

        conn.executescript(schema_sql)

        second_schema = get_schema_snapshot(conn)
        second_counts = get_record_counts(conn)
        second_version = get_user_version(conn)

        verify_database(conn, "After second initialization")

        verify(
            second_schema == first_schema,
            "Second initialization created no duplicate schema objects"
        )

        verify(
            second_counts == first_counts,
            "Second initialization preserved all records"
        )

        verify(
            second_version == first_version,
            "Second initialization preserved user_version"
        )

        # ----------------------------------------------------
        # 5. REPEATED VERIFICATION
        # ----------------------------------------------------

        print("\nRunning repeated read-only verification")

        for run_number in range(1, 4):

            verify_database(
                conn,
                f"Verification run {run_number}"
            )

            verify(
                get_schema_snapshot(conn) == second_schema,
                f"Verification run {run_number}: Schema unchanged"
            )

            verify(
                get_record_counts(conn) == second_counts,
                f"Verification run {run_number}: Record counts unchanged"
            )

        conn.close()

        # ----------------------------------------------------
        # 6. REOPEN AND FINAL SOURCE CHECK
        # ----------------------------------------------------

        conn = connect_readonly(test_db)

        verify_database(conn, "Final reopened test copy")

        verify(
            get_schema_snapshot(conn) == source_baseline_schema,
            "Final test-copy schema matches original"
        )

        verify(
            get_record_counts(conn) == source_baseline_counts,
            "Final test-copy record counts match original"
        )

        verify(
            get_user_version(conn) == source_baseline_version,
            "Final user_version matches original"
        )

        conn.close()

        # Re-open original source read-only.
        source = connect_readonly(SOURCE_DB)

        verify(
            get_schema_snapshot(source) == source_baseline_schema,
            "Original source schema unchanged"
        )

        verify(
            get_record_counts(source) == source_baseline_counts,
            "Original source records unchanged"
        )

        verify(
            get_user_version(source) == source_baseline_version,
            "Original source user_version unchanged"
        )

        verify_database(source, "Final original source")

        source.close()

        print("\nOriginal database record counts:")
        for table, count in source_baseline_counts.items():
            print(f"  {table}: {count}")

        print("\n" + "=" * 70)
        print("IDEMPOTENCY TEST: ALL TESTS PASSED")
        print("SCHEMA INITIALIZATION: REPEATABLE")
        print("DUPLICATE OBJECTS: NONE")
        print("DATA: PRESERVED")
        print("USER_VERSION: STABLE")
        print("REPEATED VERIFICATION: PASS")
        print("ORIGINAL DATABASE: UNCHANGED")
        print("=" * 70)

        return 0

    finally:
        remove_test_files(test_db)
        print("\nTemporary test database cleanup completed.")


if __name__ == "__main__":

    try:
        sys.exit(main())

    except Exception as error:
        print("\nIDEMPOTENCY TEST STOPPED.")
        print(f"ERROR: {error}")
        sys.exit(1)
