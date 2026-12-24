# Entity relationships

The diagram focuses on durable business records. Rate counters and the worker heartbeat are operational tables. Events carry the logical document/version graph.

```mermaid
erDiagram
    FIRMS ||--o{ USERS : employs
    FIRMS ||--o{ CLIENTS : serves
    USERS ||--o{ SESSIONS : authenticates
    USERS ||--o{ OPERATIONS : retries
    USERS ||--o{ ASSIGNMENTS : receives
    CLIENTS ||--o{ ENGAGEMENTS : owns
    ENGAGEMENTS ||--o{ ASSIGNMENTS : permits
    ENGAGEMENTS ||--o{ REQUIREMENTS : expects
    ENGAGEMENTS ||--o{ DOCUMENTS : receives
    DOCUMENTS ||--o{ JOBS : schedules
    JOBS ||--o| RUNS : completes
    RUNS ||--|{ OBSERVATIONS : proposes
    OBSERVATIONS ||--o{ DECISIONS : informs
    ENGAGEMENTS ||--o{ EVENTS : orders
    EVENTS ||--o| DECISIONS : records
    EVENTS ||--o| RETURN_ENTRIES : records
    ENGAGEMENTS ||--o{ AUDIT : traces
    ENGAGEMENTS ||--o{ TASKS : tracks
    TASKS ||--o{ INFORMATION_REQUESTS : prompts
    INFORMATION_REQUESTS ||--o| REPLIES : receives
```
