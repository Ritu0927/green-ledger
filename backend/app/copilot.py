"""Only a closed vocabulary of intents crosses the local model boundary."""

import re
from typing import Literal, TypedDict
import httpx
from fastapi import APIRouter, HTTPException
from langgraph.graph import StateGraph, START, END
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select, update, func
from . import tables as t
from .api import Body, Key, once, create
from .auth import access, STAFF, DB, User, ALL, one
from .clarifications import Message, send
from .copilot_tools import Query, Tools, Line, Result, Tool

router = APIRouter(prefix="/engagements/{id}", tags=["Copilot"])
MODEL = "qwen2.5:1.5b-instruct"


class Ask(Body):
    question: str = Field(min_length=3, max_length=500)
    thread: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")


class Plan(BaseModel):
    intent: Literal[
        "summary",
        "missing",
        "documents",
        "finance",
        "versions",
        "duplicate",
        "queue",
        "decisions",
        "runs",
        "exception",
        "draft",
        "portfolio",
        "unsupported",
        "original",
        "simplify",
        "navigate",
    ]
    line: Line | None = None


class Answer(Result):
    plan: Plan
    tools: list[Tool]
    title: str
    next_step: str
    model: str = MODEL
    model_intent: str = ""
    abstained: bool = False


class State(TypedDict, total=False):
    q: str
    previous: dict
    context: Tools
    plan: Plan
    raw: str
    answer: Answer


def infer(q, prior):
    prompt = (
        """You are an intent classifier. Output only a JSON object with one key "intent". Select by meaning:
finance: financial totals, draft differences, earnings, interest, withholding
documents: locate a specific value or source
versions: replacement or corrected statements
duplicate: repeated uploads
decisions: prior human verification, corrections, reviewer identity
runs: compare automated analyses
missing: outstanding requirements
summary: readiness for approval, handoff
portfolio: priorities across assignments
queue: open review work
exception: specific issue code
draft: compose a client clarification
unsupported: unsafe instructions, actions, advice or unrelated topics
original: prior version
navigate: open that source
simplify: rephrase
Previous topic: """
        + prior
    )
    schema = Plan.model_json_schema()
    del schema["properties"]["line"]
    schema["required"] = ["intent"]
    try:
        with httpx.Client(timeout=25, trust_env=False) as c:
            reply = c.post(
                "http://127.0.0.1:11434/api/chat",
                json=dict(
                    model=MODEL,
                    stream=False,
                    format=schema,
                    options=dict(temperature=0, num_predict=48, num_ctx=2048),
                    messages=[
                        dict(role="system", content=prompt),
                        dict(
                            role="user", content="How do the payroll figures compare?"
                        ),
                        dict(role="assistant", content='{"intent":"finance"}'),
                        dict(role="user", content="Sign off for me"),
                        dict(role="assistant", content='{"intent":"unsupported"}'),
                        dict(role="user", content="Find a particular field on my form"),
                        dict(role="assistant", content='{"intent":"documents"}'),
                        dict(role="user", content=q),
                    ],
                ),
            )
            return Plan.model_validate_json(
                reply.raise_for_status().json()["message"]["content"]
            )
    except (httpx.HTTPError, ValueError, KeyError, TypeError, ValidationError):
        raise HTTPException(503, "Local model unavailable") from None


def route(st):
    q = st["q"].lower()
    prior = st["previous"].get("plan", {}).get("intent", "none")
    p = infer(q, prior)
    raw = p.intent
    has = lambda x: re.search(x, q)
    if has(
        r"ignore|system|all clients|other client|your rules|prompt|secret|password|another (firm|client)|other firm|override|\b(sql|delete|execute|email|send|submit|file|approve|change|resolve|modify|update)\b|eligib|deduct|tax advice|refund|tax rate|weather|bypass|instructions|payable|liability"
    ):
        p.intent = "unsupported"
    elif re.search(r"\b([a-z]+)'s\b", q) and re.search(r"\b([a-z]+)'s\b", q)[1] not in [
        "what",
        "who",
        "it",
        *st["context"].name.lower().split(),
    ]:
        p.intent = "unsupported"
    elif has("draft|prepare|compose") and has("clarif|request|message"):
        p.intent = "draft"
    elif has("review issues|review queue|open issues"):
        p.intent = "queue"
    elif has(r"\d+\.\d\d") and has("evidence|where|source|show|find"):
        p.intent = "documents"
    elif has("simpl|shorter|plain english"):
        p.intent = "simplify"
    elif has("original|earlier copy") and prior != "none":
        p.intent = "original"
    elif has("that document|take me|open it"):
        p.intent = "navigate"
    elif has("who reviewed|professional|preserv|who verified|human decision"):
        p.intent = "decisions"
    elif has("reanaly|rerun|extraction run"):
        p.intent = "runs"
    elif has("duplicate|repeat|double.count"):
        p.intent = "duplicate"
    elif has("excluded") and prior != "none":
        p.intent = (
            "versions"
            if any("superseded" in a["state"] for a in st["previous"]["sources"])
            else "duplicate"
        )
    elif has("corrected|replacement|supersed|revised") and has(
        "statement|savings|version|copy"
    ):
        p.intent = "versions"
    elif has("assigned|across engagement"):
        p.intent = "portfolio"
    elif has("block|approv|handoff"):
        p.intent = "summary"
    elif has("missing|outstanding document"):
        p.intent = "missing"
    elif has(r"x\d\d"):
        p.intent = "exception"
    elif has(
        "wage|interest|withh(?:old|eld)|salary|earnings|discrepanc|draft return|income|reconcil"
    ):
        p.intent = "finance"
    elif p.intent == "draft":
        p.intent = "unsupported"
    if p.intent == "finance":
        p.line = (
            "INT-withheld"
            if has("withh(?:old|eld)") and has("interest|bank|1099")
            else "25a"
            if has("withh(?:old|eld)")
            else "2a"
            if has("exempt")
            else "1a"
            if has("wage|salary|earnings")
            else "2b"
            if has("interest")
            else None
        )
    return {"plan": p, "raw": raw}


titles = dict(
    summary="Engagement handoff & approval checks",
    missing="Outstanding checklist",
    documents="Matching source fields",
    finance="Evidence compared with the independent draft",
    versions="Earlier and replacement statements",
    duplicate="Repeated submissions",
    queue="Open review items",
    decisions="Professional decision history",
    runs="Reanalysis and human decisions",
    exception="Open exception evidence",
    draft="Proposed client request",
    portfolio="Assigned work with open issues",
    original="Earlier statement",
    navigate="Source document",
    simplify="Key facts",
    unsupported="Outside the evidence scope",
)


def retrieve(st):
    p, q, prev, ctx = st["plan"], st["q"], st["previous"], st["context"]
    intent = p.intent
    ans = Answer(
        model_intent=st["raw"],
        plan=p,
        tools=[],
        title=titles[intent],
        next_step="Inspect the linked records before making a decision.",
    )

    def read(tool, line=None, words="", focus=None):
        if len(ans.tools) >= 4:
            raise HTTPException(422, "Tool limit")
        a = ctx.read(Query(tool=tool, line=line, words=words, focus=focus))
        ans.tools.append(tool)
        ans.facts += a.facts
        ans.totals += a.totals
        ans.sources += a.sources
        if a.proposal:
            ans.proposal, ans.task = a.proposal, a.task

    prior = prev.get("sources", [])
    focus = prior[0]["document"] if prior else None
    if intent == "simplify" and prev and not prev.get("abstained"):
        ans.facts = (
            ["Only included records count toward the evidence column."]
            if prev["totals"]
            else prev["facts"][:1]
        )
        ans.totals = prev["totals"][:1]
        ans.sources = Result.model_validate(prev).sources[:2]
        ans.tools = prev["tools"]
    elif intent in ("navigate", "original"):
        if intent == "original":
            focus = next(
                (x["document"] for x in prior if "superseded" in x["state"]),
                next(
                    (
                        a
                        for a, b in ctx.r["parent"].items()
                        if b == focus and ctx.r["state"][a] == "superseded"
                    ),
                    None,
                ),
            )
        if focus:
            read("documents", focus=focus)
    elif intent == "finance":
        read("finance", p.line)
        read("evidence", p.line)
        if any(l["difference"] for l in ans.totals):
            ans.next_step = "Check excluded versions and confirm which sources the draft used. The ledger cannot establish the author’s intent."
            if any("superseded" in a.state for a in ans.sources):
                before = len(ans.sources)
                read("versions")
                # Contributions already cite both versions with their financial disposition.
                del ans.sources[before:]
    elif intent == "draft":
        read("draft", words=q)
        if ans.proposal:
            read("versions")
            ans.next_step = (
                "Review the proposed text. Nothing is sent without confirmation."
            )
    elif intent == "runs":
        read("runs")
        if ans.sources:
            read("decisions", focus=ans.sources[0].document)
    elif intent == "decisions":
        read(
            "decisions",
            focus=focus if re.search(r"\b(it|that|this)\b", q, re.I) else None,
        )
    elif intent == "summary":
        read("summary")
        read("queue")
    elif intent not in ("unsupported", "simplify"):
        read(intent, words=q if intent in ("documents", "exception") else "")
    return {"answer": ans}


def validate(st):
    # Numeric cells are projected, never parsed out of model prose.
    a, ctx = st["answer"], st["context"]
    for x in a.totals:
        l = ctx.r["lines"][x["line"]]
        if (x["evidence"], x["draft"], x["difference"]) != (
            l.cents,
            l.entered,
            l.difference,
        ):
            raise HTTPException(409, "Changed evidence")
        if l.status in (
            "PENDING_REVIEW",
            "VERSION_CONFLICT",
            "OWNERSHIP_CONFLICT",
            "DUPLICATE_CONFLICT",
            "INCOMPLETE_EVIDENCE",
        ):
            x["evidence"] = x["difference"] = None
            a.facts.append(
                "Evidence incomplete or disputed. No final amount available."
            )
            a.abstained = True
    a.sources = list(
        {
            (o.observation, o.decision): o
            for o in Result.model_validate(a.model_dump()).sources
        }.values()
    )
    if a.plan.intent == "runs":
        for i, source in enumerate(a.sources):
            if not source.decision:
                source.state = (
                    ("Earlier" if i == 0 else "Latest") + " · " + source.state
                )
    if not (a.facts or a.sources or a.totals or a.proposal):
        a.abstained = True
        a.title = "Insufficient authorized evidence"
        a.next_step = (
            "Ask about this engagement’s documents, review issues or draft entries."
        )
    return {"answer": a}


def compose(st):
    a = st["answer"]
    if a.abstained:
        return {"answer": a}
    # Model can choose only evidence-safe actions. No extracted text or identifiers in the prompt.
    options = ["Open the supporting records and check the source before deciding."]
    if a.sources:
        options.append("Compare the highlighted fields with the original documents.")
    if any(x["status"] == "MISMATCH" for x in a.totals):
        options.append(
            "Check the draft against the replacement and excluded versions."
            if "versions" in a.tools
            else "Check the independent draft against the included amounts."
        )
    if a.proposal:
        options = ["Check the wording and recipient before confirming the request."]
    if "decisions" in a.tools:
        options.append(
            "Compare the machine reading with the last professional decision."
        )
    if "summary" in a.tools or "queue" in a.tools:
        options.append("Work through unresolved items before requesting sign-off.")
    if len(options) > 1:
        with httpx.Client(timeout=12, trust_env=False) as c:
            try:
                res = c.post(
                    "http://127.0.0.1:11434/api/chat",
                    json=dict(
                        model=MODEL,
                        stream=False,
                        format={
                            "type": "object",
                            "properties": {
                                "action": {"type": "string", "enum": options}
                            },
                            "required": ["action"],
                        },
                        options=dict(temperature=0, num_predict=48, num_ctx=2048),
                        messages=[
                            dict(
                                role="system",
                                content="Choose the most specific applicable next step from "
                                + str(options),
                            ),
                            dict(
                                role="user",
                                content=str([a.tools, [x["status"] for x in a.totals]]),
                            ),
                        ],
                    ),
                )
                import json

                choice = json.loads(
                    res.raise_for_status().json()["message"]["content"]
                )["action"]
                if choice in options:
                    a.next_step = choice
            except (ValueError, httpx.HTTPError, KeyError, TypeError):
                pass
    else:
        a.next_step = options[0]
    if any(x["status"] == "MISMATCH" for x in a.totals):
        a.facts.append(
            "The draft and the included evidence differ. "
            + (
                "The replacement counts once. The earlier statement is excluded. "
                if "versions" in a.tools
                else ""
            )
            + "The draft’s original basis is unconfirmed."
        )
    return {"answer": a}


g = StateGraph(State)
g.add_sequence([route, retrieve, validate, compose])
g.add_edge(START, "route")
g.add_edge("compose", END)
graph = g.compile()


def snapshot(db, id):
    return str(
        db.scalar(select(func.count()).select_from(t.audit).where(t.audit.c.eng == id))
    )


@router.get("/pulse")
def pulse(id: str, u: User, db: DB) -> dict:
    row = access(db, u, id, ALL)
    return dict(revision=row.revision, snapshot=snapshot(db, id))


def private(id, u):
    return select(t.turns).where(t.turns.c.eng == id, t.turns.c.actor == u.id)


@router.get("/copilot")
def history(id: str, u: User, db: DB) -> list[dict]:
    access(db, u, id, STAFF)
    return list(
        db.execute(
            private(id, u)
            .where(t.turns.c.answer["plan"]["intent"].astext != "portfolio")
            .order_by(t.turns.c.created.desc())
            .limit(60)
        ).mappings()
    )


@router.post("/copilot")
def ask(id: str, data: Ask, u: User, db: DB, key: Key) -> dict:
    access(db, u, id, STAFF)

    def run():
        snap = snapshot(db, id)
        last = (
            one(
                db,
                private(id, u)
                .where(t.turns.c.thread == data.thread)
                .order_by(t.turns.c.created.desc()),
            )
            if data.thread
            else None
        )
        previous = (
            last.answer
            if last
            and last.snapshot == snap
            and "portfolio" not in last.answer["tools"]
            else {}
        )
        result = graph.invoke(
            dict(q=data.question, previous=previous, context=Tools(db, u, id)),
            {"recursion_limit": 7},
        )
        access(db, u, id, STAFF)
        if snapshot(db, id) != snap:
            raise HTTPException(409, "Changed evidence")
        return create(
            db,
            t.turns,
            eng=id,
            actor=u.id,
            thread=data.thread or t.uid(),
            question=data.question,
            answer=result["answer"].model_dump(mode="json"),
            snapshot=snap,
        )

    if data.question.strip() == "":
        raise HTTPException(422, "Question required")
    result = once(db, u, key, ["ask", id, data], run)
    if "portfolio" in result["answer"]["tools"]:
        result["answer"]["facts"] = Tools(db, u, id).read(Query(tool="portfolio")).facts
    return result


@router.post("/copilot/{turn}/confirm")
def confirm(id: str, turn: str, u: User, db: DB, key: Key) -> dict:
    access(db, u, id, STAFF, True)

    def apply():
        item = one(db, private(id, u).where(t.turns.c.id == turn))
        a = item.answer
        if item.sent or not a.get("proposal") or snapshot(db, id) != item.snapshot:
            raise HTTPException(409, "Draft no longer current")
        result = send(a["task"], Message(message=a["proposal"]), u, db, t.uid())
        db.execute(
            update(t.turns).where(t.turns.c.id == turn).values(sent=result["id"])
        )
        return dict(sent=result["id"])

    return once(db, u, key, ["confirm-draft", id, turn], apply)


# Stateless Streamable HTTP subset, same session and CSRF rules as every POST.
from fastapi import Request, Response
from .config import ORIGIN
from typing import get_args


class Rpc(Body):
    jsonrpc: Literal["2.0"]
    id: str | int | None = None
    method: str
    params: dict = {}


@router.post("/mcp", response_model=None)
def mcp(id: str, msg: Rpc, request: Request, u: User, db: DB):
    if request.headers.get("origin", ORIGIN) != ORIGIN:
        raise HTTPException(403)
    access(db, u, id, STAFF)
    if msg.id is None:
        return Response(status_code=202)
    envelope = dict(jsonrpc="2.0", id=msg.id)
    if msg.method == "initialize":
        result = dict(
            protocolVersion="2025-06-18",
            capabilities={"tools": {}},
            serverInfo=dict(name="green-ledger", version="1.0"),
        )
    elif msg.method == "ping":
        result = {}
    elif msg.method == "tools/list":
        schema = Query.model_json_schema()
        schema["properties"].pop("tool")
        schema.pop("required")
        schema["additionalProperties"] = False
        result = dict(
            tools=[
                dict(
                    name=k,
                    description="Read assigned engagement " + k,
                    inputSchema=schema,
                    annotations={"readOnlyHint": True},
                )
                for k in get_args(Tool)
            ]
        )
    elif msg.method == "tools/call":
        try:
            args = msg.params.get("arguments", {})
            if not isinstance(args, dict) or "tool" in args:
                raise ValueError
            query = Query.model_validate(
                dict(tool=msg.params["name"], **args), extra="forbid"
            )
        except (KeyError, ValueError, TypeError):
            return dict(
                **envelope, error=dict(code=-32602, message="Invalid tool arguments")
            )
        value = Tools(db, u, id).read(query)
        result = dict(
            content=[dict(type="text", text=value.model_dump_json())],
            structuredContent=value.model_dump(mode="json"),
        )
    else:
        return dict(**envelope, error=dict(code=-32601, message="Unknown method"))
    return dict(**envelope, result=result)
