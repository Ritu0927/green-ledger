# Avery Stone over HTTP

After [setup](local-development.md), run `backend/local.sh demo`. The [HTTP client](../../backend/demo.py) uses separate cookie jars for avery, prep and review at elm.invalid. It uploads original PDFs without precomputed predictions.

1. Load the independent requirements for two employers and two institutions. The first processed W-2 leaves three outstanding requirements. All four are fulfilled after processing.
2. Inspect four active statements, one repeated submission and one superseded statement. Acme and Northstar contribute $89,400 and $35,200. First Harbor Bank and corrected Savings contribute $1,284.12 and $416.49. The superseded $214.49 stays accessible.
3. The professional enters a separate draft of $1,498.61. Evidence totals $1,700.61, yielding a $202.00 difference. Wages total $124,600.00. The demo deliberately leaves X22 open.
4. The preparer changes issuer-name capitalization. A real rerun reads the printed spelling again. The reviewer retains the professional convention and verifies the replacement interest. This resolves X20 and X11. The final queue still contains X08, X22 and two X18 missing-evidence issues. This is a targeted review, not full return approval.
5. Stop and restart the processes and run `backend/local.sh demo --check`. The live comparison checks document metadata, run histories, decision records, audit entries and reconciliation against the local snapshot. It also requests lineage for included contributions.
6. Run `backend/local.sh demo --scan` for the separate Pine image-only control. Its $1,284.12 never contributes to Elm.

The test database alone injects $1,284.72 into two genuine extraction results around a $1,284.12 professional correction. The test verifies retained cents, a single conflict and reviewer resolution. The real scan returned the correct amount. There is no injection API.
