# Role-based sandbox

The sandbox is a separate React build for visitors. Run `npm ci`, then:

```sh
npm run build:sandbox
python3 -m http.server 4198 --bind 127.0.0.1 --directory dist-sandbox
```

Open [the sandbox](http://127.0.0.1:4198). Stop the server before running `npm run test:sandbox` with Playwright Chromium installed. Serve only the generated `dist-sandbox/` folder as a static site. Its root opens the role menu. The build preserves the [original walkthrough](../../site/index.html) at `tour.html` and the [evaluation dashboard](../../site/evaluation.html) at `evaluation.html`.

| Experience | Evidence and decisions | Storage |
| --- | --- | --- |
| Interactive sandbox | Select sample PDFs, inspect saved extractions, correct readings and move one case between roles. Copilot responds using rules and current case data. | This tab’s session storage until reset or tab closure |
| Guided tour | Replay ten steps and a saved Copilot answer. No edits. | Static HTML |
| [Full local application](setup.md) | Authenticated uploads, extraction workers, professional decisions, staff-only notes and local model inference | PostgreSQL and private files |

## Try the review loop

1. Start as taxpayer. Complete intake for two employers and two interest accounts. Submit five PDFs, leaving the corrected savings statement out.
2. Switch to preparer. Open Avery, request the remaining statement and return as taxpayer to reply and submit it. Close the request as preparer.
3. Open the corrected statement. Select its issuer, edit the capitalization, give a reason and save. Add an internal note. Reanalyze the sample and retain the correction with a reason. This replays the original machine reading.
4. Exclude the repeated W-2 and select the replacement. Verify both distinct W-2s, the bank statement and the corrected savings statement. Compare $1,700.61 with the independently seeded $1,498.61. Ask Copilot about the difference and follow its source buttons. Enter a revised draft with a reason.
5. Submit for review. As senior reviewer, request changes. Respond and resubmit as preparer. Approve as reviewer, send for confirmation, confirm as taxpayer and complete the simulated handoff as preparer. Reset clears all three examples.

## Boundaries

Use fictional input only. Roles share browser storage and offer no authentication or confidentiality boundary. Staff notes are hidden in taxpayer views. Anyone controlling the tab can switch roles or inspect its data. There is no outbound messaging, live inference, arbitrary upload, tax computation or filing. The sample checklist supplements the assigned record set. Extra supporting items use simulation confirmations. Only wages and taxable interest are aggregated. Unentered optional draft lines are marked as missing, never counted as matches.

The fixture adapter uses the existing Layout 1.1 provider on six Avery sources and two reviewed examples. To refresh those assets only, run `python -m src.sandbox.samples` in the document intelligence environment. The sandbox uses explicit scenario relationships and integer cents. Its checks are educational simulations. The live backend retains authoritative reconciliation and authorization. Live staff can append engagement, document, observation or task notes via `POST /api/v1/engagements/{id}/notes`. The assigned team reads them in the audit timeline.

## Screens

[Taxpayer](sandbox/taxpayer.png) · [Preparer](sandbox/preparer.png) · [Evidence review](sandbox/evidence.png) · [Reconciliation](sandbox/reconciliation.png) · [Senior reviewer](sandbox/reviewer.png)
