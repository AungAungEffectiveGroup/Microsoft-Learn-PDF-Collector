# Microsoft Learn Official PDF Collector

**Project:** Microsoft Learn Official PDF Collector  
**Current Version:** V2.4  
**Repository:** [AungAungEffectiveGroup/Microsoft-Learn-PDF-Collector](https://github.com/AungAungEffectiveGroup/Microsoft-Learn-PDF-Collector)  
**Current Status:** Database Test Suite Approved & Locked

## 1. Project Overview

Microsoft Learn Official PDF Collector is being developed to discover, validate, download, and manage official PDF documentation published through Microsoft Learn.

Development is milestone-based. Earlier versions are kept separate so new work can be developed and validated without changing previously approved components.

> **Current scope:** The V2.4 project files currently represent the database and test-suite stage. The V2.4 batch download engine has not yet been implemented.

## 2. Development Status

| Component | Status |
|---|---|
| V2 Discovery Engine | Completed |
| V2.1 TOC & PDF Validation Engine | Approved & Locked |
| V2.2 Database & Discovery | Approved |
| V2.3 Single PDF Download Pilot | Completed & Approved |
| V2.4 Database Design | Approved & Locked |
| V2.4 Database Test Suite | Passed, Approved & Locked |
| V2.4 M01 Batch Download Engine Plan Rev 0.2 | Approved & Locked |
| V2.4 M02 Technical Specification Rev 0.3 | Approved & Locked |
| V2.4 Batch Download Engine Implementation | Not Started |

### Milestone roadmap

```mermaid
flowchart TD
    A["V2: Discovery Engine"] --> B["V2.1: TOC & PDF Validation"]
    B --> C["V2.2: Database & Discovery"]
    C --> D["V2.3: Single PDF Download Pilot"]
    D --> E["V2.4: Database Design"]
    E --> F["Database Test Suite"]
    F --> G["M01: Batch Engine Plan"]
    G --> H["M02: Technical Specification"]
    H --> I["Future: Implementation"]
    style F fill:#d1fae5,stroke:#059669,color:#064e3b
    style G fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    style H fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    style I fill:#fef3c7,stroke:#d97706,color:#78350f
```

## 3. V2.4 Database Design

The approved V2.4 SQLite schema defines four tables:

| Table | Purpose |
|---|---|
| `download_sessions` | Tracks download session lifecycle and aggregate counters |
| `download_queue` | Stores PDF source URLs, file metadata, queue state, and download progress |
| `download_attempts` | Records individual download attempts and their outcomes |
| `download_events` | Stores related session and queue events for traceability |

The approved schema contains eight explicit indexes and uses SQLite `user_version = 1`.

### Database relationship overview

```mermaid
erDiagram
    DOWNLOAD_QUEUE ||--o{ DOWNLOAD_ATTEMPTS : has
    DOWNLOAD_QUEUE ||--o{ DOWNLOAD_EVENTS : records
    DOWNLOAD_SESSIONS ||--o{ DOWNLOAD_EVENTS : records
    DOWNLOAD_SESSIONS {
        INTEGER session_id PK
        TEXT started_at
        TEXT finished_at
        TEXT status
    }
    DOWNLOAD_QUEUE {
        INTEGER download_id PK
        TEXT pdf_url UK
        TEXT filename
        TEXT status
        TEXT final_path
        TEXT sha256
    }
    DOWNLOAD_ATTEMPTS {
        INTEGER attempt_id PK
        INTEGER download_id FK
        TEXT started_at
        TEXT finished_at
        TEXT result
    }
    DOWNLOAD_EVENTS {
        INTEGER event_id PK
        INTEGER session_id FK
        INTEGER download_id FK
        TEXT event_type
        TEXT event_time
    }
```

This diagram shows the foreign-key relationships defined in the approved schema. Consult `Tests/Schema/download_v2_4_schema.sql` for the authoritative table definitions, indexes, and constraints.

## 4. Database Test Suite

The V2.4 database test suite contains:

- CRUD testing
- Constraint testing
- Transaction and recovery testing
- Idempotency testing

The approved test milestone verified database creation, data operations, constraints, transaction handling, recovery behavior, and repeatable schema initialization. The original V2.2 database was protected as a read-only source during V2.4 validation.

## 5. Approved Batch Download Design

The M01 plan and M02 technical specification are approved. Their planned capabilities include:

- Sequential batch downloading
- Incremental download detection
- Resume and recovery
- Retry handling and polite rate limiting
- PDF validation and SHA-256 verification
- Storage monitoring and protection
- Download manifest and reporting
- Archive transfer to an external storage HDD

**These are approved design features, not implemented features.** The batch download engine implementation has not started.

### Planned download lifecycle

```mermaid
flowchart TD
    A["Read official source / TOC"] --> B["Compare source URLs, queue, and manifest"]
    B --> C{"Already completed and file verified?"}
    C -- Yes --> D["Skip duplicate download"]
    C -- No --> E["Add or reconcile queue item"]
    E --> F["Sequential download worker"]
    F --> G["Resume / retry / recovery as needed"]
    G --> H["Validate PDF and calculate SHA-256"]
    H --> I{"Validation successful?"}
    I -- Yes --> J["Mark completed and update manifest"]
    I -- No --> K["Record failure; retry or fail"]
```

## 6. Archive Design

The approved archive design uses **Local Staging + External Storage HDD**. Files older than the configured age threshold (30 days in the approved design) become archive candidates.

The intended safe transfer sequence is:

```mermaid
flowchart TD
    A["Identify archive candidate"] --> B["Copy to local staging"]
    B --> C["Verify staging SHA-256"]
    C --> D["Verify external HDD identity and availability"]
    D --> E["Copy to external archive HDD"]
    E --> F["Verify external SHA-256"]
    F --> G["Update database final_path and record event"]
    G --> H["Delete original and staging copies"]
    C -- Failed --> X["Keep original; record failure"]
    D -- Failed --> Y["Pause transfer; keep local copy"]
    F -- Failed --> Z["Do not update DB path or delete source"]
    G -- Failed --> W["Keep source; recover database update"]
```

The database remains on the PC so metadata and download history remain available while the external archive HDD is disconnected. Archived PDF content itself requires the external HDD to be connected.

## 7. Repository Structure

```text
Microsoft-Learn-PDF-Collector/
├── README.md
└── Tests/
    ├── test_v2_4_constraints.py
    ├── test_v2_4_crud.py
    ├── test_v2_4_idempotency.py
    ├── test_v2_4_transaction_recovery.py
    └── Schema/
        └── download_v2_4_schema.sql
```

The live SQLite database, downloaded PDFs, local backups, logs, and reports are intentionally excluded from this initial source repository upload.

## 8. Development and Safety Principles

1. Preserve earlier approved versions.
2. Keep V2.4 isolated from V2–V2.3.
3. Keep the V2.2 source database read-only during V2.4 work.
4. Do not modify the approved V2.4 schema without a separately reviewed change proposal and explicit approval.
5. Use official Microsoft documentation sources.
6. Verify downloaded PDF content using SHA-256.
7. Begin with a sequential worker; do not assume parallel downloading.
8. Treat approved plans and specifications separately from implementation authorization.
9. Do not start batch downloads without explicit authorization.

## 9. Project Ownership

**Owner:** AungAungEffectiveGroup  
**Repository:** [Microsoft-Learn-PDF-Collector](https://github.com/AungAungEffectiveGroup/Microsoft-Learn-PDF-Collector)

---

*This README describes the current V2.4 project files and approved milestones. Planned capabilities must not be interpreted as implemented functionality.*
