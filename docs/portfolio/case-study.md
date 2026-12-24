# From a statement to a defensible amount

[Walkthrough](walkthrough.html) · [System architecture](../../README.md#how-it-works) · [Independent results](../evaluation/results.md)

A preparer needs to know whether a mismatch reflects bad transcription, a repeated submission, a replacement or an outdated draft. A single editable “amount” would erase those distinctions. The product gives each role a different view of one engagement and keeps corrections separate from extraction runs.

## Follow the evidence

```mermaid
flowchart LR
  V[Statement version] --> R[Analysis run]
  R --> O[Observation]
  O --> P[Page and box]
  O --> D[Human decision]
  O --> C[Contribution]
  D --> C
  C --> S[Subtotal]
  S --> X[Discrepancy]
  F[Independent draft] --> X
```

For Avery Stone, two employers support $124,600 in wages. A repeated submission is excluded by hash. A savings statement changes from $214.49 to $416.49. With a separate $1,284.12 bank statement, the current evidence supports $1,700.61. The draft is $1,498.61. The $202 gap matches the replacement change. Only a person can establish the draft’s original basis.

The local worker leases a job, releases its database transaction during inference and appends results afterward. Exact cents avoid rounding drift. Conservative holds protect against double counting at the cost of missing valid contributions. The evaluation found 100% contribution precision and 82.93% recall.

## Bound the assistant

```mermaid
flowchart TD
  A[Session and engagement scope] --> I[Qwen intent proposal]
  I --> G{Policy and entity check}
  G -->|Unclear| Q[Clarify or abstain]
  G -->|Supported| T[Scoped evidence tools]
  T --> C{Relevant and supported?}
  C -->|No| Q
  C -->|Yes| R[Cited facts and suggested action]
  R -->|Request draft only| H[Explicit human confirmation]
  H --> V[Recheck permissions and revision]
  V --> M[Audited client request]
```

The model never receives a database connection. A constrained plan controls reads, the domain supplies totals, and the viewer links back to the extraction run. The surprising failure was a valid citation answering the wrong question. [Revision 2](validation.md) adds term matching, issuer selection and ambiguity checks. It still misses paraphrases and should remain supervised.
