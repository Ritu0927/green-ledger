# Publication review

The [license inventory](dependency-licenses.csv) records npm lockfile entries including optional and development dependencies, and installed Python wheel declarations on macOS. Shared packages appear once per environment. Transitive Python versions can change on reinstall.

## Ownership still to confirm

- Check engagement terms for inherited workflows, wording and layouts in `src/data/intake.json`, `src/data/clientSurveySchema.js`, `src/app/appContext.jsx`, `src/pages/CpaDashboardPage.jsx`, `src/pages/DocumentsPage.jsx`, `src/pages/ReturnWorkspacePage.jsx`, `src/styles/tokens.css` and derivative screenshots in `docs/portfolio/gallery/`.
- Verify independent authorship or permission for `src/data/mockData.js`, `src/data/documentAnalysis.js`, `src/data/demoUsers.js` and `src/services/mockAiService.js`. Demo login strings are public test fixtures and must never be reused as credentials.
- Check fictional examples and sample layouts in `document_intelligence/render.py`, `backend/tests/fixtures/`, `docs/document-intelligence/sample/` and the embedded evidence in `site/index.html`. No confidential source brief was identified. This cannot establish ownership.

## Redistribution

Keep source separate from downloaded artifacts. Retain applicable notices for distributed libraries including bundled frontend code.

- Psycopg and psycopg-binary 3.3.10 declare LGPL-3.0-only. Review corresponding source and relinking requirements before shipping binaries. Certifi and meteorjson include MPL-2.0 terms for covered files.
- Review pypdfium2 wheel dependency licenses and OpenCV's LICENSE-3RD-PARTY.txt including FFmpeg before bundling. PostgreSQL 17.12 uses the PostgreSQL License.
- Ollama and Tesseract runtimes are external. Verify the exact Qwen 2.5 1.5B Instruct tag, tessdata_fast English weights, RapidOCR PP-OCRv5 conversions and Paddle archives separately before redistribution. Code licenses alone cannot clear weights. See `document_intelligence/setup_ocr.py` for sources and hashes.
- The two static HTML files need no installed libraries, database, models or account.

Recommend MIT for independently owned code if permissive reuse is intended. Obtain rights holder approval and identify excluded assets first. No license has been applied.
