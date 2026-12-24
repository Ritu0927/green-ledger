# Validation record

Run [local setup](local-development.md) first. Keep other workers off green_test. Tests create fresh synthetic tenants and preserve prior records. Only the separate development worker should run alongside the suite.

```sh
backend/local.sh test
backend/local.sh run coverage json --data-file=backend/.coverage -o backend/.local/coverage.json
GL_TARGET=test backend/local.sh run alembic -c backend/alembic.ini check
document_intelligence/.ocr/bin/python -m pytest -q document_intelligence/tests
npm run lint
npm run coverage
npm run build
npm run test:e2e
```

Both migrations ran on isolated PostgreSQL 17.12 databases. Alembic reported no schema drift. The backend suite passed 17 tests, comprising two storage unit tests and 15 integration tests. Coverage for backend/app measured 872/932 statements (93.56%) and 104/142 branches (73.24%). This excludes bootstrap, migration scripts, external OCR subprocesses and the live demo. Starlette emitted a TestClient deprecation warning for the httpx compatibility path. The previous suite passed 143 Python, 44 Vitest and seven Playwright tests. No tests were skipped in these runs.

The integration suite runs genuine extraction against local PostgreSQL. The retry test substitutes a timeout and expires a lease deliberately. The conflict test explicitly mutates a test prediction. Separate database sessions test competing draft revisions, simultaneous replay under the same key, rollback, invalid composite foreign keys, queue claims and stale completion fencing. The live [Avery check](avery-api-walkthrough.md) additionally compared snapshots across an actual API, worker and host database restart.

## Loopback observations

One local development run on Apple silicon, one worker, six native uploads and one reanalysis. HTTP time is measured in the client. SQL counts are SQLAlchemy cursor executions in the API request. Job wait spans creation to claim. Worker time covers the extraction subprocess before committing results.

| Operation | Samples | Measurement | SQL per request |
|---|---:|---:|---:|
| Original PDF upload | 6 | median 5.91 ms | 7 |
| Native processing | 7 | mean 337.43 ms | — |
| Native queue wait | 7 | mean 1,207.57 ms | — |
| Explicit projection refresh | 1 | 6.52 ms inside service | — |
| Separate image-only processing | 1 | 2,378 ms, wait 668 ms | — |
| Post-restart document list | 1 | 5.95 ms | 3 |
| Post-restart reconciliation | 1 | 14.17 ms | 6 |
| Post-restart history | 6 | median 5.06 ms | 3 |
| Post-restart included lineage | 8 | median 11.91 ms | 6 |

The initial upload and refresh preceded the additional account-specific requirement query. The post-restart views include that query. Local timing files are ignored under backend/.local/development. These small observations cannot establish production throughput, service levels or business savings.
