"""Scripted professional actions on saved Avery extraction records. No expected totals."""

import base64
import hashlib
import json
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdf

from ..hybrid import native_rows, read
from .adapters import ingest
from .audit import OUT
from .finance import reconcile
from .lineage import graph
from .models import Decision, Engagement, Link, ReturnEntry, Run
from .service import Ledger


def inputs(mode):
    native = Path("data/native-v1/avery")
    scans = Path("data/ocr-v1/raw/avery")
    ns = native_rows(native / "layout-column")
    if mode == "native":
        return {
            t: (r, r["pages"][0]["text"], native / "inbox" / (t + ".pdf"))
            for t, r in ns.items()
        }
    if mode == "mixed":
        docs = inputs("native")

        def acme(entry):
            return any(
                o["normalized_value"] == "Acme Technologies"
                for o in entry[0]["observations"]
            )

        docs.pop(next(t for t in docs if acme(docs[t])))
        docs.update([next((t, x) for t, x in inputs("scan").items() if acme(x))])
        return docs
    # Cohort selection only. No version or grouping information reaches the reader.
    allowed = {
        t
        for t, v in json.loads(
            Path("data/ocr-v1/avery/private.json").read_text()
        ).items()
        if v["transform"]["method"] == mode
    }
    text = read(scans / "tess-basic/pixels.jsonl")
    return {
        t: (
            r,
            " ".join(w["text"] for w in text[t]["pages"][0]["words"]),
            Path("data/ocr-v1/avery/inbox") / (t + ".pdf"),
        )
        for t, r in read(scans / "hybrid.jsonl").items()
        if t in allowed
    }


def demo(mode):
    book = Ledger(
        Engagement(
            id="avery-" + mode, client="Avery Stone", year=2025, whole_dollars=True
        )
    )
    frames = []
    docs = inputs(mode)

    def post(p, reason, role="preparer"):
        n = book.at().revision
        book.post(f"action-{n}", p, n, "demo-" + role, role, reason)

    def frame(title):
        s = book.at()
        result = reconcile(s)
        g = graph(s, result)
        lines = {
            k: v.model_dump() for k, v in result["lines"].items() if k in ("1a", "2b")
        }
        for k, l in lines.items():
            l["trace"] = g.trace("return:" + k) if "return:" + k in g.nodes else []
            for c in l["entries"]:
                v = c["version"]
                o = s.observations[c["observation"]][2]
                c.update(
                    issuer=s.value(v, "issuer_name"),
                    box=o.bounding_box,
                    page=o.page_number,
                    provider=o.provider_name,
                    original=next(
                        x.normalized_value
                        for _, key, x in s.observations.values()
                        if key == (v, c["field"])
                    ),
                    version_state=result["state"][v],
                )
        frames.append(
            dict(
                title=title,
                revision=s.revision,
                lines=lines,
                issues=[i.model_dump() for i in result["issues"].values()],
                history=[
                    dict(
                        id=e.id,
                        actor=e.actor,
                        reason=e.reason,
                        kind=type(e.payload).__name__,
                        asset=getattr(
                            e.payload,
                            "asset",
                            getattr(
                                e.payload, "version", getattr(e.payload, "id", None)
                            ),
                        ),
                    )
                    for e in s.events.values()
                ],
            )
        )

    def decide(t, action, value, reason, role="preparer"):
        s = book.at()
        key = t, "interest"
        o = s.latest[key]
        post(
            Decision(
                version=t,
                field="interest",
                observation=o.observation_id,
                action=action,
                original=o.normalized_value,
                accepted=value,
                previous=s.actions[key].id if key in s.actions else None,
            ),
            reason,
            role,
        )

    def inject(i):
        runid = f"injected-{i}"
        o = bank_read.model_copy(
            update=dict(
                observation_id=runid + "-obs",
                extraction_run_id=runid,
                normalized_value=128472,
                raw_value="1,284.72",
                source_text="Injected test observation",
                provider_name="injected",
                review_required=True,
                review_reason="Scripted discrepancy",
                extraction_status="NEEDS_REVIEW",
            )
        )
        post(
            Run(id=runid, asset=bank, provider="injected", version="test", fields=(o,)),
            "Injected test reading of $1,284.72",
            "system",
        )

    post(ReturnEntry(line="1a", cents=12450000), "Independent trial wage entry")
    post(ReturnEntry(line="2b", cents=170000), "Independent trial interest entry")
    others = []
    for t, (r, text, path) in docs.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != r["document_content_hash"]:
            raise ValueError("source mismatch")
        if r["predicted_document_type"] == "W-2":
            ingest(book, t, r, text)
        else:
            others.append((t, r, text))
    if mode == "mixed":
        pair = next(
            p for p in reconcile(book.at())["pairs"] if p.decision == "probable"
        )
        frame("Compare copies")
        post(
            Link(source=pair.b, target=pair.a, kind="alternative"),
            "Scripted visual confirmation of same statement",
            "reviewer",
        )
    frame("Duplicate excluded")
    for t, r, text in others:
        if "CORRECTED" in text.upper():
            replacement = (t, r, text)
            continue
        ingest(book, t, r, text)
        if book.at().value(t, "issuer_name") == "First Harbor Bank":
            bank = t
        else:
            old = t
    bank_read = book.at().latest[bank, "interest"]
    inject(1)
    frame("Injected reading")
    decide(
        bank,
        "correct",
        bank_read.normalized_value,
        "Checked printed Box 1 against injected reading",
    )
    decide(
        old,
        "verify",
        book.at().value(old, "interest"),
        "Checked prior interest statement",
    )
    frame("Human correction")
    ingest(book, *replacement)
    frame("Replacement held")
    new = replacement[0]
    decide(
        new,
        "verify",
        book.at().value(new, "interest"),
        "Reviewed revised Box 1",
        "reviewer",
    )
    frame("Replacement accepted")
    inject(2)
    frame("Reanalysis conflict")
    decide(
        bank,
        "retain",
        bank_read.normalized_value,
        "Retained verified source after conflicting test run",
        "reviewer",
    )
    frame("Conflict resolved")
    return book, frames, docs


def build():
    OUT.mkdir(exist_ok=True, parents=True)
    for mode in ["native", "scan", "combined", "mixed"]:
        book, frames, docs = demo(mode)
        (OUT / (mode + ".jsonl")).write_text(
            "\n".join(book.store.load(book.scope.id)) + "\n"
        )
        (OUT / (mode + ".json")).write_text(json.dumps(frames, indent=1))
        print(
            mode,
            [
                (f["title"], f["lines"]["1a"]["cents"], f["lines"]["2b"]["cents"])
                for f in frames
            ],
        )
        if mode == "native":
            pages = {}
            for t, (_, _, path) in docs.items():
                with pdf.PdfDocument(path) as doc:
                    b = BytesIO()
                    doc[0].render(scale=1.6).to_pil().save(b, format="PNG")
                    pages[t] = base64.b64encode(b.getvalue()).decode()
            viewer(
                Path("docs/reconciliation/avery.html"), dict(frames=frames, pages=pages)
            )


def viewer(path, data):
    template = Path(__file__).with_name("review.html").read_text()
    style = (
        Path(__file__)
        .parent.parent.joinpath("viewer.html")
        .read_text()
        .split("<style>")[1]
        .split("</style>")[0]
    )
    path.write_text(
        template.replace("/*SHARED*/", style).replace(
            "/*DATA*/", json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
        )
    )


if __name__ == "__main__":
    build()
