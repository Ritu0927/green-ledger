# Copilot revision 2

[Source freeze](validation/freeze.json) · [Development](validation/dev.json) · [Reserved prompts and key](validation/reserved.json) · [Scored outcomes](validation/scores.json)

The live UI posts questions to the separate v2 operation. Version 1 and its stored results remain available. Revision 2 uses the same local Qwen model, typed tools, decision services and bounded graph. One strong signal or a weak cue with model agreement meets the two-point routing threshold. This policy score is not a calibrated probability. Checks narrow sources by issuer, version, requested year and previous conversational focus.

Ten development prompts yielded 9/10 before the final vocabulary adjustment. The revised sources were then frozen. A fresh test tenant used the six familiar synthetic PDFs, an independently entered $1,580 interest draft and real processing. This was a question holdout, not a new document distribution. Leading + denotes a follow-up. No held-out extraction PDF was reprocessed.

| Check | Result |
|---|---:|
| Raw model intent | 15/32 |
| Routed intent | 26/32 |
| Exact requested numeric cell | 4/6 |
| Expected no-evidence responses | 13/14 |
| Valid source references | 33/33 |
| Strict completion | 26/32 |

Pass requires the intended route, matching keyed text or exact requested cents or empty abstention, and valid returned citations. Each citation checks the document, field, value, page and box. This is a mechanical check. It does not grade nuanced relevance or require every possible source.

The model-assisted workflow abstained on payroll phrasing, withholding scope, two follow-ups and issue-register wording (2, 6, 9, 13, 18). It incorrectly retrieved interest records for an estimate request (26). No assumptions about improvement over the [earlier 51 cases](../evaluation/results.md) follow from different sets.

The original writer refused to overwrite the question key after all 32 responses had been saved. The original scorer replayed those records offline and rechecked the stored citations. No inference retries occurred. Timing was unavailable after recovery. The portable manifest uses repository-relative source names.
