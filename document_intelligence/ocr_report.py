"""Evaluator only. No prediction code has access to this report or its joins."""

import json
import math
import random
import re
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

from rapidfuzz.distance import Levenshtein

from .benchmark import field_metrics, ratio
from .ocr_predict import read_raw
from .ocr_score import measure, score
from .stress import ROOT

RUNS = {
    "Layout": "layout.jsonl",
    "Tess": "tess-none/fields-1.jsonl",
    "Basic": "tess-basic/fields-1.jsonl",
    "Adaptive": "tess-adaptive/fields-1.jsonl",
    "PP": "onnx-none/fields-1.jsonl",
    "Tess v2": "tess-none/fields-2.jsonl",
    "Tess v3": "tess-none/fields-3.jsonl",
    "Basic v2": "tess-basic/fields-2.jsonl",
    "Adaptive v2": "tess-adaptive/fields-2.jsonl",
    "PP v2": "onnx-none/fields-2.jsonl",
    "PP gated": "gated.jsonl",
    "Hybrid": "hybrid.jsonl",
}


def transcription(rows):
    out = {}
    for name, convert in [
        ("cer", str),
        ("wer", str.split),
        ("numeric_cer", lambda s: re.sub("[^0-9.]", "", s)),
    ]:
        distance = total = 0
        for f in rows:
            if not f["expected"] or (name == "numeric_cer" and f["kind"] != "money"):
                continue
            x = convert(f["display"])
            y = convert(f["observation"].get("raw_value") or "")
            distance += Levenshtein.distance(x, y)
            total += len(x)
        out[name] = dict(edits=distance, total=total, rate=ratio(distance, total))
    return out


def safeguards(rows):
    errors = [r for r in rows if r["error_flag"]]
    flagged = [r for r in rows if r["review"]]
    hit = sum(r["review"] for r in errors)
    bad = [r for r in errors if r["attempt"] and not r["review"]]
    return dict(
        errors=len(errors),
        flags=len(flagged),
        slots=len(rows),
        tp=hit,
        fp=len(flagged) - hit,
        fn=len(errors) - hit,
        precision=ratio(hit, len(flagged)),
        recall=ratio(hit, len(errors)),
        miss_rate=ratio(len(errors) - hit, len(errors)),
        unflagged_wrong=len(bad),
        unflagged_money=sum(f["kind"] == "money" for f in bad),
        unnecessary=sum(f["correct"] for f in flagged),
    )


def confusions(rows):
    # Descriptive substitutions only. Do not repair values from reference strings.
    out = Counter()
    for f in rows:
        if not f["expected"]:
            continue
        x = f["display"]
        y = f["observation"].get("raw_value") or ""
        if not y:
            continue
        for op, i, j in Levenshtein.editops(x, y):
            if op == "replace" and {x[i], y[j]} in [
                {"0", "O"},
                {"1", "I"},
                {"5", "S"},
                {"8", "B"},
            ]:
                out[x[i] + " → " + y[j]] += 1
            if op != "insert" and x[i] in ".," and f["kind"] == "money":
                out["lost " + x[i]] += 1
        if f["kind"] == "money" and re.search(r"\d\s+\d", y):
            out["spaced digits"] += 1
    return out


def summarize(records):
    rows = [f for d in records for f in d["rows"]]
    times = [d["ms"] for d in records]

    def complete(d, money=False):
        return not any(
            r["error_flag"] for r in d["rows"] if not money or r["kind"] == "money"
        )

    amounts = [
        (f["value"], f["observation"]["normalized_value"])
        for f in rows
        if f["kind"] == "money" and f["expected"] and f["attempt"] and not f["correct"]
    ]
    return dict(
        **measure(records),
        substitutions=confusions(rows),
        **transcription(rows),
        checks=safeguards(rows),
        complete=sum(complete(d) for d in records),
        financial=sum(complete(d, True) for d in records),
        confusion=Counter(d["kind"] + " → " + d["pred"] for d in records),
        abstained=sum(d["pred"] not in ["W-2", "1099-INT"] for d in records),
        failed=sum(d["status"] == "PROCESSING_ERROR" for d in records),
        decimal_shifts=sum(
            x != y and (x in (10 * y, 100 * y) or y in (10 * x, 100 * x))
            for x, y in amounts
        ),
        error_types=Counter(f["error"] for f in rows if f["error_flag"]),
        median_ms=st.median(times),
        p95_ms=sorted(times)[math.ceil(0.95 * len(times)) - 1],
        throughput=1000 / st.mean(times),
        peak_mib=max(d["rss"] for d in records) / 1048576,
        invoked=sum(d["calls"] > 0 for d in records),
        calls=sum(d["calls"] for d in records),
        clients=len(set(d["client"] for d in records)),
    )


def details(records):
    m = summarize(records)
    for attr in ["kind", "method", "resolution", "quality"]:
        m[attr] = {
            str(v): summarize([d for d in records if d[attr] == v])
            for v in sorted({d[attr] for d in records}, key=str)
        }
    rows = [f for d in records for f in d["rows"]]
    for key in ["kind", "name"]:
        m["field_" + key] = {
            v: field_metrics([f for f in rows if f[key] == v])
            for v in sorted({f[key] for f in rows})
        }
    return m


def paired(a, b):
    """Delta in micro recall, resampling entire engagements in lockstep."""

    def totals(docs):
        groups = defaultdict(Counter)
        for d in docs:
            groups[d["client"]].update(
                hit=sum(r["correct"] for r in d["rows"]),
                n=sum(r["expected"] for r in d["rows"]),
            )
        return groups

    if {d["token"] for d in a} != {d["token"] for d in b}:
        raise ValueError("unpaired")
    x, y = totals(a), totals(b)
    rng = random.Random(606)
    samples = []
    for _ in range(1000):
        keys = rng.choices(sorted(x), k=len(x))
        samples.append(
            sum(y[k]["hit"] - x[k]["hit"] for k in keys) / sum(x[k]["n"] for k in keys)
        )
    v = sorted(samples)
    return [v[24], v[974]]


def evaluate(part):
    directory = ROOT / "raw" / part
    meta, raw = read_raw(directory / "tess-none")
    runs = {k: score(directory / path, part) for k, path in RUNS.items()}
    for group in runs.values():
        if {d["token"] for d in group} != raw.keys():
            raise ValueError("not matched")
        for d in group:
            q = raw[d["token"]]["pages"][0]["quality"]
            d["quality"] = (
                "skew"
                if abs(q["skew"]) > 0.25
                else "low contrast"
                if q["contrast"] < 34
                else "soft"
                if q["blur"] < 60
                else "other"
            )
    return runs


def table(runs):
    out = [
        "| Provider | Correct / attempts / populated | P | R | F1 | Cents exact | Full / money docs | Grounded | Review docs | Wrong money unflagged | Mean / p50 / p95 ms | Peak MiB |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for k, m in runs.items():
        money = m["money"]
        vals = [
            "—" if m[t] is None else f"{m[t]:.2%}"
            for t in ["precision", "recall", "f1"]
        ]
        out.append(
            f"| {k} | {m['correct']} / {m['attempts']} / {m['expected']} | {' | '.join(vals)} | {money['correct']}/{money['expected']} | {m['complete']} / {m['financial']} | {m['grounded']} | {m['review']} | {m['checks']['unflagged_money']} | {m['ms']:.1f} / {m['median_ms']:.1f} / {m['p95_ms']:.1f} | {m['peak_mib']:.1f} |"
        )
    return "\n".join(out)


def report(dest):
    dest.mkdir(parents=True, exist_ok=True)
    results = {}
    lines = [
        "# OCR development benchmark",
        "",
        "Exact normalized matches use the populated reference denominator for recall. Grounded requires exact value and IoU ≥ 0.5. Document counts use the group size. PP denotes the ONNX deployment of PP-OCRv5 mobile. [Methods and limitations](ocr-architecture.md) · [Full counts, strata and paired intervals](ocr-metrics.json).",
        "",
    ]
    for part in ["original", "dev"]:
        runs = evaluate(part)
        for name, subset in (
            [
                ("A · Original development", runs),
                (
                    "B · Scans within A",
                    {
                        k: [r for r in v if r["method"] != "native"]
                        for k, v in runs.items()
                    },
                ),
            ]
            if part == "original"
            else [("C · Stress development", runs)]
        ):
            metrics = {k: details(v) for k, v in subset.items()}
            for k, m in metrics.items():
                m["recall_delta_vs_tess_95"] = paired(subset["Tess"], subset[k])
            results[name[0]] = metrics
            first = metrics["Layout"]
            lines.extend(
                [
                    "## " + name,
                    "",
                    f"{first['files']} files across {first['clients']} engagements. OCR-only runs rasterize every input. Hybrid and gated rows replay selected stages.",
                    "",
                    table(metrics),
                    "",
                    "| Provider | Classification accuracy / macro F1 | Abstain | Field CER / WER / numeric CER | Flag TP / FP / FN | IoU mean / median | Located ≥ .5 | OCR docs / calls |",
                    "|---|---|---|---|---|---|---|---|",
                ]
            )
            for k, m in metrics.items():
                c = m["checks"]
                lines.append(
                    f"| {k} | {m['accuracy']:.2%} / {m['macro_f1']:.2%} | {m['abstained']} | {m['cer']['rate']:.2%} / {m['wer']['rate']:.2%} / {m['numeric_cer']['rate']:.2%} | {c['tp']} / {c['fp']} / {c['fn']} | {m['mean_iou']:.3f} / {m['median_iou']:.3f} | {m['localized']} | {m['invoked']} / {m['calls']} |"
                )
            lines.append("")
        from .hybrid import read

        image_info = read(ROOT / "raw" / part / "quality.jsonl")
        if set(image_info) != {d["token"] for d in runs["Layout"]}:
            raise ValueError("image audit mismatch")
        results["geometry_" + part] = Counter(
            str(row["pages"][0]) for row in image_info.values()
        )
        results["timing_" + part] = {}
        for file in sorted((ROOT / "raw" / part).glob("*/pixels.jsonl")):
            meta, raw = read_raw(file.parent)
            times = [r["ms"] for r in raw.values()]
            results["timing_" + part][file.parent.name] = dict(
                meta,
                first_ms=times[0],
                warm_mean_ms=st.mean(times[1:]) if len(times) > 1 else None,
            )
    lines += [
        "## Stress test by transformation",
        "",
        "Each cell counts exact fields per 30 paired inputs.",
        "",
        "| Transformation | Expected | Tess | Basic | Adaptive | PP | PP gated | Hybrid |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for method, g in results["C"]["Tess"]["method"].items():
        lines.append(
            "| "
            + " | ".join(
                [method, str(g["expected"])]
                + [
                    str(results["C"][k]["method"][method]["correct"])
                    for k in ("Tess", "Basic", "Adaptive", "PP", "PP gated", "Hybrid")
                ]
            )
            + " |"
        )
    lines += [
        "",
        "## Exact hybrid fields",
        "",
        "| Field | Original | Scans | Stress |",
        "|---|---|---|---|",
    ]
    for f in results["A"]["Hybrid"]["field_name"]:
        counts = [results[e]["Hybrid"]["field_name"].get(f, {}) for e in "ABC"]
        lines.append(
            "| "
            + f
            + " | "
            + " | ".join(
                str(c.get("correct", 0)) + "/" + str(c.get("expected", 0))
                for c in counts
            )
            + " |"
        )
    (dest / "ocr-development-benchmark.md").write_text("\n".join(lines) + "\n")
    (dest / "ocr-metrics.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1) + "\n"
    )


if __name__ == "__main__":
    import sys

    report(Path(sys.argv[1]))
