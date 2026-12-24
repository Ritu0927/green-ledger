# PostgreSQL design

[Entity relationships](entity-relationships.md) · [SQLAlchemy metadata](../../backend/app/tables.py)

The first migration creates 19 tables. The second adds two for client clarifications. A user belongs to one firm and holds one constrained role. A client identity is unique per firm. Engagements are unique by client and year. The roster and expected statements are authored independently in [seed.py](../../backend/seed.py). Survey progress is a versioned JSONB snapshot. Each explicit checklist requirement has form, issuer, label and optional masked account. PostgreSQL treats null accounts as equal for uniqueness.

Composite foreign keys bind actors and engagements to a firm and bind jobs, runs, observations, decisions, tasks and replies to an engagement. Session, membership and professional rights are checked in application code. Several historical actor identifiers are strings to retain system actors. This is application-level authorization without database row security.

Each uploaded PDF creates an immutable submission row. Asset IDs, logical versions, authoritative links, acceptances and totals come from replaying typed events. This avoids independently editable copies of the financial state. Searchable projections retain runs, observations, decisions and independent return revisions. Money uses BIGINT cents. JSONB holds complete typed events, observation geometry, alternative candidates and provider details. Projections are reconstructed against the current roster and requirements. The stream alone cannot reconstruct past survey answers.

Indexes cover engagement history, scoped document hashes, job scheduling, observation lookup and audit order. A partial unique index allows one active job per document. Other unique keys enforce one result per job, one issue per engagement and issue key, one open thread per issue and one operation per actor and retry key. Timestamps are timezone-aware. PostgreSQL stores instants independently of the session display zone.

Each request commits or rolls back its work before sending the response. The write path checks scope before reading cached results, serializes actor/key retries using a transaction lock, and rejects changed payloads under an existing key. An engagement row lock and compare-and-swap on its revision protect event order. The repository validates the event chain on replay. No tamper-proof storage is claimed.
