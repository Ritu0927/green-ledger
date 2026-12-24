# Independent results

[Interactive dashboard](dashboard.html) · [Definitions](methodology.md) · [Failure register](error-analysis.md) · [Counts and individual checks](metrics.json)

Each row is a separate slice. Correct documents require every field correct and no spurious predictions. IoU uses attempted populated fields. Times are median / P95 in milliseconds.

## Layout 1.1

Held-out engagement bootstrap 95% interval for field F1 is 93.52%–98.28% and for monetary recall is 86.34%–96.34%.

| Slice | Correct docs | Class acc / macro F1 | Field P / R / F1 | Exact / populated | Money exact | Missing / wrong / unflagged money | IoU | Review P / R | ms |
|---|---|---|---|---|---|---|---|---|---|
| development | 114/126 | 90.48% / 95.00% | 100.00% / 90.81% / 95.18% | 1363/1501 | 637/700 | 63 / 0 / 0 | 0.821 | 94.52% / 100.00% | 2.6 / 3.7 |
| heldout | 110/118 | 93.22% / 96.49% | 100.00% / 92.24% / 95.96% | 1296/1405 | 603/660 | 57 / 0 / 0 | 0.834 | 98.20% / 100.00% | 3.3 / 4.8 |
| native | 110/110 | 100.00% / 100.00% | 100.00% / 100.00% / 100.00% | 1296/1296 | 603/603 | 0 / 0 / 0 | 0.834 | — / — | 3.3 / 4.8 |
| scan | 0/8 | 0.00% / 0.00% | — / 0.00% / 0.00% | 0/109 | 0/57 | 57 / 0 / 0 | — | 98.20% / 100.00% | 0.6 / 0.9 |
| unseen | 61/67 | 91.04% / 95.20% | 100.00% / 90.10% / 94.79% | 692/768 | 316/355 | 39 / 0 / 0 | 0.843 | 97.44% / 100.00% | 3.4 / 4.8 |
| 1099-INT | 56/58 | 96.55% / 98.25% | 100.00% / 96.51% / 98.22% | 498/516 | 162/168 | 6 / 0 / 0 | 0.838 | 90.00% / 100.00% | 3.0 / 3.8 |
| W-2 | 54/60 | 90.00% / 94.74% | 100.00% / 89.76% / 94.61% | 798/889 | 441/492 | 51 / 0 / 0 | 0.831 | 100.00% / 100.00% | 3.7 / 4.8 |

## Gated PP-OCRv5

Held-out engagement bootstrap 95% interval for field F1 is 96.20%–98.76% and for monetary recall is 99.24%–100.00%.

| Slice | Correct docs | Class acc / macro F1 | Field P / R / F1 | Exact / populated | Money exact | Missing / wrong / unflagged money | IoU | Review P / R | ms |
|---|---|---|---|---|---|---|---|---|---|
| development | 119/126 | 100.00% / 100.00% | 100.00% / 99.53% / 99.77% | 1494/1501 | 694/700 | 6 / 0 / 0 | 0.788 | 2.41% / 100.00% | 5869.4 / 13302.1 |
| heldout | 90/118 | 100.00% / 100.00% | 97.79% / 97.44% / 97.61% | 1369/1405 | 658/660 | 2 / 0 / 0 | 0.831 | 4.90% / 27.78% | 2479.9 / 3233.9 |
| native | 84/110 | 100.00% / 100.00% | 97.61% / 97.53% / 97.57% | 1264/1296 | 603/603 | 0 / 0 / 0 | 0.833 | 3.23% / 18.75% | 2461.6 / 3233.9 |
| scan | 6/8 | 100.00% / 100.00% | 100.00% / 96.33% / 98.13% | 105/109 | 55/57 | 2 / 0 / 0 | 0.808 | 22.22% / 100.00% | 2558.4 / 2763.0 |
| unseen | 40/67 | 100.00% / 100.00% | 95.95% / 95.57% / 95.76% | 734/768 | 354/355 | 1 / 0 / 0 | 0.851 | 5.97% / 23.53% | 2463.4 / 3080.1 |
| 1099-INT | 36/58 | 100.00% / 100.00% | 95.32% / 94.77% / 95.04% | 489/516 | 167/168 | 1 / 0 / 0 | 0.835 | 5.44% / 29.63% | 2174.5 / 2604.2 |
| W-2 | 54/60 | 100.00% / 100.00% | 99.21% / 98.99% / 99.10% | 880/889 | 491/492 | 1 / 0 / 0 | 0.829 | 3.51% / 22.22% | 2796.7 / 3257.0 |

## Hybrid

Held-out engagement bootstrap 95% interval for field F1 is 99.76%–100.00% and for monetary recall is 100.00%–100.00%.

| Slice | Correct docs | Class acc / macro F1 | Field P / R / F1 | Exact / populated | Money exact | Missing / wrong / unflagged money | IoU | Review P / R | ms |
|---|---|---|---|---|---|---|---|---|---|
| development | 122/126 | 100.00% / 100.00% | 100.00% / 99.73% / 99.87% | 1497/1501 | 700/700 | 0 / 0 / 0 | 0.8 | 9.09% / 100.00% | 4.7 / 7170.0 |
| heldout | 115/118 | 100.00% / 100.00% | 100.00% / 99.79% / 99.89% | 1402/1405 | 660/660 | 0 / 0 / 0 | 0.812 | 12.00% / 100.00% | 3.8 / 3176.6 |
| native | 110/110 | 100.00% / 100.00% | 100.00% / 100.00% / 100.00% | 1296/1296 | 603/603 | 0 / 0 / 0 | 0.834 | — / — | 3.8 / 5.4 |
| scan | 5/8 | 100.00% / 100.00% | 100.00% / 97.25% / 98.60% | 106/109 | 57/57 | 0 / 0 / 0 | 0.541 | 12.00% / 100.00% | 3282.7 / 3680.4 |
| unseen | 64/67 | 100.00% / 100.00% | 100.00% / 99.61% / 99.80% | 765/768 | 355/355 | 0 / 0 / 0 | 0.813 | 15.79% / 100.00% | 4.0 / 3176.6 |
| 1099-INT | 57/58 | 100.00% / 100.00% | 100.00% / 99.81% / 99.90% | 515/516 | 168/168 | 0 / 0 / 0 | 0.827 | 12.50% / 100.00% | 3.4 / 227.7 |
| W-2 | 58/60 | 100.00% / 100.00% | 100.00% / 99.78% / 99.89% | 887/889 | 492/492 | 0 / 0 / 0 | 0.803 | 11.76% / 100.00% | 4.5 / 3283.0 |

## Evidence and review

Across 35 engagements, 68 of 82 expected wage and interest contributions matched (100% precision, 82.93% recall). All 68 included amounts traced to the correct field, document hash and source region. No incorrect automatic inclusion was observed. 36 pending asset-level entries include repeated representations. 50/64 populated subtotals matched exactly with complete support. Six empty references had no spurious total.

Exact duplicate pairs 5/5 and near pairs 8/8 had no false positives. Near matches remain review candidates. All three corrected pairs selected the replacement. Rule counts below use engagements.

| Rule | Hits / predicted / expected |
|---|---|
| X06 | 3 / 3 / 3 |
| X07 | 5 / 5 / 5 |
| X08 | 3 / 3 / 3 |
| X09 | 3 / 11 / 3 |
| X10 | 4 / 4 / 4 |
| X11 | 3 / 3 / 3 |

Independent identity confirmation, missing-statement recall, injected extraction or reanalysis mistakes and draft comparisons are unavailable for this corpus. X07 counts reflect observed identifier conflicts only.

## Local Copilot

Raw intent 21/46, routed intent 29/46, required tool path 31/46. Strict completion 26/46 plus 5/5 denied requests, or 31/51 overall. Appropriate abstention 11/22. HTTP median 570 ms, P95 1,296 ms for allowed calls. Historical tuned development completion was 52/52 on different cases.

226/226 citations matched the scoped records. 31/33 requested source-field pairs were found. No unsupported comparison cell among 83 displayed numeric cells. These checks cannot establish relevance or free-text truth.

On seven answerable dollar prompts the exact single-dollar baseline scored 1/7 unaided and 0/7 with the scoped ledger. Copilot supplied 7/7 exact target cells. Across all twelve numeric prompts the respective counts were 1, 0 and 7. All five other target cells were suppressed because an expected bank statement was missing. These were partial subtotals, not final amounts. A lucky zero counts as a direct match. The models sometimes returned prose, cents or incorrect scales. No discretionary rescoring.
