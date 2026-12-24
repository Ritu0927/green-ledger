"""Read-only tools. The caller supplies an authenticated identity, never a model-provided scope."""

import math, re
from collections import Counter
from typing import Literal
from pydantic import BaseModel, Field
from sqlalchemy import select
from document_intelligence.reconciliation.models import Decision
from . import tables as t
from .auth import access, scope, STAFF
from .domain import project
from .workspace import overview, blockers

Tool = Literal[
    "summary",
    "missing",
    "documents",
    "finance",
    "evidence",
    "versions",
    "duplicate",
    "queue",
    "decisions",
    "runs",
    "exception",
    "draft",
    "portfolio",
]
Line = Literal["1a", "25a", "2a", "2b", "INT-withheld"]


class Query(BaseModel):
    tool: Tool
    line: Line | None = None
    words: str = Field(default="", max_length=500)
    focus: str | None = None


class Source(BaseModel):
    label: str
    document: str
    observation: str
    page: int | None
    box: tuple[float, ...] | None
    value: str | int | None
    field: str
    state: str
    run: str
    provider: str
    decision: str | None = None


class Result(BaseModel):
    facts: list[str] = []
    sources: list[Source] = []
    totals: list[dict] = []
    proposal: str | None = None
    task: str | None = None


def terms(x):
    return re.findall(r"[a-z0-9]+", x.lower())


def search(s, q):
    # BM25 over extracted regions, plus exact normalized currency lookup.
    docs = [
        (
            v,
            o,
            Counter(
                terms(
                    f"{k.replace('_', ' ')} {o.detected_label} {o.source_text} {s.value(v, 'issuer_name')}"
                )
            ),
        )
        for (v, k), o in s.latest.items()
        if o.normalized_value is not None
    ]
    if not docs:
        return []
    n = len(docs)
    avg = sum(c.total() for _, _, c in docs) / n
    freq = Counter(w for _, _, c in docs for w in c)
    amounts = {
        int(a) * 100 + int(b)
        for a, b in re.findall(r"(\d+)\.(\d\d)\b", q.replace(",", ""))
    }
    words = set(terms(q)) - set(
        "show the me what is on for and which amount document evidence".split()
    )
    ranked = []
    for v, o, c in docs:
        if amounts:
            if o.data_type != "cents" or o.normalized_value not in amounts:
                continue
            score = 1
        else:
            score = sum(
                math.log(1 + (n - freq[w] + 0.5) / (freq[w] + 0.5))
                * c[w]
                * 2.2
                / (c[w] + 1.2 * (0.25 + 0.75 * c.total() / avg))
                for w in words
                if w in c
            )
        if score:
            ranked.append((score, v, o))
    return sorted(ranked, key=lambda x: -x[0])[:5]


class Tools:
    def __init__(self, db, user, id):
        self.row = access(db, user, id, STAFF)
        self.db, self.user = db, user
        self.name = db.scalar(
            select(t.clients.c.name).where(t.clients.c.id == self.row.client)
        )
        self.s, self.r = project(db, id)
        self.tasks = (
            db.execute(
                select(t.tasks)
                .where(t.tasks.c.eng == id, t.tasks.c.status != "RESOLVED")
                .order_by(t.tasks.c.rule)
            )
            .mappings()
            .all()
        )

    def read(self, q: Query) -> Result:
        s, r = self.s, self.r
        out = Result()

        def cite(v, k=None, o=None, status=None, decision=None):
            if v not in s.assets:
                return
            k = k or ("wages" if s.assets[v].form == "W-2" else "interest")
            o = o or s.latest.get((v, k))
            if not o:
                return
            run, key, original = s.observations[o.observation_id]
            if key != (v, k) or original != o:
                raise ValueError("Invalid provenance")
            out.sources.append(
                Source(
                    label=f"{s.value(v, 'issuer_name') or 'Unknown issuer'} · {s.assets[v].form}",
                    document=v,
                    observation=o.observation_id,
                    page=o.page_number,
                    box=o.bounding_box,
                    value=o.normalized_value,
                    field=k,
                    state=status or r["state"][v],
                    run=run,
                    provider=o.provider_name,
                    decision=decision,
                )
            )

        if q.tool in ("summary", "missing"):
            view = overview(self.db, self.row, True)
            if q.tool == "summary":
                out.facts = [view["stage"], *blockers(self.db, self.row, view, s, r)]
            else:
                out.facts = [
                    i["label"] for i in view["items"] if not i["fulfilled"]
                ] or ["No outstanding checklist items."]
        elif q.tool == "portfolio":
            out.facts = [
                f"{name} · {year} · {rule}"
                for name, year, rule in self.db.execute(
                    select(t.clients.c.name, t.eng.c.year, t.tasks.c.rule)
                    .select_from(t.eng)
                    .join(t.clients, t.clients.c.id == t.eng.c.client)
                    .join(t.tasks, t.tasks.c.eng == t.eng.c.id)
                    .where(
                        t.eng.c.id.in_(scope(self.user)),
                        t.eng.c.firm == self.user.firm,
                        t.tasks.c.status != "RESOLVED",
                    )
                    .distinct()
                    .limit(30)
                )
            ]
        elif q.tool in ("queue", "exception"):
            codes = re.findall(r"X\d\d", q.words.upper())
            for task in self.tasks:
                if codes and task.rule not in codes:
                    continue
                out.facts.append(
                    f"{task.rule} · {task.status} · {task.detail['detail']} · {task.detail['resolution']}"
                )
                for v in task.detail["evidence"]:
                    cite(v)
        elif q.tool in ("finance", "evidence"):
            for key, l in r["lines"].items():
                if q.line and q.line != key:
                    continue
                if not l.entries:
                    continue
                if q.tool == "finance":
                    out.totals.append(
                        dict(
                            line=key,
                            evidence=l.cents,
                            draft=l.entered,
                            difference=l.difference,
                            status=l.status,
                        )
                    )
                else:
                    for c in l.entries:
                        if c.observation:
                            cite(
                                c.version,
                                c.field,
                                s.observations[c.observation][2],
                                c.status + (" · " + c.reason if c.reason else ""),
                                c.accepted_by,
                            )
                            if c.accepted_by:
                                out.sources[-1].value = s.accepted[
                                    c.version, c.field
                                ].payload.accepted
        elif q.tool in ("duplicate", "versions"):
            for old, new in r["parent"].items():
                state = r["state"][old]
                if state != ("duplicate" if q.tool == "duplicate" else "superseded"):
                    continue
                pair = next((p for p in r["pairs"] if {p.a, p.b} == {old, new}), None)
                out.facts.append(
                    f"{s.value(old, 'issuer_name')} · {state} · excluded from totals. "
                    + (pair.reason if pair else "Reviewed relationship")
                )
                cite(old)
                cite(new)
        elif q.tool == "decisions":
            for ev in s.events.values():
                d = ev.payload
                if isinstance(d, Decision) and (not q.focus or d.version == q.focus):
                    cite(
                        d.version,
                        d.field,
                        s.observations[d.observation][2],
                        f"{ev.actor} · {d.action} · {ev.timestamp.date()}",
                        ev.id,
                    )
                    out.sources[-1].value = d.accepted
        elif q.tool == "runs":
            for v in s.assets:
                runs = [a for a in s.runs.values() if a.asset == v]
                if len(runs) < 2 or (q.focus and q.focus != v):
                    continue
                old = {o.canonical_field_name: o for o in runs[-2].fields}
                changed = []
                for o in runs[-1].fields:
                    k = o.canonical_field_name
                    if k not in old or old[k].normalized_value != o.normalized_value:
                        changed.append(k)
                        if k in old:
                            cite(v, k, old[k], "previous")
                        cite(v, k, o, "latest")
                removed = old.keys() - {o.canonical_field_name for o in runs[-1].fields}
                for k in removed:
                    cite(v, k, old[k], "absent on latest run")
                out.facts.append(
                    f"{s.value(v, 'issuer_name')} · "
                    + (
                        "Changed readings"
                        if changed or removed
                        else "No change in machine values across the last two runs."
                    )
                )
                if not changed and not removed:
                    for run in runs[-2:]:
                        cite(
                            v,
                            "issuer_name",
                            next(
                                (
                                    o
                                    for o in run.fields
                                    if o.canonical_field_name == "issuer_name"
                                ),
                                None,
                            ),
                            run.provider,
                        )
        elif q.tool == "draft":
            corrected = any(a.corrected for a in s.assets.values())
            about_correction = bool(re.search("correct|revis|replac", q.words, re.I))
            task = next(
                (
                    x
                    for x in self.tasks
                    if x.rule
                    in (
                        ("X11", "X22")
                        if about_correction
                        else ("X01", "X09", "X11", "X22")
                    )
                ),
                None,
            )
            if task and (not about_correction or corrected):
                out.task = task.id
                out.proposal = (
                    "Please confirm which statement is current and whether the corrected copy replaces the earlier statement. Please provide any further revisions."
                    if about_correction
                    else "Please confirm whether any statements are still outstanding and provide the latest available copies through the client workspace."
                )
        elif q.focus:
            cite(q.focus)
        elif q.words:
            for _, v, o in search(s, q.words):
                cite(v, o.canonical_field_name, o)
        else:
            for v in s.assets:
                cite(v)
        return out
