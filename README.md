# Green Ledger
### Evidence-Grounded Financial Document Intelligence

Green Ledger helps a tax preparation team trace a draft amount to the exact boxes on submitted statements. It connects client intake, PDF extraction, duplicate detection and professional review in one local application.

**[Open the interactive sandbox](https://green-ledger-pi.vercel.app/)** · [Take a guided tour](https://green-ledger-pi.vercel.app/tour.html) · **[Live Evaluation Dashboard](https://green-ledger-pi.vercel.app/evaluation.html)** · [Product gallery](docs/portfolio/gallery.md) · [Engineering case study](docs/portfolio/case-study.md) · [Independent evaluation](docs/evaluation/results.md) · [Run locally](#run-locally)

**Try one return from three perspectives.** Start as the taxpayer, then switch roles in the same tab to see how a corrected statement changes Avery Stone’s interest income. No account or installation required. Use fictional data only.

[Product walkthrough](#product-walkthrough) · [Architecture](#how-it-works) · [Copilot and evidence lineage](#copilot-and-evidence-lineage)

## Inside the sandbox

1. **Taxpayer** — Answer the conditional intake, submit bundled PDF statements and respond to requests.
2. **Tax preparer** — Check machine readings against highlighted source boxes, save a correction, exclude a repeated W-2 and investigate a **$202.00 interest discrepancy**.
3. **Senior reviewer** — Inspect the decision history, request changes or approve eligible work. Switch back to the taxpayer for confirmation and the preparer for simulated handoff.

The sandbox uses saved extraction results and a rule-based Copilot. Changes stay in the browser tab. Role switching simulates permissions. No tax return is filed.

![Tax preparer dashboard with assigned returns and open work](docs/portfolio/sandbox/preparer.png)

<details>
<summary>Explore the taxpayer, evidence, reconciliation and reviewer screens</summary>

![Taxpayer checklist and sample document submission](docs/portfolio/sandbox/taxpayer.png)

![Editable statement review with a highlighted source amount](docs/portfolio/sandbox/evidence.png)

![Draft comparison with duplicate and superseded evidence](docs/portfolio/sandbox/reconciliation.png)

![Senior reviewer queue with cases ready for review](docs/portfolio/sandbox/reviewer.png)

</details>

[Sandbox setup and workflow guide](docs/portfolio/sandbox.md) · [Full local application](#run-locally) with authentication, private storage, live extraction and local inference. For the offline guided tour, save [index.html](site/index.html) and [evaluation.html](site/evaluation.html) together and open `index.html`.

## Why the workflow matters

A duplicate upload can inflate wages. A replacement statement can invalidate an earlier review. Even a perfectly transcribed amount can belong to the wrong account. Green Ledger keeps the source, machine reading, professional decision and independently entered draft separate so a reviewer can reconstruct the difference.

## Independent evaluation

The team froze provider configurations before blind prediction. Workers received PDF bytes only. Scoring compared saved predictions with normalized annotations and counted abstentions as misses.

| Independent synthetic evaluation | Native Layout 1.1 | Gated PP-OCRv5 | Hybrid |
|---|---:|---:|---:|
| Exact field F1 · 118 PDFs | 95.96% | 97.61% | **99.89%** |
| Monetary fields recovered | 603/660 | 658/660 | **660/660** |
| Documents with every field correct | 110/118 | 90/118 | **115/118** |

Hybrid reached **99.80% field F1** on the nested 67-file layout challenge. Only eight held-out PDFs were scans. The authors had previously designed the synthetic templates. These scores cannot establish real taxpayer accuracy.

**Downstream reliability matters.** All 68 included wage and interest contributions matched and traced to evidence, but only 68 of 82 expected contributions were included. Unresolved ownership and duplicate relationships left **50/64 subtotals exact**. Hybrid flagged all three observed field errors with 12% review precision.

[Evaluation dashboard](docs/evaluation/dashboard.html) · [Scoring methodology](docs/evaluation/methodology.md) · [Failure analysis](docs/evaluation/error-analysis.md) · [Machine-readable results](docs/evaluation/metrics.json)

## Product Walkthrough

Follow Avery Stone’s fictional 2025 engagement from intake to review. These eight captures come from the running application.

<details>
<summary>1. Sign in to a role-specific workspace</summary>

The sign-in screen opens the workspace assigned to the current user.

![Sign in to a role-specific workspace — Green Ledger](docs/portfolio/gallery/login.png)

**Implementation** — FastAPI checks credentials, creates an HttpOnly session and enforces firm and engagement access on each request.

**Business value** — Clients and staff share one application while access stays limited to assigned work.

</details>

<details>
<summary>2. Collect only the intake details that apply</summary>

The client answers a guided survey and can save progress between sections.

![Collect only the intake details that apply — Green Ledger](docs/portfolio/gallery/intake.png)

**Implementation** — React renders conditional questions from a shared schema. The server validates answers and regenerates the checklist while retaining earlier submissions.

**Business value** — Staff can follow up on specific missing records without sending every client the same document list.

</details>

<details>
<summary>3. Prioritize assigned engagements</summary>

The preparer sees outstanding requirements, processing activity, review items and client replies.

![Prioritize assigned engagements — Green Ledger](docs/portfolio/gallery/dashboard.png)

**Implementation** — The workspace combines authorized engagement data, job states and persistent review tasks. Revision checks surface activity from other users.

**Business value** — The team can see where a handoff or follow-up is waiting.

</details>

<details>
<summary>4. Check six submissions and their processing states</summary>

The statement list distinguishes completed uploads, a duplicate and a superseded version.

![Check six submissions and their processing states — Green Ledger](docs/portfolio/gallery/statements.png)

**Implementation** — A PostgreSQL queue dispatches private PDFs to a worker. Native PDF geometry is tried first. When needed, Tesseract and gated PP-OCRv5 supply additional observations.

**Business value** — Multiple copies remain inspectable without automatically treating each upload as new income.

</details>

### 5. Verify a value against its source

Selecting $416.49 highlights Box 1 on the corrected savings statement. The right panel separates the machine reading from the accepted value.

![Verify a value against its source — Green Ledger](docs/portfolio/gallery/evidence.png)

**Implementation** — Each observation carries a document version, run, page and bounding box. The preview maps that region onto the displayed page.

**Business value** — A reviewer can check the exact source without searching the file or relying on a confidence score.

### 6. Investigate the $202.00 interest discrepancy

The evidence supports $1,700.61. The independently entered draft shows $1,498.61. Expanding the line reveals the excluded original and included replacement.

![Investigate the $202.00 interest discrepancy — Green Ledger](docs/portfolio/gallery/reconciliation.png)

**Implementation** — The Python ledger resolves version relationships and sums eligible contributions in integer cents. It compares that total with a separately stored draft.

**Business value** — The preparer can explain the difference and investigate the draft before changing it.

### 7. Ask for an explanation and inspect the citations

Ledger Copilot compares the interest figures and links each statement to its supporting field.

![Ask for an explanation and inspect the citations — Green Ledger](docs/portfolio/gallery/copilot.png)

**Implementation** — Local Qwen proposes an intent. LangGraph orchestrates scoped reads, and the server checks financial cells against the ledger. A proposed clarification requires human confirmation.

**Business value** — Reviewers can follow the explanation back to its sources and challenge irrelevant answers.

<details>
<summary>8. Resolve exceptions with a professional review</summary>

The queue separates missing evidence, a duplicate and the open draft discrepancy. Filters help staff focus on the issue they own.

![Resolve exceptions with a professional review — Green Ledger](docs/portfolio/gallery/queue.png)

**Implementation** — Persistent exception identifiers keep related warnings together. Revision checks prevent stale decisions, and approval gates check unresolved evidence.

**Business value** — The team can preserve professional corrections across reanalysis and avoid premature sign-off.

</details>

## How it works

```mermaid
flowchart TD
  UI[React workspaces] --> API[FastAPI sessions and assignment checks]
  API --> DB[(PostgreSQL events, jobs and projections)]
  API --> PDF[Private synthetic PDF storage]
  DB --> W[Leased worker]
  PDF --> W
  W --> N[Native text and geometry]
  N -->|Insufficient evidence| OCR[Tesseract and gated PP-OCRv5]
  N --> E[Versioned observations]
  OCR --> E
  E --> R[Ownership, duplication and supersession]
  API --> H[Professional decisions and independent draft]
  R --> L[Python reconciliation in cents]
  H --> L
  L --> DB
  API --> C[LangGraph and local Qwen]
  C --> T[Scoped read tools and MCP]
  T --> DB
  DB --> API
```

- **Client** — Save conditional intake, track document requirements, upload PDFs and answer requests.
- **Preparer** — Inspect W-2 and 1099-INT fields, open highlighted regions, enter independent amounts and investigate exceptions.
- **Reviewer** — Compare versions, retain or supersede prior decisions, resolve conflicts, approve complete cases and reopen with history.
- **Administrator** — Manage assignments within a firm. Financial access requires independent authorization.

The background worker reads native PDF geometry first. Scans and incomplete readings can trigger local recognition. Observations retain raw values and source locations. Reanalysis appends a run. A conflicting machine reading requires review before it can replace a professional correction.

## Experimental Copilot

Qwen2.5 1.5B Instruct proposes intent through Ollama. A bounded LangGraph workflow selects among 13 authorized tools, also available through a local MCP endpoint. The ledger supplies numeric cells. A client clarification requires explicit confirmation. Copilot cannot approve an engagement or edit financial evidence.

The original independent check passed **31/51 scenarios (60.78%)**, including five denied requests. Revision 2 passed **26/32** separately reserved questions with 33/33 valid source links. Different questions and scoring prevent a direct improvement claim. Relevant answers remain harder than valid citations.

[Copilot validation](docs/portfolio/validation.md) · [AI and lineage diagrams](docs/portfolio/case-study.md) · [Three-minute interview guide](docs/portfolio/interview.md)

## Copilot and evidence lineage

### How a question reaches the ledger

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

### How a financial amount traces back to a source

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

## Technology stack

The live stack was exercised on Apple silicon with Node 24, Python 3.13, PostgreSQL 17, React/Vite, FastAPI, SQLAlchemy, Alembic, Pydantic, PDFium, OpenCV, Tesseract and ONNX Runtime. First installation requires network access for dependencies and model weights. Use fictional records only.

## Run locally

Install the **python.org macOS Python 3.13 framework** for the extraction worker. Its sandbox blocks the Homebrew runtime. Keep the local ports 5179, 8187 and 55483 free. Start Ollama before pulling the model. From the repository root on a fresh Mac with the [build prerequisites](docs/backend/local-development.md) and Ollama installed:

```sh
npm ci
python3.13 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 -m venv document_intelligence/.ocr
document_intelligence/.ocr/bin/python -m pip install -r document_intelligence/requirements-ocr.txt
document_intelligence/.ocr/bin/python -m document_intelligence.setup_ocr
sh backend/build-postgres.sh
backend/local.sh init
ollama pull qwen2.5:1.5b-instruct
npm run live
```

For later sessions, start Ollama and run **`npm run live`**. Open [Green Ledger](http://127.0.0.1:5179) or the [API reference](http://127.0.0.1:8187/docs). On a fresh database, populate Elm once from another terminal with `backend/local.sh demo`. Sign in as `prep@elm.invalid` using the locally generated password in the ignored backend environment file. Use `avery@studio.invalid` for a fresh client workflow. Ctrl+C stops services started by the launcher.

## Tests

```sh
npm run lint
npm run build
npm run coverage
npx playwright install chromium
npm run test:e2e
document_intelligence/.ocr/bin/python -m pytest -q document_intelligence/tests
backend/local.sh test
npm run test:live
backend/local.sh run node tests/live/copilot.mjs
```

The browser regression suite uses the isolated simulated interface. The live checks need local PostgreSQL. The final Copilot check also needs populated Elm, the live stack and Ollama. [Backend guide](backend/README.md) · [Database design](docs/backend/database-design.md) · [Worker lifecycle](docs/backend/background-processing.md)

**Scope** — Independent local engineering prototype using fictional data. No filing, tax advice, compliance certification or production deployment. The consumed evaluation set is reserved for historical reporting.

**[Ritu Patel](https://github.com/Ritu0927)** · M.S. Data Science · The George Washington University
