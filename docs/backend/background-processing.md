# Durable processing

```mermaid
sequenceDiagram
    participant API
    participant DB
    participant Worker
    participant Hybrid
    API->>DB: Commit QUEUED job and audit
    Worker->>DB: Lock eligible job, record lease, commit
    Worker->>Hybrid: Run private local input in child process
    Hybrid-->>Worker: Predictions, route and provider evidence
    Worker->>DB: Lock engagement and verify current claim
    alt Successful current claim
        Worker->>DB: Commit ledger events, observations, tasks and COMPLETED
    else Recoverable failure
        Worker->>DB: RETRY_PENDING or FAILED
    else Expired claim
        Worker->>DB: Discard stale completion
    end
```

The [worker](../../backend/app/worker.py) uses [FOR UPDATE SKIP LOCKED](https://www.postgresql.org/docs/17/sql-select.html) on eligible jobs, then releases the transaction before inference. The shared heartbeat records the most recent poll. A random claim token and 165-second lease fence late completions. Each attempt runs the existing hybrid CLI in its own process group with an environment allowlist and temporary directory. Timeout is 120 seconds. The worker finishes its current job on normal termination.

Layout 1.1 handles native text. A scan invokes local Tesseract and PP-OCRv5 via ONNX. A visible CORRECTED token in the chosen page text provides a correction indicator. The domain still checks document identity and values. Missing model/runtime errors have no simulated fallback. Temporary failures back off for 2 then 4 seconds. Three attempts exhaust the job. Unsupported input fails immediately. Staff can retry a failed job with remaining budget. An expired third lease becomes FAILED. There is no cancellation endpoint.

A transaction persists the hybrid observation payload and associated evidence, route and process time. Source bytes remain separate. Run history survives reanalysis. Poll /jobs/{id} for status and /ready for polling age. A hard worker crash can leave scratch files. Per-host concurrency, shared heartbeat granularity, timeout tuning and stronger process isolation require further operational testing.
