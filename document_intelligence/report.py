"""Static charts and auditable counts, generated without any network requests."""

from collections import Counter
from html import escape

from .generate import dump
from .validate import read


def group(a):
    if a.transformation:
        return "derivative"
    if a.duplicate_of_document_id:
        return "duplicate"
    if a.supersedes_document_version_id:
        return "corrected"
    if any(x.relation == "conflicts" for x in a.relationships):
        return "conflicting copy"
    return "original"


def report(root):
    cfg, es, rows = read(root)
    native = [a for a in rows if not a.transformation]
    originals = [a for a in native if group(a) == "original"]
    by_id = {a.asset_id: a for a in rows}
    counts = Counter(group(a) for a in rows)
    charts = {}

    def add(title, values):
        charts[title] = dict(sorted(Counter(values).items()))

    add("Original statements", [a.document_type for a in originals])
    add(
        "Originals per engagement",
        [str(sum(group(by_id[x]) == "original" for x in e.asset_ids)) for e in es],
    )
    add(
        "Originals by split",
        [
            e.split + " / " + by_id[x].document_type
            for e in es
            for x in e.asset_ids
            if group(by_id[x]) == "original"
        ],
    )
    add("Native layout distribution", [a.template_id for a in native])
    add("Cases by rule", [x.rule_id for e in es for x in e.exceptions])
    add("Receipt and version roles", [group(a) for a in rows])
    add(
        "Capture methods",
        [a.transformation.method if a.transformation else "native" for a in rows],
    )
    add(
        "Native issue linkage",
        ["linked" if a.exception_ids else "no linked case" for a in native],
    )
    totals = Counter(f.canonical_field_name for a in native for f in a.fields)
    present = Counter(
        f.canonical_field_name
        for a in native
        for f in a.fields
        if f.normalized_value is not None
    )
    charts["Populated slots / available slots"] = {
        f"{k} / {v}": present[k] for k, v in sorted(totals.items())
    }
    for key, step in [("wages", 20000), ("interest", 750)]:
        add(
            key.title() + " in USD · original Box 1",
            [
                f"{f.normalized_value // (100 * step) * step:05}–<{(f.normalized_value // (100 * step) + 1) * step:05}"
                for a in originals
                for f in a.fields
                if f.canonical_field_name == key
            ],
        )
    add(
        "Evidence count by target",
        [r.line + " / " + str(len(r.contributions)) for e in es for r in e.expected],
    )
    examples = [
        dict(engagement=e.engagement_id, result=r.model_dump())
        for e in es
        for r in e.expected
        if len(r.contributions) > 1
    ]
    stats = dict(
        config=cfg.model_dump(),
        counts=dict(counts),
        assets=len(rows),
        annotations=sum(len(a.fields) for a in rows),
        native_fields=sum(totals.values()),
        exceptions=sum(len(e.exceptions) for e in es),
        categories=dict(Counter(x.category for e in es for x in e.exceptions)),
        clients=dict(Counter(e.split for e in es)),
        pdfs_by_split={
            s: sum(len(e.asset_ids) for e in es if e.split == s)
            for s in sorted(set(e.split for e in es))
        },
        unseen=sum(
            a.template_id.endswith("-2")
            for e in es
            if e.split == "heldout"
            for a in [by_id[x] for x in e.asset_ids]
        ),
        charts=charts,
        examples=[
            next(x for x in examples if x["result"]["line"] == line)
            for line in ["1a", "2b"]
            if any(x["result"]["line"] == line for x in examples)
        ],
    )
    dump(root / "reports/statistics.json", stats)
    html = """<!doctype html><meta charset="utf-8"><title>Green Ledger · Corpus profile</title>
<style>body{font:15px system-ui;background:#eff5f3;color:#132f36;max-width:1100px;margin:4% auto;padding:0 20px}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(345px,1fr));gap:16px}section{background:white;border-radius:12px;padding:22px}h2{font-size:17px;margin:0 0 18px}div{display:grid;grid-template-columns:1.6fr 1fr 48px;gap:8px;align-items:center;font-size:13px;margin:8px 0}i{background:#168070;height:9px;border-radius:6px}b{text-align:right}p{line-height:1.6}</style>
<strong>GREEN LEDGER &nbsp; / &nbsp; SYNTHETIC V1</strong><h1>Evidence corpus · 2025</h1>"""
    html += f"<p>{len(es)} engagements · {len(rows)} files · {stats['annotations']:,} annotated slots · {stats['exceptions']} expected events<br>Counts describe fictional test material. No extraction system was evaluated. Bars scale within each panel.</p><main>"
    for title, items in charts.items():
        html += "<section><h2>" + title + "</h2>"
        for k, v in items.items():
            html += f'<div>{escape(k)}<i style="width:{100 * v / max(max(items.values()), 1):.2f}%"></i><b>{v:,}</b></div>'
        html += "</section>"
    html += "</main><h2>Example totals in integer cents</h2>"
    for x in stats["examples"]:
        r = x["result"]
        html += (
            f"<p>Line {r['line']} · "
            + " + ".join(
                f"{c['cents']:,} ({c['source_document_version_id'][:8]})"
                for c in r["contributions"]
            )
            + f" = <strong>{r['cents']:,}</strong></p>"
        )
    (root / "reports/profile.html").write_text(html, encoding="utf8")
    return stats
