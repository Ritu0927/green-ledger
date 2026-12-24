"""Native-first policy, usable live or against saved blind provider streams."""

import hashlib
import json
import time
import uuid
from copy import deepcopy
from pathlib import Path

from .native.specs import OPTIONAL, RULES
from .ocr_predict import predict
from .ocr_run import run as recognize
from .run_native import run as native_run


def read(path):
    rows = {}
    with path.open() as f:
        for line in f:
            r = json.loads(line)
            if r["token"] in rows:
                raise ValueError("duplicate input")
            rows[r["token"]] = r
    return rows


def native_rows(directory):
    path = directory / "predictions.jsonl"
    if (
        hashlib.sha256(path.read_bytes()).hexdigest()
        != json.loads((directory / "run.json").read_text())["prediction_hash"]
    ):
        raise ValueError("native hash")
    return {
        token: dict(
            x["result"],
            ms=x["ms"],
            rss=x["peak_rss"],
            token=token,
            calls=0,
            warnings=[],
            history=["Layout 1.1"],
        )
        for token, x in read(path).items()
    }


def route(n):
    status = n["processing_status"]
    if status in ("OCR_REQUIRED", "MIXED_CONTENT"):
        return status
    if status in ("PROCESSING_ERROR", "INVALID_PDF", "ENCRYPTED_PDF"):
        return None
    if any(
        p["images"] or (p["native"] and (p["quality"] < 0.95 or p["density"] < 0.15))
        for p in n["pages"]
    ):
        return "weak native layer"
    if status == "READY_NATIVE":
        form = n["predicted_document_type"]
        present = {
            o["canonical_field_name"]
            for o in n["observations"]
            if o["normalized_value"] is not None
        }
        if any(k not in present and k not in OPTIONAL[form] for k, *_ in RULES[form]):
            return "missing required field"
    return None


def retry(row):
    return (
        row["predicted_document_type"] not in RULES
        or any("unassigned" in w for w in row["warnings"])
        or any(
            o["review_required"] and o["extraction_status"] != "EMPTY"
            for o in row["observations"]
        )
    )


def merge(n, primary=None, secondary=None):
    start = time.perf_counter()
    reason = route(n)
    parts = [n]
    if reason and primary:
        parts.append(primary)
        if secondary and retry(primary):
            parts.append(secondary)
    if len({p["document_content_hash"] for p in parts}) != 1:
        raise ValueError("different input bytes")
    usable = [p for p in parts if p["predicted_document_type"] in RULES]
    result = deepcopy((usable or parts[-1:])[0])
    result.pop("pages", None)
    result.update(
        provider_name="hybrid",
        provider_version="1.0",
        history=n["history"]
        + [reason or "native terminal"]
        + [p["history"][0] for p in parts[1:]],
        calls=len(parts) - 1,
        rss=max(p["rss"] for p in parts),
        warnings=[w for p in parts for w in p["warnings"]],
        review_required=any(p["review_required"] for p in usable)
        or not usable
        or bool(reason and not primary)
        or reason == "MIXED_CONTENT",
    )
    result["evidence_runs"] = [
        dict(
            provider=p["provider_name"],
            run=p["extraction_run_id"],
            observations=p["observations"],
            status=p["processing_status"],
        )
        for p in parts
    ]
    if len({p["predicted_document_type"] for p in usable}) > 1:
        result.update(
            predicted_document_type="Ambiguous",
            observations=[],
            review_required=True,
            processing_status="INSUFFICIENT_EVIDENCE",
        )
        result["warnings"].append("form conflict")
    elif len(usable) > 1:
        groups = {}
        for p in usable:
            for o in p["observations"]:
                groups.setdefault(
                    (o["canonical_field_name"], o["occurrence"]), []
                ).append(o)
        result["observations"] = []
        for group in groups.values():
            valid = [o for o in group if o["normalized_value"] is not None]
            chosen = deepcopy((valid or group)[0])
            conflict = len({o["normalized_value"] for o in valid}) > 1
            if conflict or (valid and len(valid) < len(usable)):
                msg = "conflicting values" if conflict else "single reading only"
                chosen.update(
                    review_required=True,
                    extraction_status="AMBIGUOUS" if conflict else "NEEDS_REVIEW",
                    review_reason=msg,
                    validation_flags=chosen["validation_flags"] + [msg],
                )
                if conflict:
                    chosen["normalized_value"] = None
                result["review_required"] = True
            result["observations"].append(chosen)
    result["extraction_run_id"] = uuid.uuid4().hex
    result["ms"] = sum(p["ms"] for p in parts) + (time.perf_counter() - start) * 1000
    return result


def save(path, rows):
    with path.open("x") as fp:
        for row in rows:
            fp.write(json.dumps(row) + "\n")


def replay(directory, native):
    ns = native_rows(native)
    save(directory / "layout.jsonl", ns.values())
    base = read(directory / "onnx-none/fields-2.jsonl")
    adjusted = (
        read(directory / "onnx-deskew/fields-2.jsonl")
        if (directory / "onnx-deskew").exists()
        else {}
    )
    first = read(directory / "tess-basic/fields-2.jsonl")
    if (
        base.keys() != first.keys()
        or base.keys() != ns.keys()
        or adjusted.keys() - base.keys()
    ):
        raise ValueError("input mismatch")
    second = base | adjusted
    save(directory / "gated.jsonl", second.values())
    save(
        directory / "hybrid.jsonl",
        (merge(n, first[t], second[t]) for t, n in ns.items()),
    )


def live(source, out):
    native_run(source, out / "layout", "layout-column")
    n = next(iter(native_rows(out / "layout").values()))

    def infer(engine, profile):
        recognize(source, out / engine, engine, profile=profile)
        r = next(iter(read(predict(out / engine, 2)).values()))
        r["token"] = n["token"]
        return r

    primary = secondary = None
    if route(n):
        primary = infer("tess", "basic")
        if retry(primary):
            from .ocr_predict import read_raw

            raw = read_raw(out / "tess")[1]["single"]
            skew = any(abs(p["quality"]["skew"]) > 0.25 for p in raw["pages"])
            try:
                secondary = infer("onnx", "deskew" if skew else "none")
            except RuntimeError:
                primary["warnings"].append("second provider unavailable")
                primary["review_required"] = True
    save(out / "hybrid.jsonl", [merge(n, primary, secondary)])


if __name__ == "__main__":
    import sys

    if sys.argv[1] == "replay":
        replay(*map(Path, sys.argv[2:]))
    else:
        live(*map(Path, sys.argv[1:]))
