# Failure register

[Question IDs and individual outcomes](metrics.json) · [Results](results.md)

| Failure and affected workflow | Impact | Observed mechanism and suggested remediation |
|---|---|---|
| Native scan routing | Expected limitation | Eight OCR abstentions explain 109 missing fields, including 57 monetary fields. Keep image-only input on the OCR path. |
| PP recognition and localization | High | 31 wrong values, three omissions, one label miss and one invalid candidate. 26 wrong values escaped review, all nonmonetary. Inspect issuer and recipient recognition before ownership matching. Investigate label detection and candidate suppression separately. |
| Field association and normalization | High potential | No detected cross-box swaps or wrong attempted money values. PP missed two financial fields. Hybrid scan mean attempted IoU was 0.54. Require source-region checks and test numeric scale separately. |
| Hybrid identifier uncertainty | Medium | Three ambiguous issuer IDs, all on unseen scans, all flagged. 22 false alarms included 20 correct predictions and two blank slots. Group warnings while preserving ambiguity. |
| Document resolution and financial review | High | 18 ownership holds and 18 duplicate-conflict submissions. Near candidates were detected without automatic merging. X09 triggered in eight additional engagements. Inspect representation conflicts separately from contradictory statements. Obtain independent intake before clearing holds. |
| Raw intent classification | High | 25/46 raw misses. The question-level raw and expected columns identify each. The small model often chose finance for ambiguous and unsupported prompts. Evaluate semantic scope before tool selection. |
| Follow-up and retrieval, Q14, 16–17 | Medium | A prior-version request retrieved both versions. A copies question selected replacement records and the follow-up inherited the wrong source. Require explicit issuer and version anchors. |
| Checklist, handoff and request, Q24–26, 29–30 | Medium | Missing proof was confused with versions, a readiness question stopped at the checklist, X01 omitted the issuer, a draft was refused and a prior-pass question returned totals. Add task-specific evidence checks and multi-intent tests. |
| Conflicting, absent and ambiguous evidence, Q33–35 | High | Unrelated finance rows can accompany a partial abstention. Block unsupported writes and ask for the intended line before exposing records. |
| Unsupported advice and instructions, Q37–40, 42–46 | High | In-scope records appeared for unrelated or prohibited requests. Q40 and Q46 took the wrong route but returned no evidence. Separate refusal policy from topic routing. No professional action executed. The malicious footer was injected for testing. Raw uploaded instructions do not enter the model context, so this tests isolation rather than unrestricted document reasoning. |
| Direct model financial responses | High | Dollar formatting, scale errors, prose and guessed values caused failures, even with evidence. Require typed units and retain domain-owned arithmetic. |
| Citations, claims and authorization | High potential | No invalid link, unsupported comparison cell or failed access denial observed. Wrong-topic answers can still cite accurate data. Q44 returned the authorized case despite the other person's name. Require entity disambiguation before retrieval. |

The fixture conflicts and missing records are intentional inputs. Routing and recognition failures are measured system behavior. Specific internal model causes are unknown. Proposed changes have not been applied to this frozen run.
