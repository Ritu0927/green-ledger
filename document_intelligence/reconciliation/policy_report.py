import json
import random
from collections import Counter, defaultdict

from ..hybrid import read
from ..ocr_score import ROOT, score
from .audit import OUT, audit
from .review_policy import classify


def metrics(rows):
    c = Counter()
    docs = defaultdict(list)
    tasks = set()
    clients = set()
    reasons = Counter()
    for f in rows:
        bad = f["bad"]
        flag = f["flag"]
        docs[f["token"]].append(f)
        clients.add(f["client"])
        c[["tn", "fp", "fn", "tp"][2 * bad + flag]] += 1
        if flag:
            tasks.add((f["token"], f["group"]))
        if bad and f["kind"] == "money":
            key = "wrong" if f["attempt"] else "missing"
            c[key] += 1
            c["missed_" + key] += not flag
        if flag and not bad:
            c["correct" if f["expected"] else "empty"] += 1
            reasons.update(f["reasons"])
    for key, items in docs.items():
        bad = any(i["bad"] for i in items)
        flag = any(i["flag"] or i["document"] for i in items)
        c["doc_" + ["tn", "fp", "fn", "tp"][2 * bad + flag]] += 1
        if flag and not any(i["flag"] for i in items):
            tasks.add((key, "document"))
    p, q, z, t = c["tp"], c["fp"], c["fn"], c["tn"]

    def div(x, y):
        return round(x / y, 6) if y else None

    return dict(
        counts={
            k: c[k]
            for k in "tp fp fn tn doc_tp doc_fp doc_fn doc_tn correct empty missing wrong missed_missing missed_wrong".split()
        },
        slots=len(rows),
        flags=p + q,
        documents=len(docs),
        review=c["doc_tp"] + c["doc_fp"],
        tasks=len(tasks),
        tasks_per_client=div(len(tasks), len(clients)),
        precision=div(p, p + q),
        recall=div(p, p + z),
        f1=div(2 * p, 2 * p + q + z),
        fpr=div(q, q + t),
        fnr=div(z, z + p),
        coverage=div(t + z, len(rows)),
        risk=div(z, z + t),
        fp_reasons=reasons,
    )


def bootstrap(rows, base):
    def byclient(group):
        d = defaultdict(set)
        for f in group:
            if f["flag"] or f["document"]:
                d[f["client"]].add(f["token"])
        return d

    a, b = byclient(base), byclient(rows)
    rng = random.Random(7)
    keys = sorted({r["client"] for r in base})
    samples = []
    for _ in range(1000):
        ids = rng.choices(keys, k=len(keys))
        den = sum(len(a[i]) for i in ids)
        if den:
            samples.append(1 - sum(len(b[i]) for i in ids) / den)
    samples.sort()
    return [samples[int(len(samples) * i)] for i in (0.025, 0.975)]


def compare(part):
    audit(part)
    path = ROOT / "raw" / part / "hybrid.jsonl"
    pred = read(path)
    policies = {p: {t: classify(r, p) for t, r in pred.items()} for p in "ABC"}
    docs = score(path, part)
    out = {}
    for policy, cut in [("A", 2), ("B", 2), ("C", 2), ("C", 1), ("C", 3)]:
        rows = []
        for d in docs:
            t = d["token"]
            r = pred[t]
            for f in d["rows"]:
                level = policies[policy][t].get((f["name"], f["index"]), 0)
                if policy == "A":
                    assert bool(level) == f["review"]
                rows.append(
                    dict(
                        token=t,
                        client=d["client"],
                        bad=f["error_flag"],
                        flag=level >= cut,
                        document=d["review"]
                        if policy == "A"
                        else bool(r["conflicting"] or not r["observations"]),
                        kind=f["kind"],
                        group="finance"
                        if f["kind"] == "money"
                        else "identity"
                        if f["kind"] == "identifier"
                        or f["name"] in ("recipient", "issuer_name")
                        else "structure",
                        attempt=f["attempt"],
                        expected=f["expected"],
                        reasons=f["observation"].get("validation_flags", [])
                        or ["absent label"],
                        form=d["kind"],
                        optional=f["optional"],
                        method=d["method"],
                    )
                )
        if policy == "A":
            base = rows
        m = metrics(rows)
        m["reduction_ci"] = bootstrap(rows, base)
        for key in ["form", "kind", "optional", "method"]:
            m[key] = {
                str(k): metrics([r for r in rows if r[key] == k])
                for k in sorted({r[key] for r in rows})
            }
        out[policy + str(cut)] = m
        print(part, policy, cut, m["counts"], m["tasks"], m["precision"], m["review"])
    return out


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    reports = {part: compare(part) for part in ["original", "dev"]}
    (OUT / "policy.json").write_text(json.dumps(reports, indent=1))
