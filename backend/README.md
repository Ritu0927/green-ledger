# Green Ledger · local workflow API

**Fictional development data only. Never upload taxpayer records.** This modular FastAPI application stores engagement evidence in PostgreSQL. The worker uses the existing local document intelligence environment. React continues to use its original demonstration services.

[Start locally](../docs/backend/local-development.md) · [Run the Avery case](../docs/backend/avery-api-walkthrough.md) · [HTTP contract and React migration](../docs/backend/api-reference.md) · [Tests and measurements](../docs/backend/testing.md)

| Area | Implementation notes |
|---|---|
| System | [Architecture](../docs/backend/architecture.md) · [Database](../docs/backend/database-design.md) · [ER diagram](../docs/backend/entity-relationships.md) |
| Access | [Sessions](../docs/backend/authentication.md) · [Permissions](../docs/backend/authorization.md) |
| Evidence | [Storage](../docs/backend/document-storage.md) · [Worker](../docs/backend/background-processing.md) · [Reconciliation](../docs/backend/reconciliation-integration.md) |

On the configured local installation, start PostgreSQL with `backend/local.sh start`, then run `backend/local.sh api` and `backend/local.sh worker` in separate terminals. See [Swagger UI](http://127.0.0.1:8187/docs). Run `backend/local.sh demo --check` to verify the saved development case.
