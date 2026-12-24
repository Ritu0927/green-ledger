# Server permissions

The server reads role, firm and active membership on every authenticated call. Client assignments are provisioned by the synthetic seed. Staff assignments require a same-firm administrator. Object lookups restrict the query to allowed engagements. An unavailable resource returns 404, and role denials return 403. IDs supplied in request bodies identify targets only.

| Capability | Client | Preparer | Reviewer | Admin |
|---|---|---|---|---|
| Assigned client, engagement, requirements, PDF and job status | Yes | Yes | Yes | No |
| Save survey / add expected statement | Both | Statement | No | No |
| Upload / request first analysis | Both | Both | Analysis | No |
| Reanalyze, inspect evidence, decisions, history, tasks | No | Yes | Yes | No |
| Verify, correct, request, escalate or reopen fields | No | Yes | Yes | No |
| Adjudicate reanalysis conflict or disputed link | No | No | Yes | No |
| Write independent draft entries | No | Yes | No | No |
| Read targeted clarification / respond | Both | Read and send | Read and send | No |
| Create or rename roster client, create engagement, assign or revoke staff | No | No | No | Yes |

A task escalation changes queue state. A field escalation is a separate ledger decision requiring reviewer follow-up. Resolving an exception cannot clear a financial evidence block by itself. Closing a message thread has no effect on the ledger. Notifications are pending inbox views. There is no broadcast or email delivery.

The backend implements these policies independently of browser permissions. Provisioning new client logins and mapping one person to multiple firms remain separate administrative work.
