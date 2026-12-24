"""Independent denominator check from stored predictions and permitted references."""

import json
from collections import Counter
from pathlib import Path

from ..hybrid import read
from ..ocr_score import ROOT, references

OUT = Path("data/reconciliation")


def audit(part):
    p = read(ROOT / "raw" / part / "hybrid.jsonl")
    counts = Counter()
    for token, a in references(part, p):
        r = p[token]
        assert r["document_content_hash"] == a["file_hash"]

        def slots(xs):
            m = {(x["canonical_field_name"], x["occurrence"]): x for x in xs}
            assert len(m) == len(xs)
            return m

        truth = slots(a["fields"])
        actual = slots(r["observations"])
        errors = 0
        for key in truth.keys() | actual.keys():
            o = actual.get(key, {})
            v = truth.get(key, {}).get("normalized_value")
            w = o.get("normalized_value")
            mismatch = r["predicted_document_type"] != a["document_type"]
            bad = (v != None or w != None) and (
                type(v) != type(w) or v != w or mismatch
            )
            flag = o.get("review_required", False) or (
                not o
                and r["review_required"]
                and (mismatch or "absent label " + key[0] in r["warnings"])
            )
            errors += bad
            counts[["tn", "fp", "fn", "tp"][2 * bad + flag]] += 1
            counts["missing"] += v is not None and w is None
            counts["blank_flags"] += flag and v is None and w is None
            counts["correct_flags"] += flag and not bad and v is not None
            counts["unsupported"] += o.get("extraction_status") == "UNSUPPORTED"
            counts["field_reasons"] += len(o.get("validation_flags", []))
        counts[
            "doc_" + ["tn", "fp", "fn", "tp"][2 * bool(errors) + r["review_required"]]
        ] += 1
        counts["document_warnings"] += len(r["warnings"])
        counts["repeat_doc_warnings"] += len(r["warnings"]) - len(set(r["warnings"]))
    checks = json.loads(
        Path("docs/document-intelligence/ocr-metrics.json").read_text()
    )["A" if part == "original" else "C"]["Hybrid"]["checks"]
    assert all(counts[k] == checks[k] for k in ["tp", "fp", "fn"])
    assert counts["tp"] / (counts["tp"] + counts["fp"]) == checks["precision"]
    return counts


if __name__ == "__main__":
    for p in ["original", "dev"]:
        print(p, audit(p))
