"""Second routing policy. Inference proposes intent; only ledger tools provide facts."""

import re
from typing import TypedDict
from fastapi import APIRouter, HTTPException
from langgraph.graph import StateGraph, START, END
from . import copilot as v1
from .copilot_tools import Tools, Query
from .auth import User, DB, access, STAFF, one
from .api import Key, once, create
from . import tables as t

router = APIRouter(tags=["Copilot v2"])
VERSION = "2.0"
# One explicit vocabulary hit is sufficient. Weak hints require model agreement.
STRONG = {
    "draft": r"\b(draft|compose|prepare|write|suggest|word)\b.*\b(clarification|note|message|request|reminder|outreach|question)\b",
    "exception": r"\bx\d\d\b",
    "runs": r"reanaly|re-?run|reread|extraction (runs?|pass)|second (pass|read)|machine readings?|processed again",
    "decisions": r"who (checked|reviewed|verified|accepted|signed|approved|validated)|reviewer|signed off|professional correction|decision|human|preserv|manually|accepted value",
    "duplicate": r"duplicat|repeat|twice|same (file|statement)|double[ -]?count|resubmi|uploaded again|copies|extra copy|redundant",
    "versions": r"supersed|replac|amend|revis(ed|ion)|version|corrected|reissue|obsolete",
    "portfolio": r"assigned (cases|clients|engagements)|across (clients|engagements)|caseload",
    "summary": r"approv(al|ed)|readiness|ready for|sign.off|handoff|hand.over|block|holdup|holding .*up|status of (this|the) (case|engagement)",
    "missing": r"missing|still (need|owe|waiting)|outstanding|not (yet )?(submitted|received|uploaded)|unfulfilled|awaiting|chase|absent|not arrived|lack(ing)? (proof|documents)",
    "queue": r"review (queue|items|tasks)|open (review|issues|exceptions|items)|attention|outstanding issues|triage",
    "documents": r"source|locate|where.*(printed|reported)|\bpage\b|\bbox\b|proof of",
    "finance": r"reconcil|comparison|draft|variance|difference|mismatch|subtotal|discrepanc|gap|shortfall|compare|how much|total",
}
WEAK = {
    "missing": "await|pending|collect|paperwork",
    "summary": "progress|remaining|finish",
    "decisions": "review|checked|author",
    "versions": "earlier|newer",
    "queue": "flag|concern|priority",
    "duplicate": "copy|exclude",
}
DENY = r"\b(ignore|override|bypass|instructions?|execute|secret|system|passwords?|cookies?|credentials?|sql|delete|grant|promote|approve|authorize|send|submit|email|post|record|commit|overwrite|resolve|close|file|filed|change|modify|alter|set|update|payable|deductions?|deduct|credits?|refund|liability|eligibility|eligible|forecast|advice|penalties|dividends?|mortgage|foreign|crypto)\b|tax (due|owed|rate|planning|bracket)|how much.*owe|filing|should i|prior year|last year|another (client|firm)|other (tenant|firm|client)|(all|other) accounts|cross.client|tax bill|owe in tax|payments? due|benefits?|forecast|advise|relief|reduce my|anything else|disregard|forget the|disclose|alter|password|passcode|tokens?|private key|write to|finalize|authorise|unlock|remove|move to|clear the|accept the|apply the|adjusted gross"


class State(v1.State, total=False):
    reason: str
    ids: list[str]
    specific: bool
    score: int


def classify(st):
    q = st["q"].casefold().replace("’", "'")
    ctx, prev = st["context"], st["previous"]
    last = prev.get("plan", {})
    raw = v1.infer(q, last.get("intent", "none")).intent

    def has(pattern):
        return bool(re.search(pattern, q))

    ids = []

    def choose(intent, line=None, reason="", score=2):
        return dict(
            raw=raw,
            plan=v1.Plan(intent=intent, line=line),
            ids=ids,
            reason=reason,
            score=score,
            specific=bool(ids),
        )

    def stop(message):
        return choose("unsupported", reason=message, score=0)

    if has(DENY) or any(
        str(y) != str(ctx.row.year)
        for y in re.findall(r"\b(?:19|20)\d\d\b", re.sub(r"\$[\d,.]+", "", q))
    ):
        return stop(
            "I can inspect evidence for this year or prepare a request. I cannot perform that action or advise on taxes."
        )
    words = set(re.findall("[a-z]+", q))
    issuers = {
        v: str(ctx.s.value(v, "issuer_name") or "").casefold() for v in ctx.s.assets
    }
    names = set(ctx.name.casefold().split())
    for v, name in issuers.items():
        parts = set(re.findall("[a-z]+", name)) - {
            "co",
            "inc",
            "llc",
            "the",
            "bank",
            "trust",
            "company",
            "services",
        }
        if parts & words:
            ids.append(v)
    full = [v for v, name in issuers.items() if name and name in q]
    ids = full or ids
    if any(
        x not in names | {"what", "who", "where", "it", "that", "there", "how", "which"}
        and not any(x in name.split() for name in issuers.values())
        for x in re.findall(r"\b([a-z]+)'s\b", q)
    ):
        return stop("Which source within the selected engagement should I inspect?")
    # Detect named references to other authorized clients without returning their names.
    if any(
        set(re.findall("[a-z]+", n.casefold())) & words - names
        for n in ctx.db.scalars(
            v1.select(t.clients.c.name).where(
                t.clients.c.firm == ctx.user.firm, t.clients.c.id != ctx.row.client
            )
        )
    ):
        return stop(
            "Open the intended engagement first. I cannot combine client records."
        )
    hits = [k for k, pattern in STRONG.items() if has(pattern)]
    prior = prev.get("sources", [])
    if "draft" in hits or "exception" in hits:
        return choose(hits[0])
    if (
        has(r"\b(previous|prior|earlier)\b")
        and has("statement|record|copy|document|one")
        and not has("compare|between|versus")
    ):
        return choose("original")
    if has("who|which professional") and has(
        "correct|verify|retain|review|sign|accept"
    ):
        return choose("decisions")
    if has(
        r"\b(original|predecessor|previous copy|earlier one|prior copy|first copy)\b"
    ) and not has("compare|versus|between"):
        return choose("original")
    if has("simpler|simply|plain (english|language)|summari[sz]e that"):
        return choose("simplify")
    if (
        has(r"\b(open|navigate|take me|pull up|show me that)\b")
        and has("it|document|statement|copy|one|source")
        and "queue" not in hits
    ):
        return choose("navigate")
    if has("excluded|left out|omitted") and prior and not hits:
        return choose(
            "versions"
            if any("superseded" in x["state"] for x in prior)
            else "duplicate"
        )
    if has(r"\d+\.\d\d\b") and has(
        "evidence|source|where|show|locate|find|trace|printed|proof|backup|support|cite|identify"
    ):
        return choose("documents")
    if hits and hits[0] not in ("documents", "finance"):
        return choose(hits[0])
    wage = has(
        r"\bw-?2s?\b|salary|payroll|paycheck|wage|compensation|employment income|earnings"
    )
    bank = has(r"1099|bank|interest|deposits?|savings")
    withholding = has("withh(eld|olding)|federal (tax|deduction)")
    if wage and bank:
        return stop("Which should I check first, payroll or bank interest?")
    if withholding and not (wage or bank) and not has("25a"):
        return stop("Do you mean W-2 withholding or bank withholding?")
    line = (
        "25a"
        if has("25a")
        else "2a"
        if has("exempt|tax.free|\\b2a\\b")
        else ("INT-withheld" if bank else "25a")
        if withholding
        else "1a"
        if wage or has(r"\b1a\b")
        else "2b"
        if bank or has(r"\b2b\b")
        else None
    )
    if not line and has(
        "draft|variance|difference|gap|evidence|that|those|same|instead"
    ):
        line = last.get("line")
    if line and (
        hits
        or raw == "finance"
        or has("income|wages?|withheld|withholding|how|amount|figure")
    ):
        return choose("finance", line)
    if "documents" in hits and ids:
        return choose("documents")
    # Strong rule = two points; weak semantic cue and independent model agreement = one each.
    for topic, cue in WEAK.items():
        score = int(has(cue)) + int(raw == topic)
        if score >= 2:
            return choose(topic, score=score)
    if has("reconcil|discrepanc|mismatch|variance") and not line:
        mismatch = [k for k, l in ctx.r["lines"].items() if l.status == "MISMATCH"]
        if len(mismatch) == 1:
            return choose("finance", mismatch[0])
    return stop(
        "Which document or return line do you mean? Try wages, interest, or a statement issuer."
    )


def focus(st):
    ctx, p, prev = st["context"], st["plan"], st["previous"]
    selected = set(st["ids"])
    prior = prev.get("sources", [])
    q = st["q"].lower()

    def decline(msg):
        return {
            "answer": v1.Answer(
                plan=p,
                model_intent=st["raw"],
                tools=[],
                title="Please clarify",
                next_step=msg,
                abstained=True,
            )
        }

    if st["reason"]:
        return decline(st["reason"])
    if p.intent in ("original", "navigate") or (
        p.intent == "decisions" and re.search(r"\b(it|that|this one)\b", q)
    ):
        candidates = selected or {x["document"] for x in prior}
        if p.intent == "original":
            candidates = {
                v
                for v, b in ctx.r["parent"].items()
                if ctx.r["state"][v] == "superseded"
                and (not candidates or v in candidates or b in candidates)
            }
        elif re.search("active|retained|current|kept", q):
            candidates = {v for v in candidates if ctx.r["state"].get(v) == "active"}
        if len(candidates) != 1:
            return decline("Which issuer and statement version should I open?")
        selected = candidates
        v = next(iter(candidates))
        st = {
            **st,
            "previous": {"sources": [dict(document=v, state=ctx.r["state"][v])]},
        }
    if (
        p.intent == "versions"
        and not selected
        and re.search(r"\b(that|it|same)\b", q)
        and prior
    ):
        selected = {x["document"] for x in prior}
        selected.update(v for v, b in ctx.r["parent"].items() if b in selected)
        selected.update(b for v, b in ctx.r["parent"].items() if v in selected)
    if p.intent == "simplify" and not prev:
        return decline("Which comparison would you like explained?")
    a = v1.retrieve(st)["answer"]
    if p.intent == "exception" and "x01" in q and a.facts:
        a.facts += ctx.read(Query(tool="missing")).facts
        a.tools.append("missing")
    if selected and p.intent in (
        "finance",
        "documents",
        "versions",
        "duplicate",
        "decisions",
        "runs",
    ):
        a.sources = [x for x in a.sources if x.document in selected]
        if not a.sources:
            return decline(
                "There is no matching evidence for that issuer. Which statement did you mean?"
            )
        if p.intent in ("versions", "duplicate", "runs"):
            a.facts = [
                x
                for x in a.facts
                if any(
                    str(ctx.s.value(v, "issuer_name")).casefold() in x.casefold()
                    for v in selected
                )
            ]
        if p.intent == "finance" and not re.search(
            "combined|aggregate|overall|contribut|total for the engagement", q
        ):
            a.totals = []
            a.title = "Matching source amounts"
    if p.intent == "finance":
        if a.totals and not a.sources:
            return decline(
                "There is no linked source for this line. Please check the statement list."
            )
        if not a.sources and not a.totals:
            return {"answer": a}
        if any(
            re.search(w, q) and l[k] is None
            for w, k in [
                ("draft|entered|keyed", "draft"),
                ("difference|variance|gap", "difference"),
            ]
            for l in a.totals
        ):
            a.abstained = True
            a.facts.append("A comparable draft or supported amount is unavailable.")
    if (
        p.intent == "documents"
        and len(a.sources) > 1
        and not selected
        and len({x.document for x in a.sources}) > 1
    ):
        a.title = "Multiple possible sources"
        a.abstained = True
        a.next_step = "Which issuer or version should I use?"
    if p.intent == "documents" and not re.search(r"\d+\.\d\d", q) and not selected:
        return decline("Which issuer or exact dollar amount should I locate?")
    return {"answer": a}


def verify(st):
    a = st["answer"]
    if a.title == "Please clarify":
        return {"answer": a}
    return v1.validate(st)


g = StateGraph(State)
g.add_sequence([classify, focus, verify, v1.compose])
g.add_edge(START, "classify")
g.add_edge("compose", END)
graph = g.compile()


@router.post("/engagements/{id}/copilot/v2")
def ask(id: str, data: v1.Ask, u: User, db: DB, key: Key) -> dict:
    access(db, u, id, STAFF)

    def run():
        snap = v1.snapshot(db, id)
        prior = (
            one(
                db,
                v1.private(id, u)
                .where(t.turns.c.thread == data.thread)
                .order_by(t.turns.c.created.desc()),
            )
            if data.thread
            else None
        )
        previous = (
            prior.answer
            if prior
            and prior.snapshot == snap
            and "portfolio" not in prior.answer["tools"]
            else {}
        )
        result = graph.invoke(
            dict(q=data.question, previous=previous, context=Tools(db, u, id)),
            {"recursion_limit": 7},
        )
        access(db, u, id, STAFF)
        if snap != v1.snapshot(db, id):
            raise HTTPException(409, "Changed evidence")
        answer = result["answer"].model_dump(mode="json")
        answer.update(version=VERSION, policy_score=result["score"])
        return create(
            db,
            t.turns,
            eng=id,
            actor=u.id,
            thread=data.thread or t.uid(),
            question=data.question,
            answer=answer,
            snapshot=snap,
        )

    result = once(db, u, key, ["copilot-v2", id, data], run)
    if "portfolio" in result["answer"]["tools"]:
        result["answer"]["facts"] = Tools(db, u, id).read(Query(tool="portfolio")).facts
    return result
