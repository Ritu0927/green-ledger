# Persistent workflow architecture

[Local setup](local-development.md) · [API and frontend plan](api-reference.md) · [Tests](testing.md)

```mermaid
flowchart TD
    HTTP[Local HTTP client] --> API[FastAPI session and scoped routes]
    API --> Store[Private original files]
    API --> DB[(PostgreSQL)]
    API --> Adapter[Event repository and projections]
    Adapter --> Ledger[Phase 7 ledger and finance]
    Adapter --> DB
    Worker[Host worker] -->|claim and commit| DB
    Worker --> Store
    Worker -->|PDF bytes in private scratch directory| Hybrid[Native layout and local OCR]
    Worker -->|persist typed result| Adapter
```

One codebase has two entry points. The request path handles access checks, small writes and evidence reads. The worker imports the extraction environment in a subprocess. Neither the browser nor the database performs financial calculations. React is a future client.

FastAPI 0.168.4, Pydantic 2.14.4, SQLAlchemy 2.0.59, psycopg 3.3.10 and Alembic 1.20.1 are pinned in [requirements](../../backend/requirements.txt). SQLAlchemy Core expresses constraints and PostgreSQL-specific indexes directly. Sessions own transactions. See [dialect documentation](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html) and [Alembic commands](https://alembic.sqlalchemy.org/en/latest/tutorial.html).

The database is authoritative for work and decisions. A disk original plus a digest supplies the underlying evidence. Request IDs link safe operational timings to business audit entries. Worker lifecycle events reference durable job IDs. Health reports process liveness. Readiness checks database access and exposes seconds since a worker polled, which can grow during inference.

This local configuration uses the bootstrap database role. Before hosting, separate migration and runtime privileges, enforce tenant isolation in depth, provision secrets and HTTPS, sandbox file parsing, add quotas, test coordinated database/blob restoration and define retention and audit access. No compliance or capacity claim follows from this demonstration.
