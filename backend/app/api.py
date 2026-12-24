import hashlib
import json
import re
import time
from datetime import datetime
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import delete, func, select, text, update

from document_intelligence.native.contracts import Observation
from document_intelligence.reconciliation.finance import LINES
from document_intelligence.reconciliation.lineage import graph
from document_intelligence.reconciliation.models import (
    Decision,
    Link,
    ReturnEntry,
    Total,
)
from document_intelligence.reconciliation.versions import documents

from . import tables as t
from .auth import (
    ALL,
    DB,
    STAFF,
    Body,
    User,
    access,
    digest,
    one,
    require,
    resource,
    scope,
)
from .domain import book, now, project, record
from .storage import LIMIT, inspect, store

router = APIRouter()
Key = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=100,
        pattern="^[a-zA-Z0-9_.-]+$",
    ),
]


class Page:
    def __init__(
        self,
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        order: Literal["asc", "desc"] = "asc",
    ):
        self.limit = limit
        self.offset = offset
        self.order = order

    def rows(self, db, q, table):
        cols = (table.c.created, table.c.id)
        return (
            db.execute(
                q.order_by(*(c.desc() if self.order == "desc" else c for c in cols))
                .offset(self.offset)
                .limit(self.limit)
            )
            .mappings()
            .all()
        )


Paging = Annotated[Page, Depends()]


class Revision(Body):
    revision: int = Field(ge=0)


Reason = Annotated[str, Field(min_length=3, max_length=500)]


class Change(Revision):
    reason: Reason


class Client(Body):
    name: Reason
    owner: str = Field(pattern="^TEST-P-[A-Z0-9]{10}$")


class Rename(Revision):
    name: Reason


class NewEng(Body):
    client: str
    year: int = Field(ge=2000, le=2099)


class Survey(Revision):
    answers: dict[str, str | bool | int] = Field(max_length=50)
    section: int = Field(ge=0, le=40)
    submitted: bool = False


class Requirement(Body):
    form: Literal["W-2", "1099-INT"]
    label: Reason
    issuer: str = Field(pattern="^TEST-I-[A-Z0-9]{10}$")
    account: str | None = Field(default=None, pattern="^DEMO-XX-[A-Z0-9]{1,20}$")


class Assign(Body):
    revoke: bool = False
    actor: str


class Draft(Change):
    cents: StrictInt = Field(ge=-(10**14), le=10**14)


class Review(Change):
    action: Literal[
        "verify", "correct", "reject", "request", "escalate", "reopen", "retain"
    ]
    accepted: StrictInt | str | None = None


class Relation(Change):
    target: str
    kind: Literal["supersedes", "duplicate", "alternative", "independent"]


class Note(Body):
    reason: Reason


class Document(BaseModel):
    id: str
    eng: str
    name: str
    pages: int
    size: int
    digest: str


class Job(BaseModel):
    id: str
    document: str
    state: str
    attempts: int
    error: str | None
    duration_ms: int | None
    wait_ms: int | None


class FieldView(BaseModel):
    id: str
    eng: str
    document: str
    run: str
    field: str
    occurrence: int
    cents: int | None
    proposal: Observation
    created: datetime


class Task(BaseModel):
    id: str
    eng: str
    issue_key: str
    rule: str
    status: str
    detail: dict
    assigned_to: str | None
    note: str | None
    created: datetime


class Snapshot(BaseModel):
    revision: int
    lines: dict[str, Total]
    state: dict[str, str]
    parent: dict[str, str]
    pairs: list[dict]
    issues: dict[str, dict]
    changes: dict


def once(db, u, key, command, action):
    fp = digest(json.dumps(jsonable_encoder(command), sort_keys=True))
    db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:k,0))"),
        {"k": u.id + ":" + key},
    )
    row = (
        db.execute(
            select(t.operations).where(
                t.operations.c.actor == u.id, t.operations.c.key == key
            )
        )
        .mappings()
        .first()
    )
    if row:
        if row.fingerprint != fp:
            raise HTTPException(409, "Operation key reused")
        return row.result
    result = jsonable_encoder(action())
    db.execute(
        t.operations.insert().values(actor=u.id, key=key, fingerprint=fp, result=result)
    )
    return result


def create(db, table, **values):
    return db.execute(table.insert().values(**values).returning(table)).mappings().one()


def check(rev, expected):
    if rev != expected:
        raise HTTPException(409, "Stale revision")


def allowed_clients(u):
    return select(t.clients).where(
        t.clients.c.firm == u.firm,
        t.clients.c.id.in_(select(t.eng.c.client).where(t.eng.c.id.in_(scope(u)))),
    )


@router.get("/clients")
def clients(u: User, db: DB, page: Paging, q: str = "") -> list[dict]:
    require(u, ALL)
    return page.rows(
        db,
        allowed_clients(u).where(t.clients.c.name.icontains(q, autoescape=True)),
        t.clients,
    )


@router.get("/clients/{id}")
def client(id: str, u: User, db: DB) -> dict:
    require(u, ALL)
    return one(db, allowed_clients(u).where(t.clients.c.id == id))


@router.post("/clients", status_code=201)
def new_client(data: Client, u: User, db: DB, key: Key) -> dict:
    require(u, ["admin"])
    return once(
        db,
        u,
        key,
        ["client", data],
        lambda: create(db, t.clients, firm=u.firm, **data.model_dump()),
    )


@router.patch("/clients/{id}")
def rename(id: str, data: Rename, u: User, db: DB, key: Key) -> dict:
    require(u, ["admin"])
    row = one(
        db,
        select(t.clients)
        .where(t.clients.c.id == id, t.clients.c.firm == u.firm)
        .with_for_update(),
    )

    def apply():
        check(row.revision, data.revision)
        db.execute(
            update(t.clients)
            .where(t.clients.c.id == id)
            .values(name=data.name, revision=data.revision + 1)
        )
        return {"id": id, "revision": data.revision + 1}

    return once(db, u, key, ["rename", id, data], apply)


@router.post("/engagements", status_code=201)
def new_eng(data: NewEng, u: User, db: DB, key: Key) -> dict:
    require(u, ["admin"])
    one(
        db,
        select(t.clients).where(
            t.clients.c.id == data.client, t.clients.c.firm == u.firm
        ),
    )
    return once(
        db,
        u,
        key,
        ["engagement", data],
        lambda: create(db, t.eng, firm=u.firm, **data.model_dump()),
    )


@router.post("/engagements/{id}/assign")
def assign(id: str, data: Assign, u: User, db: DB, key: Key) -> dict:
    require(u, ["admin"])
    one(
        db,
        select(t.eng).where(t.eng.c.id == id, t.eng.c.firm == u.firm).with_for_update(),
    )
    actor = one(
        db,
        select(t.users).where(
            t.users.c.id == data.actor, t.users.c.firm == u.firm, t.users.c.active
        ),
    )
    if actor.role not in STAFF:
        raise HTTPException(403)

    def apply():
        if data.revoke:
            db.execute(
                delete(t.assign).where(
                    t.assign.c.actor == data.actor, t.assign.c.eng == id
                )
            )
            record(db, id, u.id, "unassigned", data.actor)
            return {"revoked": True}
        record(db, id, u.id, "assigned", data.actor)
        return create(db, t.assign, actor=data.actor, firm=u.firm, eng=id)

    return once(db, u, key, ["assignment", id, data], apply)


@router.get("/engagements")
def engagements(u: User, db: DB, page: Paging, year: int | None = None) -> list[dict]:
    require(u, ALL)
    q = select(t.eng).where(t.eng.c.id.in_(scope(u)))
    return page.rows(db, q if year is None else q.where(t.eng.c.year == year), t.eng)


@router.get("/engagements/{id}")
def engagement(id: str, u: User, db: DB) -> dict:
    return access(db, u, id)


@router.get("/engagements/{id}/survey")
def survey(id: str, u: User, db: DB) -> dict:
    return access(db, u, id).survey


@router.put("/engagements/{id}/survey")
def respond(id: str, data: Survey, u: User, db: DB, key: Key) -> dict:
    row = access(db, u, id, ["client"], True)

    def apply():
        check(row.survey.get("revision", 0), data.revision)
        from .intake import prepare

        body = prepare(data, row.survey)
        create(
            db,
            t.intake_history,
            eng=id,
            author=u.id,
            revision=body["revision"],
            snapshot=body,
        )
        db.execute(update(t.eng).where(t.eng.c.id == id).values(survey=body))
        record(db, id, u.id, "survey", id)
        return body

    return once(db, u, key, ["survey", id, data], apply)


@router.post("/engagements/{id}/requirements", status_code=201)
def add_requirement(id: str, data: Requirement, u: User, db: DB, key: Key) -> dict:
    access(db, u, id, ["client", "preparer"], True)

    def apply():
        row = create(db, t.requirements, eng=id, **data.model_dump())
        project(db, id, True)
        record(db, id, u.id, "requirement", row.id)
        return row

    return once(db, u, key, ["requirement", id, data], apply)


@router.get("/engagements/{id}/requirements")
def requirements(id: str, u: User, db: DB) -> list[dict]:
    access(db, u, id)
    s, r = project(db, id)
    return [
        dict(
            row,
            fulfilled=any(
                a.form == row.form
                and r["state"][v] == "active"
                and s.value(v, "issuer_id") == row.issuer
                and (not row.account or row.account == s.value(v, "account"))
                for v, a in s.assets.items()
            ),
        )
        for row in db.execute(
            select(t.requirements)
            .where(t.requirements.c.eng == id)
            .order_by(t.requirements.c.label)
        ).mappings()
    ]


@router.get("/engagements/{id}/summary")
def summary(id: str, u: User, db: DB) -> dict:
    row = access(db, u, id)
    req = requirements(id, u, db)
    return {
        "status": row.status,
        "revision": row.revision,
        "requirements": len(req),
        "missing": sum(not a["fulfilled"] for a in req),
    }


@router.post("/engagements/{id}/documents", status_code=201)
def upload(
    id: str,
    file: UploadFile,
    u: User,
    db: DB,
    key: Key,
    synthetic: Annotated[Literal["yes"], Header(alias="X-Synthetic-Only")],
) -> Document:
    access(db, u, id, ["client", "preparer"], True)
    if file.content_type != "application/pdf":
        raise HTTPException(415, "PDF only")
    raw = file.file.read(LIMIT + 1)
    pages = inspect(raw)
    sha = hashlib.sha256(raw).hexdigest()
    name = (
        re.sub(r"[^a-zA-Z0-9_. -]", "_", file.filename or "upload.pdf").strip(".")[-90:]
        or "upload.pdf"
    )

    def apply():
        row = create(
            db,
            t.docs,
            eng=id,
            object_key=store.save(db, raw),
            digest=sha,
            size=len(raw),
            name=name,
            pages=pages,
            submitted_by=u.id,
        )
        record(db, id, u.id, "upload", row.id)
        return Document.model_validate(row)

    return once(db, u, key, ["upload", id, sha, name], apply)


@router.get("/engagements/{id}/documents")
def documents_list(id: str, u: User, db: DB, page: Paging) -> list[Document]:
    access(db, u, id)
    return page.rows(db, select(t.docs).where(t.docs.c.eng == id), t.docs)


@router.get("/documents/{id}")
def document(id: str, u: User, db: DB) -> Document:
    return resource(db, u, t.docs, id, ALL)


@router.get(
    "/documents/{id}/preview",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
def preview(id: str, u: User, db: DB, page: int = 1):
    return Response(
        inspect(store.get(document(id, u, db)), page), media_type="image/png"
    )


@router.get(
    "/documents/{id}/download",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def download(id: str, u: User, db: DB):
    return Response(
        store.get(document(id, u, db)),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="statement.pdf"'},
    )


@router.post("/documents/{id}/analyze", status_code=202)
def analyze(id: str, u: User, db: DB, key: Key) -> Job:
    doc = resource(db, u, t.docs, id, ALL, True)

    def apply():
        if u.role == "client" and db.scalar(
            select(t.jobs.c.id).where(t.jobs.c.document == id)
        ):
            raise HTTPException(409, "Already submitted")
        record(db, doc.eng, u.id, "queued", id)
        return Job.model_validate(create(db, t.jobs, document=id, eng=doc.eng))

    return once(db, u, key, ["analyze", id], apply)


@router.get("/jobs/{id}")
def job(id: str, u: User, db: DB) -> Job:
    return resource(db, u, t.jobs, id, ALL)


@router.post("/jobs/{id}/retry", status_code=202)
def retry(id: str, u: User, db: DB, key: Key) -> Job:
    row = resource(db, u, t.jobs, id, STAFF, True)

    def apply():
        if row.state != "FAILED" or row.attempts >= 3:
            raise HTTPException(409, "Retry unavailable")
        record(db, row.eng, u.id, "retry", id)
        return Job.model_validate(
            db.execute(
                update(t.jobs)
                .where(t.jobs.c.id == id)
                .values(state="RETRY_PENDING", available=now())
                .returning(t.jobs)
            )
            .mappings()
            .one()
        )

    return once(db, u, key, ["retry", id], apply)


@router.get("/documents/{id}/versions")
def versions(id: str, u: User, db: DB) -> list[dict]:
    doc = resource(db, u, t.docs, id)
    s, r = project(db, doc.eng)
    return [
        x.model_dump()
        for x in documents(s, r)
        if any(id in v.assets for v in x.versions)
    ]


@router.get("/documents/{id}/history")
def history(id: str, u: User, db: DB, page: Paging) -> list[dict]:
    resource(db, u, t.docs, id)
    return page.rows(db, select(t.runs).where(t.runs.c.document == id), t.runs)


@router.get("/documents/{id}/observations")
def observations(id: str, u: User, db: DB, page: Paging) -> list[FieldView]:
    resource(db, u, t.docs, id)
    return page.rows(db, select(t.obs).where(t.obs.c.document == id), t.obs)


@router.get("/observations/{id}/evidence")
def evidence(id: str, u: User, db: DB) -> FieldView:
    return resource(db, u, t.obs, id)


@router.get("/engagements/{id}/timeline")
@router.get("/engagements/{id}/audit-history")
def timeline(id: str, u: User, db: DB, page: Paging) -> list[dict]:
    access(db, u, id, STAFF)
    return page.rows(db, select(t.audit).where(t.audit.c.eng == id), t.audit)


@router.get("/engagements/{id}/reconciliation")
def reconciliation(id: str, u: User, db: DB) -> Snapshot:
    access(db, u, id, STAFF)
    s, r = project(db, id)
    return Snapshot.model_validate(jsonable_encoder(dict(revision=s.revision, **r)))


@router.post("/engagements/{id}/reconcile")
def recalc(id: str, u: User, db: DB, key: Key) -> dict:
    access(db, u, id, STAFF, True)

    def apply():
        start = time.monotonic()
        s, r = project(db, id, True)
        record(db, id, u.id, "reconciled", id)
        return {
            "revision": s.revision,
            "duration_ms": round((time.monotonic() - start) * 1000, 2),
            "lines": r["lines"],
        }

    return once(db, u, key, ["reconcile", id], apply)


@router.get("/engagements/{id}/contributions")
def contributions(id: str, u: User, db: DB) -> list[dict]:
    access(db, u, id, STAFF)
    s, r = project(db, id)
    return [
        dict(
            id=id + "~" + line + "~" + c.version,
            line=line,
            revision=s.revision,
            **c.model_dump(),
        )
        for line, l in r["lines"].items()
        for c in l.entries
    ]


@router.get("/contributions/{id}/lineage")
def lineage(id: str, u: User, db: DB) -> dict:
    parts = id.split("~")
    if len(parts) != 3 or parts[1] not in LINES:
        raise HTTPException(404)
    e, line, v = parts
    access(db, u, e, STAFF)
    s, r = project(db, e)
    for c in r["lines"][line].entries:
        if c.version == v:
            return {
                "contribution": c,
                "observation": s.observations[c.observation][2]
                if c.observation
                else None,
                "decision": s.accepted.get((v, c.field)),
                "upstream": graph(s, r).trace("return:" + line)
                if c.status == "included"
                else [],
                "parent": r["parent"].get(v),
            }
    raise HTTPException(404)


@router.get("/engagements/{id}/return-entries")
def entries(id: str, u: User, db: DB, page: Paging) -> list[dict]:
    access(db, u, id, STAFF)
    c = t.entries.c
    latest = func.max(c.revision).over(partition_by=c.line).label("latest")
    rows = page.rows(db, select(t.entries, latest).where(c.eng == id), t.entries)
    return [
        dict(r, status="DRAFT" if r.revision == r.latest else "SUPERSEDED")
        for r in rows
    ]


def post(db, e, u, data, payload):
    ledger = book(db, e)
    ev = ledger.post(t.uid(), payload, data.revision, u.id, u.role, data.reason)
    project(db, e, True)
    return ev


@router.put("/engagements/{id}/return-entries/{field}")
def draft(id: str, field: str, data: Draft, u: User, db: DB, key: Key) -> dict:
    access(db, u, id, ["preparer"], True)
    if field not in LINES:
        raise HTTPException(422, "Unsupported field")

    def apply():
        ev = post(db, id, u, data, ReturnEntry(line=field, cents=data.cents))
        return create(
            db,
            t.entries,
            eng=id,
            line=field,
            cents=data.cents,
            actor=u.id,
            event=ev.id,
            reason=data.reason,
            revision=ev.revision + 1,
        )

    return once(db, u, key, ["entry", id, field, data], apply)


@router.post("/documents/{id}/relationships")
def relate(id: str, data: Relation, u: User, db: DB, key: Key) -> dict:
    doc = resource(db, u, t.docs, id, ["reviewer"], True)

    def apply():
        event = post(
            db, doc.eng, u, data, Link(source=id, target=data.target, kind=data.kind)
        )
        return event.model_dump()

    return once(db, u, key, ["link", id, data], apply)


@router.post("/observations/{id}/decisions")
def decide(id: str, data: Review, u: User, db: DB, key: Key) -> dict:
    row = resource(db, u, t.obs, id, STAFF, True)

    def apply():
        s = book(db, row.eng).at()
        _, k, o = s.observations[id]
        if data.action == "correct":
            value = data.accepted
            if o.data_type == "cents" and (type(value) != int or abs(value) > 10**14):
                raise HTTPException(422, "Expected integer cents within range")
            if o.data_type == "year" and (
                type(value) != int or not 2000 <= value <= 2099
            ):
                raise HTTPException(422, "Expected supported year")
            if o.data_type == "text" and (
                not isinstance(value, str) or not 1 <= len(value) <= 200
            ):
                raise HTTPException(422, "Expected nonempty text")
            masks = {
                "recipient_id": r"TEST-P-[A-Z0-9]{10}",
                "issuer_id": r"TEST-I-[A-Z0-9]{10}",
                "account": r"DEMO-XX-[A-Z0-9]{1,20}",
            }
            if row.field in masks and not re.fullmatch(masks[row.field], str(value)):
                raise HTTPException(422, "Expected fictional identifier")
        prior = s.actions.get(k)
        d = Decision(
            version=k[0],
            field=k[1],
            observation=id,
            action=data.action,
            original=o.normalized_value,
            accepted=data.accepted,
            previous=prior.id if prior else None,
        )
        ev = post(db, row.eng, u, data, d)
        return create(
            db,
            t.decisions,
            id=ev.id,
            eng=row.eng,
            observation=id,
            event=ev.id,
            actor=u.id,
            reason=data.reason,
            action=d.action,
            accepted_cents=d.accepted if o.data_type == "cents" else None,
        )

    return once(db, u, key, ["decision", id, data], apply)


@router.get("/decisions/{id}")
def decision(id: str, u: User, db: DB) -> dict:
    d = resource(db, u, t.decisions, id)
    return resource(db, u, t.events, d.event).record


@router.get("/documents/{id}/decisions")
def decisions(id: str, u: User, db: DB, page: Paging) -> list[dict]:
    resource(db, u, t.docs, id)
    return page.rows(
        db,
        select(t.decisions).where(
            t.decisions.c.observation.in_(
                select(t.obs.c.id).where(t.obs.c.document == id)
            )
        ),
        t.decisions,
    )


@router.get("/review-queue")
def queue(
    u: User,
    db: DB,
    page: Paging,
    engagement: str | None = None,
    rule: str | None = None,
) -> list[Task]:
    require(u, STAFF)
    q = select(t.tasks).where(
        t.tasks.c.eng.in_(scope(u)), t.tasks.c.status != "RESOLVED"
    )
    if engagement:
        q = q.where(t.tasks.c.eng == engagement)
    if rule:
        q = q.where(t.tasks.c.rule == rule)
    return page.rows(db, q, t.tasks)


@router.get("/exceptions/{id}")
def exception(id: str, u: User, db: DB) -> Task:
    return resource(db, u, t.tasks, id)


@router.post("/exceptions/{id}/{action}")
def disposition(
    id: str,
    action: Literal["resolve", "escalate"],
    data: Note,
    u: User,
    db: DB,
    key: Key,
) -> dict:
    task = resource(db, u, t.tasks, id, STAFF, True)

    def apply():
        if action == "resolve":
            if u.role != "reviewer":
                raise HTTPException(403)
            if (
                task.rule != "X08"
                and task.issue_key in project(db, task.eng, True)[1]["issues"]
            ):
                raise HTTPException(409, "Resolve evidence first")
        elif task.status != "OPEN":
            raise HTTPException(409, "Task not open")
        status = "RESOLVED" if action == "resolve" else "ESCALATED"
        db.execute(
            update(t.tasks)
            .where(t.tasks.c.id == id)
            .values(status=status, note=data.reason)
        )
        record(db, task.eng, u.id, status, id, data.reason)
        return {"status": status}

    return once(db, u, key, [action, id, data], apply)
