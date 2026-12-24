"""Offline scoring. No reference material enters prediction."""

import json
import statistics as st
from pathlib import Path

from .benchmark import align, field_metrics, select
from .evaluation import classification
from .render import rotated
from .stress import BASE, ROOT


def references(part, tokens, root=ROOT):
    if part not in ["original", "dev", "train", "avery", "sample"]:
        raise ValueError("restricted")
    src = "dev" if part == "original" else part
    key = json.loads((BASE / src / "private_key.json").read_text())
    variants = (
        None
        if part == "original"
        else json.loads((root / part / "private.json").read_text())
    )
    ids = {t: key[variants[t]["source"] if variants else t] for t in tokens}
    if part == "sample":
        assets = json.loads(
            Path("docs/document-intelligence/sample/annotations.json").read_text()
        )
    else:
        corpus = Path("data/synthetic") / ("avery" if part == "avery" else "v1")
        allowed = set(
            json.loads(
                (
                    corpus
                    / "splits"
                    / ("demo.json" if part == "avery" else src + ".json")
                ).read_text()
            )
        )
        if not set(ids.values()) <= allowed:
            raise ValueError("unapproved sources")
        assets = select(corpus / "annotations/assets.jsonl", set(ids.values()))
    assets = {a["asset_id"]: a for a in assets}
    for token, source in ids.items():
        a = assets[source].copy()
        if variants:
            v = variants[token]
            if v["part"] != part or v["source_hash"] != a["file_hash"]:
                raise ValueError("source mismatch")
            a["transformation"] = v["transform"]
            a["file_hash"] = v["sha256"]
            a["fields"] = [
                dict(
                    f, bounding_box=rotated(f["bounding_box"], v["transform"]["angle"])
                )
                for f in a["fields"]
            ]
            if any(
                not (0 <= x < u <= 612 and 0 <= y < b <= 792)
                for x, y, u, b in [f["bounding_box"] for f in a["fields"]]
            ):
                raise ValueError("coordinate range")
        yield token, a


def score(path, part, root=ROOT):
    from .hybrid import read

    predictions = read(path)
    if not predictions:
        raise ValueError("no predictions")
    records = []
    for token, a in references(part, predictions, root):
        r = predictions[token]
        if a["file_hash"] != r["document_content_hash"]:
            raise ValueError("content hash")
        rows = align(a, r)
        for f in rows:
            o = f["observation"]
            f["error_flag"] = (f["expected"] or f["attempt"]) and not f["correct"]
            f["review"] = o.get("review_required", False)
            if not o and (
                r["predicted_document_type"] != a["document_type"]
                or "absent label " + f["name"] in r.get("warnings", [])
            ):
                f["review"] = r["review_required"]
        t = a["transformation"] or {}
        records.append(
            dict(
                token=token,
                source=a["document_version_id"],
                client=a["engagement_id"],
                kind=a["document_type"],
                method=t.get("method", "native"),
                resolution=t.get("dpi", "native"),
                pred=r["predicted_document_type"],
                review=r["review_required"],
                ms=r["ms"],
                calls=r["calls"],
                rss=r["rss"],
                status=r["processing_status"],
                rows=rows,
            )
        )
    return records


def measure(records):
    rows = [f for d in records for f in d["rows"]]
    expected = {d["token"]: d["kind"] for d in records}
    pred = {d["token"]: d["pred"] for d in records}
    core = field_metrics(rows)
    return dict(
        files=len(records),
        sources=len(set(d["source"] for d in records)),
        **core,
        **classification(expected, pred),
        money=field_metrics([r for r in rows if r["kind"] == "money"]),
        review=sum(d["review"] for d in records),
        ms=st.mean(d["ms"] for d in records),
    )


if __name__ == "__main__":
    import sys

    for path in sys.argv[2:]:
        result = measure(score(Path(path), sys.argv[1]))
        print(
            path,
            [
                (k, round(result[k], 4))
                for k in [
                    "files",
                    "expected",
                    "attempts",
                    "correct",
                    "f1",
                    "accuracy",
                    "ms",
                ]
            ],
        )
