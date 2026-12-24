"""Materialize evaluator-only annotations and the independent scenario comparison."""

import hashlib
import json
from collections import Counter

from .benchmark import align
from .hybrid import merge, native_rows, read
from .ocr_score import references
from .stress import BASE, ROOT


def audit(root=ROOT):
    all_sources = set()
    clients = set()
    for part in ["train", "dev", "sample", "avery"]:
        folder = root / part
        variants = json.loads((folder / "private.json").read_text())
        assets = dict(references(part, variants, root))
        engagements = {a["engagement_id"] for a in assets.values()}
        sources = {v["source_hash"] for v in variants.values()}
        if part in ("train", "dev"):
            if clients & engagements or all_sources & sources:
                raise ValueError("split overlap")
            clients.update(engagements)
            all_sources.update(sources)
            if any(
                n != 10
                for n in Counter(v["source_hash"] for v in variants.values()).values()
            ):
                raise ValueError("unpaired")
        for t, a in assets.items():
            if (
                hashlib.sha256(
                    (folder / "inbox" / (t + ".pdf")).read_bytes()
                ).hexdigest()
                != a["file_hash"]
            ):
                raise ValueError("file hash")
        with (folder / "reference.jsonl").open("x") as fp:
            for token, a in assets.items():
                fp.write(
                    json.dumps(
                        dict(
                            token=token,
                            source_version=a["document_version_id"],
                            document_type=a["document_type"],
                            sha256=a["file_hash"],
                            fields=a["fields"],
                        )
                    )
                    + "\n"
                )
        print(
            part,
            len(sources),
            len(engagements),
            len(assets),
            sum(len(a["fields"]) for a in assets.values()),
        )
    native = native_rows(BASE / "avery/layout-column")
    scanned = read(root / "raw/avery/hybrid.jsonl")
    results = []
    for token, a in assets.items():
        source = variants[token]["source"]
        for method, row in [
            (a["transformation"]["method"], scanned[token]),
            ("native", merge(native[source])),
        ]:
            if method == "native" and a["transformation"]["method"] != "scan":
                continue
            if method == "native" and row["calls"]:
                raise ValueError("unexpected OCR")
            if row["document_content_hash"] != (
                variants[token]["source_hash"] if method == "native" else a["file_hash"]
            ):
                raise ValueError("Avery mismatch")
            exact = [f for f in align(a, row) if f["name"] in ("wages", "interest")]
            if len(exact) != 1:
                raise ValueError("scenario target")
            f = exact[0]
            o = f["observation"]
            results.append(
                dict(
                    source=source,
                    method=method,
                    issuer=a["issuer_name"],
                    field=f["name"],
                    expected=f["value"],
                    observed=o.get("normalized_value"),
                    box=o.get("bounding_box"),
                    review=o.get("review_required"),
                    reason=o.get("review_reason"),
                    document_review=row["review_required"],
                    history=row["history"],
                )
            )
    with (root / "avery/comparison.json").open("x") as fp:
        json.dump(results, fp, indent=2)


if __name__ == "__main__":
    audit()
