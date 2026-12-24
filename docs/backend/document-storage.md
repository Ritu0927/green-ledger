# Synthetic PDF custody

```mermaid
sequenceDiagram
    participant Client
    participant API
    participant Files
    participant DB
    Client->>API: Multipart file, CSRF and operation key
    API->>DB: Authorize and lock engagement
    API->>API: Validate bytes and compute SHA-256
    API->>DB: Check retry fingerprint
    alt New request
        API->>Files: Exclusive private write
        API->>DB: Submission, audit and response
        alt Commit fails
            API->>Files: Remove pending file on rollback
        end
    end
    API-->>Client: Scoped metadata
```

Requests need Content-Length and a maximum 13 MiB envelope. Files need X-Synthetic-Only set to yes, application/pdf, PDF signature and end marker, at most 12 MiB and 1–12 parseable pages with each dimension between 1 and 1,800 points. PDFium access within the process is serialized. A sanitized display name never determines a path. The [store interface](../../backend/app/storage.py) writes a random key in an ignored environment-specific directory and checks the digest on retrieval. A preview is rendered on demand as PNG. Download uses an attachment response and no static file path.

Replaying the same operation returns the prior submission. Another upload with a new key preserves the second submission and lets the scoped ledger assess duplication. A hard process crash between disk and database commits may leave an orphan. A lost connection during commit can leave the final transaction outcome uncertain. A production adapter needs staged objects, durable cleanup and integrity checks. The synthetic-only header is a user attestation. It cannot detect sensitive content. File checks do not provide malware isolation.
