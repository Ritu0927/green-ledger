"""Offline scorer. Input runs are closed and hash checked before any reference joins."""

from pathlib import Path
import json, hashlib, mmap, math, statistics as st, random
from collections import Counter, defaultdict
from .evaluation import classification, detection, iou
from .native.contracts import Result
from .native.specs import OPTIONAL
from .models import Asset
from .generate import dump


def saved(directory):
    meta = json.loads((directory / "run.json").read_text())
    raw = (directory / "predictions.jsonl").read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta["prediction_hash"]:
        raise ValueError("changed predictions")
    rows = {}
    for line in raw.splitlines():
        row = json.loads(line)
        if row["token"] in rows:
            raise ValueError("duplicate token")
        result = Result.model_validate(row["result"])
        if (result.provider_name, result.provider_version) != (
            meta["provider"],
            meta["version"],
        ):
            raise ValueError("provider")
        rows[row["token"]] = row
    if len(rows) != meta["files"]:
        raise ValueError("incomplete")
    return meta, rows


def select(path, ids):
    # v1 has a shared JSONL container. Locate only requested asset keys.
    with (
        path.open("rb") as fp,
        mmap.mmap(fp.fileno(), 0, access=mmap.ACCESS_READ) as index,
    ):
        for key in ids:
            pos = index.find(b'"asset_id":"' + key.encode() + b'"')
            if pos < 0:
                raise KeyError(key)
            start = index.rfind(b"\n", 0, pos) + 1
            end = index.find(b"\n", pos)
            a = Asset.model_validate_json(
                index[start : end if end >= 0 else len(index)]
            )
            if a.asset_id != key:
                raise ValueError("key mismatch")
            yield a.model_dump(mode="json")


def load_truth(part, keys):
    if part == "sample":
        assets = json.loads(
            Path("docs/document-intelligence/sample/annotations.json").read_text()
        )
    else:
        if part not in ("dev", "train", "avery"):
            raise ValueError("Restricted partition")
        root = Path("data/synthetic") / ("avery" if part == "avery" else "v1")
        allowed = json.loads(
            (
                root / "splits" / ("demo.json" if part == "avery" else part + ".json")
            ).read_text()
        )
        if sorted(keys) != sorted(allowed):
            raise ValueError("split mismatch")
        assets = select(root / "annotations/assets.jsonl", keys)
    return {a["asset_id"]: a for a in assets}


def ratio(n, d):
    return n / d if d else None


def align(asset, result):
    pred = {}
    for o in result["observations"]:
        key = o["canonical_field_name"], o["occurrence"]
        if key in pred:
            raise ValueError("duplicate prediction")
        pred[key] = o
    truth = {(f["canonical_field_name"], f["occurrence"]): f for f in asset["fields"]}
    rows = []
    form = asset["document_type"]
    for name, idx in dict.fromkeys([*truth, *pred]):
        f = truth.get((name, idx), {})
        o = pred.get((name, idx), {})
        v = f.get("normalized_value")
        guess = o.get("normalized_value")
        expected = v is not None
        attempt = guess is not None
        correct = (
            attempt
            and type(v) == type(guess)
            and guess == v
            and result["predicted_document_type"] == form
        )
        target = f.get("bounding_box")
        box = o.get("bounding_box")
        located = (
            attempt and box is not None and o.get("page_number") == f.get("page_number")
        )
        overlap = iou(target, box) if expected and located else 0
        other = next(
            (
                field["canonical_field_name"]
                for field in truth.values()
                if attempt
                and box
                and field["normalized_value"] == guess
                and field["canonical_field_name"] != name
                and iou(field["bounding_box"], box) >= 0.5
            ),
            None,
        )
        status = o.get("extraction_status", "MISSING")
        if result["predicted_document_type"] != form and expected:
            error = "classification"
        elif status == "AMBIGUOUS":
            error = "ambiguous"
        elif not expected and attempt:
            error = "optional hallucination"
        elif status == "INVALID":
            error = "invalid candidate"
        elif expected and not o.get("detected_label"):
            error = "missing label"
        elif expected and not attempt:
            error = "missing prediction"
        elif other:
            error = "wrong association"
        elif attempt and not correct:
            error = "wrong value"
        elif correct and overlap < 0.5:
            error = "localization"
        elif not expected:
            error = "blank"
        else:
            error = "correct"
        kind = (
            "identifier"
            if name in ("issuer_id", "recipient_id", "account")
            else "money"
            if f.get("data_type", o.get("data_type")) == "cents"
            else "text"
        )
        rows.append(
            dict(
                name=name,
                index=idx,
                expected=expected,
                attempt=attempt,
                correct=correct,
                kind=kind,
                optional=name in OPTIONAL[form],
                iou=overlap,
                other=other,
                located=bool(located),
                error=error,
                value=v,
                display=f.get("raw_display_value"),
                target=target,
                observation=o,
            )
        )
    return rows


def field_metrics(rows):
    expected = [r for r in rows if r["expected"]]
    n = len(expected)
    m = sum(r["attempt"] for r in rows)
    tp = sum(r["correct"] for r in rows)
    hits = sum(r["attempt"] for r in expected)
    overlaps = [r["iou"] for r in expected]
    evidence = sum(r["located"] for r in rows)
    linked = sum(r["correct"] and r["iou"] >= 0.5 for r in rows)
    return dict(
        expected=n,
        attempts=m,
        correct=tp,
        precision=ratio(tp, m),
        recall=ratio(tp, n),
        f1=ratio(2 * tp, m + n),
        coverage=ratio(hits, n),
        missing=n - hits,
        incorrect=m - tp,
        misassociated=sum(bool(r["other"]) for r in rows),
        mean_iou=ratio(sum(overlaps), n),
        median_iou=st.median(overlaps) if n else None,
        localized=sum(v >= 0.5 for v in overlaps),
        evidence=evidence,
        grounded=linked,
        blank=sum(not r["expected"] for r in rows),
        flags=sum(bool(r["observation"].get("review_required")) for r in rows),
    )


def group_metrics(docs, subset=None):
    allrows = [r for d in docs for r in d["rows"] if subset is None or subset(r)]
    return field_metrics(allrows)


def stats(records, meta):
    native = [d for d in records if not d["scan"]]
    times = sorted(d["ms"] for d in records)
    expected = {d["token"]: d["type"] for d in native}
    guesses = {d["token"]: d["predicted"] for d in native}
    labels = sorted(set(expected.values()))
    result = dict(
        run=meta,
        counts=dict(Counter(d["status"] for d in records)),
        native=len(native),
        total=len(records),
        routing_correct=sum(
            (
                d["status"] == "OCR_REQUIRED"
                if d["scan"]
                else d["status"] == "READY_NATIVE"
            )
            for d in records
        ),
        abstain=sum(d["predicted"] not in ("W-2", "1099-INT") for d in records),
        confusion={
            k: dict(Counter(d["predicted"] for d in records if d["type"] == k))
            for k in labels
        },
        classification=classification(expected, guesses),
        classes={
            k: detection(
                [t for t, v in expected.items() if v == k],
                [t for t, v in guesses.items() if v == k],
            )
            for k in labels
        },
        class_correct=sum(guesses[t] == v for t, v in expected.items()),
        latency=dict(
            mean=st.mean(times),
            median=st.median(times),
            p95=times[math.ceil(0.95 * len(times)) - 1],
            throughput=len(records) / meta["seconds"],
            peak_rss=max(d["rss"] for d in records),
        ),
        errors=dict(Counter(r["error"] for d in native for r in d["rows"])),
    )
    groups = {
        "all": native,
        "end_to_end": records,
        "corrected": [d for d in native if d["corrected"]],
        "duplicates": [d for d in native if d["duplicate"]],
        "deduplicated": list({d["hash"]: d for d in native}.values()),
    }
    for key in ["type", "layout"]:
        for val in sorted(set(d[key] for d in native)):
            groups[val] = [d for d in native if d[key] == val]
    result["groups"] = {}
    for key, docs in groups.items():
        m = group_metrics(docs)
        for name, check in [
            ("required", lambda r: not r["optional"]),
            ("critical", lambda r: r["kind"] == "money" and not r["optional"]),
        ]:
            m[name] = sum(
                all(r["correct"] for r in d["rows"] if r["expected"] and check(r))
                for d in docs
            )
        m.update(docs=len(docs), review=sum(d["review"] for d in docs))
        result["groups"][key] = m
    for key in ["text", "money", "identifier", "optional"]:
        result["groups"][key] = group_metrics(
            native, lambda r: r["optional"] if key == "optional" else r["kind"] == key
        )
    result["fields"] = {
        key: group_metrics(native, lambda r: r["name"] == key)
        for key in sorted({r["name"] for d in native for r in d["rows"]})
    }
    result["selective"] = {}
    for threshold in [0, 3, 3.5, 4]:
        chosen = [
            r
            for d in native
            for r in d["rows"]
            if r["attempt"] and r["observation"]["candidate_score"] >= threshold
        ]
        result["selective"][threshold] = [
            len(chosen),
            sum(r["correct"] for r in chosen),
        ]
    return result


def evaluate(root, part, run, out):
    meta, rows = saved(run)
    key = json.loads((root / "private_key.json").read_text())
    if set(rows) != set(key):
        raise ValueError("incomplete inputs")
    assets = load_truth(part, key.values())
    records = []
    for token, row in rows.items():
        r = row["result"]
        a = assets[key[token]]
        if a["file_hash"] != r["document_content_hash"]:
            raise ValueError("input changed")
        records.append(
            dict(
                token=token,
                hash=a["file_hash"],
                type=a["document_type"],
                layout=a["template_id"],
                client=a["engagement_id"],
                scan=bool(a["transformation"]),
                duplicate=bool(a["duplicate_of_document_id"]),
                corrected=bool(a["supersedes_document_version_id"]),
                issuer=a["issuer_name"],
                status=r["processing_status"],
                predicted=r["predicted_document_type"],
                review=r["review_required"],
                rows=align(a, r),
                ms=row["ms"],
                rss=row["peak_rss"],
            )
        )
    meta.update(part=part, dataset="v1")
    out.mkdir(parents=True, exist_ok=False)
    dump(out / "details.json", records)
    dump(out / "metrics.json", stats(records, meta))


def compare(a, b, out):
    docs = [json.loads((p / "details.json").read_text()) for p in (a, b)]
    if sorted((d["token"], d["hash"]) for d in docs[0]) != sorted(
        (d["token"], d["hash"]) for d in docs[1]
    ):
        raise ValueError("unpaired inputs")
    groups = []
    for records in docs:
        g = defaultdict(list)
        for d in records:
            if not d["scan"]:
                g[d["client"]].extend(d["rows"])
        groups.append({k: field_metrics(v) for k, v in g.items()})
    rng = random.Random(17)
    clients = sorted(groups[0])
    values = []
    for _ in range(2000):
        sample = rng.choices(clients, k=len(clients))
        pair = []
        for g in groups:
            n = sum(g[c]["expected"] + g[c]["attempts"] for c in sample)
            pair.append(2 * sum(g[c]["correct"] for c in sample) / n)
        values.append(pair[1] - pair[0])
    values.sort()
    dump(
        out,
        dict(
            households=len(clients),
            resamples=len(values),
            f1_delta_95=[values[49], values[1949]],
            providers=[json.loads((x / "metrics.json").read_text()) for x in (a, b)],
        ),
    )
