# Evidence and human decisions

```mermaid
sequenceDiagram
    participant Staff
    participant API
    participant Ledger
    participant DB
    Staff->>API: Observation, action, reason and revision
    API->>DB: Authenticate, authorize and lock engagement
    API->>Ledger: Replay events and check latest observation
    Ledger->>DB: Append decision using expected revision
    API->>Ledger: Recompute evidence and exceptions
    API->>DB: Commit decision projection, tasks and audit
    API-->>Staff: Decision receipt
```

[Postgres](../../backend/app/domain.py) implements the existing [repository protocol](../../document_intelligence/reconciliation/service.py). Each successful first run records an asset and a run. Later runs add observations to the same asset. Correction uploads have distinct asset IDs. Logical versions are derived by the Phase 7 resolver, including explicit reviewer links. No expected relationship is loaded from benchmark metadata.

The roster supplies owner identity and expected issuer independently. An optional masked account adds a specific X01 requirement to the [existing finance module](../../document_intelligence/reconciliation/finance.py). Wrong owners cannot satisfy it. Draft 1a, 25a, 2b, 2a and INT-withheld are exact cents. A preparer enters each draft amount separately. The latest revision per line is DRAFT and prior revisions are SUPERSEDED. An X22 discrepancy remains visible until evidence or the draft changes. No automatic balancing, deduction inference or filing occurs.

A decision references an observation, prior decision, original value, authenticated actor and reason. A later valid correction creates a successor. The domain protects prior acceptance across conflicting reanalysis, raises X20 and permits reviewer retention. The task projection uses one row per issue key. Disappearing issues resolve and returning issues reopen. Informational duplicates remain visible while the duplicate exists. The lineage endpoint exposes source evidence, the decision if present, and upstream dependencies for included contributions.
