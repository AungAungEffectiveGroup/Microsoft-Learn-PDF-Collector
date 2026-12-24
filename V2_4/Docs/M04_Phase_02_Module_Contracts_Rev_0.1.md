# V2.4 M04 Phase 02 — Module Contracts

**Document:** Module Contract Design  
**Revision:** 0.1  
**Status:** Approved & Locked  
**Approval:** User approval received 2026-12-25  
**Repository:** AungAungEffectiveGroup/Microsoft-Learn-PDF-Collector  
**Scope:** M04 Phase 02 only

---

## 1. Purpose

This document defines the approved responsibilities, interfaces, selection rules, and protection boundaries for the four Phase 02 modules:

1. `source_reader.py`
2. `manifest_manager.py` — Read/Compare only
3. `incremental_manager.py`
4. `queue_manager.py`

Approval of this document authorizes the Phase 02 contract baseline. It does **not** by itself authorize implementation, modification of production data, or execution of batch downloads.

## 2. Protection Requirements

- The V2.2 source database must be opened read-only.
- V2.2–V2.3 files and data must remain untouched.
- The approved V2.4 SQLite schema must not be changed.
- Phase 02 manifest access is read/compare only. No manifest creation or update is permitted.
- No actual batch PDF downloads are permitted.
- Queue insert tests must use a disposable test database, never the real V2.4 database.
- Phase 03 and later phases are outside this authorization.
- Any change to these boundaries requires a separate review and explicit user approval.

## 3. Module Contracts

### 3.1 `source_reader.py`

**Responsibility**

Read eligible TOC records from the V2.2 source database and produce normalized PDF candidate records.

**Input**

- V2.2 source database path.
- Read-only database connection supplied through the Phase 01 `DatabaseManager`.

**Selection rule**

Only records meeting all of the following conditions are eligible:

```sql
SELECT
    url,
    status,
    discovered_at,
    title,
    pdf_size,
    pdf_filename,
    pdf_signature_valid
FROM tocs
WHERE json_valid = 1
  AND toc_type = 'Documentation'
  AND pdf_status = 'valid'
  AND pdf_signature_valid = 1
  AND status != 'test'
ORDER BY discovered_at;
```

The `status != 'test'` condition excludes known pilot/test records. Under SQL NULL semantics, records with a NULL status are also not selected; this is intentionally conservative.

**PDF URL construction**

The `tocs.url` field stores a TOC JSON URL, not a PDF URL. Build the PDF endpoint using the confirmed V2.1 rule:

```python
encoded = urllib.parse.quote(toc_url, safe="")
pdf_url = "https://learn.microsoft.com/pdf?url=" + encoded
```

**Output candidate fields**

- `source_toc_url`
- `pdf_url`
- `source_status`
- `title`
- `filename` (from `pdf_filename`)
- `expected_size` (from `pdf_size`)
- `pdf_signature_valid`

No network requests or PDF downloads are performed by this module.

### 3.2 `manifest_manager.py` — Read/Compare Only

**Responsibility**

- Determine whether the configured manifest exists.
- Read and parse an existing manifest.
- Compare candidate records with manifest records.
- Report new, missing, and changed records.

**Missing-manifest behavior**

If no manifest exists, return the explicit state `BASELINE_NOT_FOUND`. Candidate discovery and queue comparison may continue, but the module must not create a baseline.

**Write protection**

During Phase 02 this module must not:

- Create a manifest.
- Update or overwrite a manifest.
- Delete or rename a manifest.
- Create parent directories for a manifest.

Manifest creation and updates remain reserved for the approved Phase 06 scope.

### 3.3 `incremental_manager.py`

**Responsibility**

Compare normalized candidates against the existing V2.4 queue and, when available, the read-only manifest baseline.

**Comparison outcomes**

| Outcome | Meaning |
|---|---|
| `NEW` | Candidate PDF URL is not present in the queue and has no matching manifest record. |
| `ALREADY_QUEUED` | Candidate PDF URL already exists in the queue and is not completed. |
| `ALREADY_COMPLETED` | Candidate PDF URL already exists with queue status `completed`. |
| `RECONCILE_REQUIRED` | Manifest contains the candidate but the queue does not; requires explicit reconciliation handling. |
| `BASELINE_NOT_FOUND` | No manifest baseline is available; manifest comparison cannot be completed. |

The module must not download files, update the manifest, or insert queue records. It returns comparison results for the caller.

SHA-256 may be used when a relevant existing file is available for verification; Phase 02 must not download a file merely to calculate its hash.

### 3.4 `queue_manager.py`

**Responsibility**

Insert approved, validated candidate records into the V2.4 `download_queue` table while preventing duplicate PDF URLs.

**Queue rules**

- Use `pdf_url` as the unique identity key.
- New queue records use status `pending`.
- `expected_size` is populated from the source record when available.
- `downloaded_size` starts at `0`.
- Existing `pdf_url` records are treated as duplicates; do not insert another row.
- Inserts must use an explicit writable connection and a database transaction.
- On failure, roll back the transaction and report the failure.

**Testing boundary**

All insert, duplicate, and rollback tests must use a disposable copy/test database with the approved V2.4 schema. The real V2.4 queue must not be populated during Phase 02 development or testing.

## 4. Cross-Module Flow

1. `source_reader.py` reads and normalizes eligible V2.2 TOC records.
2. `manifest_manager.py` reads an existing baseline, if present, and performs comparisons without writing.
3. `incremental_manager.py` compares candidates with queue and manifest state and classifies outcomes.
4. `queue_manager.py` provides controlled queue insertion functionality; its tests use only a disposable database.

The modules must keep source discovery, comparison, and database insertion responsibilities separate.

## 5. Explicitly Out of Scope

- Actual batch PDF downloads.
- Manifest creation or updates.
- V2.2 source database writes.
- V2.4 schema changes or migrations.
- Production queue population during Phase 02 testing.
- Storage monitoring, download workers, PDF re-validation, retry/recovery, reporting writes, and archive operations.
- Phase 03 or any later implementation phase.

## 6. Approval Record

The user approved the three Phase 02 design decisions:

1. **Source selection:** select valid Documentation TOCs and exclude records with `status = 'test'`.
2. **Missing manifest:** return `BASELINE_NOT_FOUND`; do not create or write a manifest in Phase 02.
3. **Queue insertion testing:** use a disposable test database only; do not insert records into the real V2.4 queue.

**Document status: Approved & Locked — Revision 0.1.**

Implementation remains subject to the Phase 02 pre-implementation backup gate and any required implementation-specific approval.
