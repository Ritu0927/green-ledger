"""Only the evaluator opens reference material. No held-out enumeration."""

import json
import mmap
from collections import Counter, defaultdict

from ..hybrid import read
from ..native.contracts import Observation
from ..ocr_score import ROOT, references
from .adapters import Ledger, ingest
from .audit import OUT
from .finance import reconcile
from .lineage import graph
from .models import Engagement, ReturnEntry


def scenario(ids):
    with (
        open("data/synthetic/v1/scenarios/engagements.json", "rb") as fp,
        mmap.mmap(fp.fileno(), 0, access=mmap.ACCESS_READ) as mm,
    ):
        for key in ids:
            i = mm.find(f'"engagement_id": "{key}"'.encode())
            if i < 0:
                raise KeyError(key)
            start = mm.rfind(b"\n  {", 0, i)
            end = mm.find(b"\n  }", i)
            if min(start, end) < 0:
                raise ValueError("record boundary")
            e = json.loads(mm[start : end + 4])
            if e["split"] != "dev" or e["engagement_id"] != key:
                raise ValueError("invalid scope")
            yield e


def control(t, a):
    def obs(i, f):
        return Observation(
            observation_id=f"{t}-{i}",
            extraction_run_id=t,
            document_content_hash=a["file_hash"],
            provider_name="controlled",
            provider_version="1",
            predicted_document_type=a["document_type"],
            canonical_field_name=f["canonical_field_name"],
            occurrence=f["occurrence"],
            detected_label=f["official_field_label"],
            detected_box_number=f["box_number"],
            label_box=None,
            raw_value=f["raw_display_value"],
            normalized_value=f["normalized_value"],
            data_type=f["data_type"],
            page_number=1,
            bounding_box=f["bounding_box"],
            source_text=f["raw_display_value"],
            extraction_method="controlled",
            candidate_score=0,
            alternative_candidates=[],
            extraction_status="EXTRACTED" if f["normalized_value"] != None else "EMPTY",
            validation_flags=[],
            review_required=False,
            review_reason=None,
        )

    return dict(
        document_content_hash=a["file_hash"],
        predicted_document_type=a["document_type"],
        provider_name="controlled",
        provider_version="1",
        extraction_run_id=t,
        observations=[obs(i, f).model_dump() for i, f in enumerate(a["fields"])],
    )


def pr(tp, p, n):
    return dict(
        hit=tp,
        predicted=p,
        expected=n,
        precision=tp / p if p else None,
        recall=tp / n if n else None,
        f1=2 * tp / (p + n) if p + n else None,
    )


def experiment(groups, inputs, headers):
    # Only opaque custody assignments, observable headers, predictions and independent trial entries.
    out = {}
    for eng, tokens in groups.items():
        owner = None  # no independent intake roster available
        book = Ledger(Engagement(id=eng, client=eng, owner_id=owner, year=2025))
        for t in tokens:
            ingest(book, t, inputs[t], headers[t])
        for line, trial in [("1a", 6500000), ("2b", 90000)]:
            book.post(
                "return-" + line,
                ReturnEntry(line=line, cents=trial),
                book.at().revision,
                "fixture",
                "preparer",
                "Independent fixed comparison challenge",
            )
        s = book.at()
        res = reconcile(s)
        g = graph(s, res)
        out[eng] = (s, res, g)
    return out


def evaluate(groups, assets, out, expected):
    counts = Counter()
    sets = defaultdict(lambda: [set(), set()])

    def mark(metric, k, p, y):
        if p:
            sets[metric][0].add(k)
        if y:
            sets[metric][1].add(k)

    for eng, (s, res, g) in out.items():
        tokens = groups[eng]
        state = res["state"]
        e = expected[eng]
        assert set(e["asset_ids"]) == {assets[t]["asset_id"] for t in tokens}
        rules = {i.rule for i in res["issues"].values()}
        labels = {x["rule_id"] for x in e["exceptions"]}
        for rule in [
            "X01",
            "X06",
            "X07",
            "X08",
            "X09",
            "X10",
            "X11",
            "X18",
            "X20",
            "X22",
        ]:
            mark(
                rule, eng, rule in rules and rule not in ["X18", "X22"], rule in labels
            )
        for pair in res["pairs"]:
            a, b = assets[pair.a], assets[pair.b]
            key = (pair.a, pair.b)
            exact = a["file_hash"] == b["file_hash"]
            near = not exact and a["document_version_id"] == b["document_version_id"]
            mark("exact", key, pair.decision == "exact", exact)
            mark("near", key, pair.decision == "probable", near)
            new = next(
                (
                    t
                    for t, u in [(pair.a, pair.b), (pair.b, pair.a)]
                    if assets[t]["supersedes_document_version_id"]
                    == assets[u]["document_version_id"]
                ),
                None,
            )
            if new:
                counts["corrections"] += 1
                counts["selected"] += (
                    state[new] == "active"
                    and res["parent"].get(pair.b if new == pair.a else pair.a) == new
                )
        for t in tokens:
            if state[t] in [
                "duplicate conflict",
                "version conflict",
                "ownership",
                "incomplete",
            ]:
                counts["unresolved"] += 1
        for goal in e["expected"]:
            line = goal["line"]
            total = res["lines"][line]
            field = "interest" if line == "2b" else "wages"
            versions = {
                c["source_document_version_id"]: c["cents"]
                for c in goal["contributions"]
            }
            # Byte-identical submissions are interchangeable for economic evidence.
            canonical = {
                assets[t]["file_hash"]: assets[t]["document_version_id"]
                for t in tokens
                if assets[t]["document_version_id"] in versions
            }
            target = Counter(versions.items())
            observed = Counter()
            for c in total.entries:
                a = assets[c.version]
                vid = canonical.get(a["file_hash"], a["document_version_id"])
                if c.status == "included":
                    observed[vid, c.amount] += 1
                    path = g.trace("return:" + line)
                    o = s.observations[c.observation][2]
                    counts["traced"] += (
                        "region:" + c.observation in path
                        and "asset:" + c.version in path
                        and o.canonical_field_name == field
                        and o.document_content_hash == a["file_hash"]
                    )
                if (
                    c.status == "excluded"
                    and vid in versions
                    and not any(
                        z.status == "included"
                        and canonical.get(
                            assets[z.version]["file_hash"],
                            assets[z.version]["document_version_id"],
                        )
                        == vid
                        for z in total.entries
                    )
                ):
                    counts["excluded_active_assets"] += 1
            counts["expected"] += len(versions)
            counts["included"] += observed.total()
            counts["hit"] += (observed & target).total()
            counts["full_trace"] += bool(versions) and observed == target
            if versions:
                counts["lines"] += 1
                counts["correct"] += total.cents == goal["cents"]
                counts["difference"] += (
                    total.difference == goal["cents"] - s.returns[line]
                )
                counts["matched_selection"] += Counter(
                    k for k, v in observed.elements()
                ) == Counter(versions.keys())
                counts["ready"] += total.status in ("MATCHED", "MISMATCH")
            else:
                counts["empty_lines"] += 1
                counts["spurious"] += total.cents is not None
        counts["unresolved_books"] += any(
            x in ("duplicate conflict", "version conflict", "ownership", "incomplete")
            for x in state.values()
        )
    counts["excluded_active_assets"] += 0
    for k in ["X18", "X20", "X22", "X01"]:
        counts[k + "_unobservable"] = len(sets.pop(k)[1])
    return dict(
        counts=counts,
        contributions=pr(counts["hit"], counts["included"], counts["expected"]),
        **{k: pr(len(p & y), len(p), len(y)) for k, (p, y) in sets.items()},
    )


def run():
    folder = ROOT / "raw/original"
    r = read(folder / "hybrid.jsonl")
    assets = dict(references("original", r))
    native = read(folder / "layout.jsonl")
    pixels = read(folder / "tess-basic/pixels.jsonl")
    headers = {
        t: " ".join(p["text"] for p in native[t]["pages"])
        if not row["calls"]
        else " ".join(w["text"] for p in pixels[t]["pages"] for w in p["words"])
        for t, row in r.items()
    }
    groups = defaultdict(list)
    for t, a in assets.items():
        if a["file_hash"] != r[t]["document_content_hash"]:
            raise ValueError("hash")
        groups[a["engagement_id"]].append(t)
    experiments = {
        "controlled": experiment(
            groups, {t: control(t, a) for t, a in assets.items()}, headers
        ),
        "hybrid": experiment(groups, r, headers),
    }
    expected = {e["engagement_id"]: e for e in scenario(groups)}
    OUT.mkdir(exist_ok=True, parents=True)
    review = {}
    for name, books in experiments.items():
        review[name] = {
            eng: dict(
                states=res["state"],
                issues=[i.model_dump() for i in res["issues"].values()],
                lines={k: v.model_dump() for k, v in res["lines"].items()},
                pairs=[p.model_dump() for p in res["pairs"]],
            )
            for eng, (_, res, g) in books.items()
        }
    (OUT / "engagements.json").write_text(json.dumps(review, indent=1))
    data = {
        name: evaluate(groups, assets, out, expected)
        for name, out in experiments.items()
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "benchmark.json").write_text(json.dumps(data, indent=2))
    print(data)
    return data


if __name__ == "__main__":
    run()
