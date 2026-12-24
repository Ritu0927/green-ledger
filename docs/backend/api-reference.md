# HTTP and React integration contract

[Live OpenAPI](http://127.0.0.1:8187/openapi.json) · [Interactive documentation](http://127.0.0.1:8187/docs) · [Executable client](../../backend/demo.py)

All paths below follow /api/v1. Send JSON except for multipart uploads. Use the session cookie, X-CSRF-Token on authenticated writes and a fresh Idempotency-Key of 8–100 letters, digits, dots, underscores or hyphens for every business command. Reuse this key only to retry identical content. Uploads also require X-Synthetic-Only set to yes. Write bodies require a known Content-Length. Read X-Request-ID for correlation, X-SQL-Count for statement count and Server-Timing for server duration.

Collections with pagination accept limit (1–200, default 50), offset and order (asc or desc). Filter clients with q, engagements with year, tasks with engagement and rule, inbox with engagement and pending. Evidence snapshots and requirement lists represent one whole engagement. Use 201 for new resources, 202 for queued work, 401 for missing session, 403 for denied action, 404 for inaccessible objects, 409 for stale/conflicting commands, 413/415/422 for invalid content and 429 for throttling. On 409 refetch and require a fresh decision. Validation errors omit supplied input.

## Browser migration order

Keep UI state such as focus and open panels in React. Introduce a credentialed fetch adapter behind a development switch, invalidate cached data on logout or scope changes, and remove the matching mock writes at each cutover. Never mix local and server financial records in a single engagement.

| Existing operation | Server contract |
|---|---|
| 1. Auth context login, restoration, logout | POST /auth/login, GET /auth/me, POST /auth/logout. Use the server identity and in-memory CSRF. |
| 2. Client and return selection, admin setup | GET /clients and /engagements, detail by ID, /engagements/{id}/summary. Admin POST /clients, PATCH /clients/{id}, POST /engagements and /engagements/{id}/assign with actor and optional revoke. |
| 3. saveSurveyAnswers, saveSurveyProgress, submitSurvey | GET and PUT /engagements/{id}/survey with answers, section, submitted and survey revision. Existing display rules stay local until validated on the server. |
| addManualChecklistItem, generated requirements, markSurveyAnswerForClarification | GET and POST /engagements/{id}/requirements for supported form and issuer pairs. Free-text tasks and question-level clarification still need a contract. |
| 4. submitClientDocumentRequest, preview and document focus | POST and GET /engagements/{id}/documents. GET /documents/{id}, /preview?page=1, /download, /versions and /history. Only mark fulfilled from server requirements. |
| analyzeDocument, reanalyzeDocument, analyzeDocuments, runBatchDocumentAnalysis | POST /documents/{id}/analyze per document. Poll GET /jobs/{id}, POST /jobs/{id}/retry when eligible. Use bounded client concurrency. |
| 5. updateDocumentAnalysis, syncDocumentReviewState, verifyDocumentField, correctDocumentField | GET /documents/{id}/observations and /decisions. POST /observations/{id}/decisions with latest ledger revision. GET /decisions/{id} for actor and history. |
| compareDocumentToReturn, getInsightsForReturn, upsertInsights | GET /engagements/{id}/reconciliation and /contributions. POST /engagements/{id}/reconcile to refresh. GET /contributions/{id}/lineage and /observations/{id}/evidence for source highlights. |
| acceptInsightRecommendation, saveFieldCorrection | Distinguish source decisions from draft changes. GET /engagements/{id}/return-entries and PUT /engagements/{id}/return-entries/{field} using explicit cents and a reason. |
| 6. documentExceptionQueue, getNextDocumentException, createTaskFromInsight, generateTaskFromAlert, createTaskFromAlert | GET /review-queue and /exceptions/{id}. Tasks are created by the projection. Navigate the returned queue without creating copies. |
| escalateDocumentAlert, escalateInsight, completeReviewerTask | POST /exceptions/{id}/escalate or /resolve. Use reviewer POST /documents/{id}/relationships for a supported disputed link. A field escalation uses the decision endpoint. |
| createInformationRequestDraft, confirmInformationRequest, client response | Compose locally and POST /exceptions/{id}/requests. GET /requests?pending=true, POST /requests/{id}/respond then /close. One reply per thread. No generated message or due-date automation. |
| pushAuditEvent, appendClientActivity | Read GET /engagements/{id}/timeline or /audit-history as assigned staff. The server writes events. Client-facing updates use the scoped inbox. |
| Operations | GET /health and /ready. |

Examples for an assigned preparer use the current revision from reconciliation. The following requests are alternatives at the same starting revision.

```http
PUT /api/v1/engagements/elm-avery-2025/return-entries/2b
Content-Type: application/json
Idempotency-Key: independent-draft-01
X-CSRF-Token: <from-session>

{"revision":12,"cents":149861,"reason":"Prior draft from independent worksheet"}
```

```http
POST /api/v1/observations/{observation_id}/decisions
Content-Type: application/json
Idempotency-Key: source-review-01
X-CSRF-Token: <from-session>

{"revision":12,"action":"verify","accepted":41649,"reason":"Checked against corrected source"}
```

The browser attaches the session cookie and request length. Several read endpoints have flexible dictionary response schemas. Before replacing the current mock services, freeze those projections in generated TypeScript contracts and test parity for the role matrix, survey branching, reviewer routing and unsupported forms.
