"""Scoped browser projections. Financial data always comes from Phase 7."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from sqlalchemy import select, update

from document_intelligence.reconciliation.models import Decision
from document_intelligence.reconciliation.review_policy import classify

from . import tables as t
from .api import Change, Document, Job, Key, check, create, once
from .auth import ALL, DB, STAFF, User, access, require, resource
from .domain import project, record
from .intake import checklist

router = APIRouter(tags=["Workspace"])


@router.get("/directory")
def directory(u: User, db: DB) -> dict:
    require(u, ["admin"])
    result = dict(
        users=db.execute(
            select(
                t.users.c.id, t.users.c.email, t.users.c.role, t.users.c.active
            ).where(t.users.c.firm == u.firm)
        )
        .mappings()
        .all(),
        engagements=db.execute(
            select(t.eng.c.id, t.clients.c.name, t.eng.c.year)
            .join(t.clients, t.clients.c.id == t.eng.c.client)
            .where(t.eng.c.firm == u.firm)
        )
        .mappings()
        .all(),
        assignments=db.execute(
            select(t.assign.c.actor, t.assign.c.eng).where(t.assign.c.firm == u.firm)
        )
        .mappings()
        .all(),
    )

    return {k: list(map(dict, v)) for k, v in result.items()}


def stage(db, id):
    return db.execute(
        select(t.stages)
        .where(t.stages.c.eng == id)
        .order_by(t.stages.c.revision.desc())
        .limit(1)
    ).mappings().first() or {"stage": "OPEN", "revision": 0}


def overview(db, row, staff):
    id = row.id
    s, r = project(db, id)
    roster = (
        db.execute(
            select(t.requirements)
            .where(t.requirements.c.eng == id)
            .order_by(t.requirements.c.label)
        )
        .mappings()
        .all()
    )
    jobs = {
        j.document: Job.model_validate(j)
        for j in db.execute(
            select(t.jobs).where(t.jobs.c.eng == id).order_by(t.jobs.c.created)
        ).mappings()
    }
    docs = []
    for d in db.execute(
        select(t.docs).where(t.docs.c.eng == id).order_by(t.docs.c.created)
    ).mappings():
        a = s.assets.get(d.id)
        doc = Document.model_validate(d).model_dump()
        doc.update(
            job=jobs.get(d.id),
            form=a.form if a else None,
            corrected=a.corrected if a else False,
        )
        if staff:
            doc.update(
                issuer=s.value(d.id, "issuer_name"),
                state=r["state"].get(d.id),
                parent=r["parent"].get(d.id),
            )
        docs.append(doc)
    st = stage(db, id)
    items = checklist(row.survey, roster, s, r)
    if any(not i["form"] for i in items):
        confirmed = set(
            db.scalars(
                select(t.audit.c.target).where(
                    t.audit.c.eng == id, t.audit.c.kind == "confirmed"
                )
            )
        )
        for item in items:
            if not item["form"]:
                item["fulfilled"] = (
                    str(row.survey.get("revision", 0)) + "/" + item["label"]
                    in confirmed
                )
    return dict(
        year=row.year,
        stage=st["stage"],
        stage_revision=st["revision"],
        revision=s.revision,
        documents=docs,
        items=items,
        survey=row.survey,
    )


@router.get("/engagements/{id}/workspace")
def workspace(id: str, u: User, db: DB) -> dict:
    return overview(db, access(db, u, id, ALL), u.role in STAFF)


@router.get("/documents/{id}/review")
def review(id: str, u: User, db: DB) -> dict:
    d = resource(db, u, t.docs, id)
    s, r = project(db, d.eng)
    runs = []
    for row in db.execute(
        select(t.runs).where(t.runs.c.document == id).order_by(t.runs.c.created.desc())
    ).mappings():
        fields = [o.model_dump(mode="json") for o in s.runs[row.id].fields]
        levels = classify(
            dict(observations=fields, evidence_runs=row.evidence, warnings=[]), "C"
        )
        for o in fields:
            name = o["canonical_field_name"]
            occ = o["occurrence"]
            k = (id, name + (f"#{occ}" if occ else ""))
            o.update(
                priority=levels.get((name, occ), 0),
                accepted=s.accepted.get(k),
                conflict=k in s.conflicts,
                action=s.actions.get(k),
            )
        runs.append(
            dict(
                id=row.id,
                provider=row.provider,
                version=row.version,
                created=row.created,
                route=row.route,
                duration=row.duration_ms,
                fields=fields,
            )
        )
    decisions = [
        e
        for e in s.events.values()
        if isinstance(e.payload, Decision) and e.payload.version == id
    ]
    return dict(
        revision=s.revision,
        runs=runs,
        decisions=decisions,
        changes=r["changes"].get(id),
    )


class Transition(Change):
    stage: Literal["REVIEW", "CHANGES", "APPROVED"]
    stage_revision: int


@router.post("/engagements/{id}/stage")
def transition(id: str, data: Transition, u: User, db: DB, key: Key) -> dict:
    row = access(
        db, u, id, STAFF, True, reopen=data.stage == "CHANGES" and u.role == "reviewer"
    )

    def apply():
        prev = stage(db, id)
        check(prev["revision"], data.stage_revision)
        check(row.revision, data.revision)
        require(u, ["preparer"] if data.stage == "REVIEW" else ["reviewer"])
        if prev["stage"] == "APPROVED" and data.stage == "CHANGES":
            db.execute(update(t.eng).where(t.eng.c.id == id).values(status="OPEN"))
        elif (data.stage == "REVIEW" and prev["stage"] not in ["OPEN", "CHANGES"]) or (
            data.stage != "REVIEW" and prev["stage"] != "REVIEW"
        ):
            raise HTTPException(409, "Invalid stage")
        if data.stage == "APPROVED":
            if blockers(db, row, overview(db, row, True), *project(db, id)):
                raise HTTPException(409, "Outstanding evidence")
            db.execute(update(t.eng).where(t.eng.c.id == id).values(status="CLOSED"))
        record(db, id, u.id, data.stage, id, data.reason)
        return create(
            db,
            t.stages,
            eng=id,
            stage=data.stage,
            revision=data.stage_revision + 1,
            ledger_revision=row.revision,
            reason=data.reason,
            author=u.id,
        )

    return once(db, u, key, ["stage", id, data], apply)


class Confirmation(Change):
    label: str


@router.post("/engagements/{id}/checklist-confirmations")
def confirm(id: str, data: Confirmation, u: User, db: DB, key: Key) -> dict:
    row = access(db, u, id, STAFF, True)

    def apply():
        check(row.survey.get("revision", 0), data.revision)
        if not row.survey.get("submitted") or not any(
            x["form"] is None and x["label"] == data.label
            for x in row.survey.get("items", [])
        ):
            raise HTTPException(409, "No manual item")
        target = str(data.revision) + "/" + data.label
        if db.scalar(
            select(t.audit.c.id).where(
                t.audit.c.eng == id,
                t.audit.c.kind == "confirmed",
                t.audit.c.target == target,
            )
        ):
            raise HTTPException(409)
        record(db, id, u.id, "confirmed", target, data.reason)
        return {"reviewed": True}

    return once(db, u, key, ["confirm", id, data], apply)


def blockers(db, row, view, s, r):
    open_task = db.scalar(
        select(t.tasks.c.id).where(
            t.tasks.c.eng == row.id,
            t.tasks.c.status != "RESOLVED",
            t.tasks.c.rule != "X08",
        )
    )
    checks = {
        "Complete intake": not row.survey.get("submitted"),
        "Provide source documents": not s.assets,
        "Close open client requests": db.scalar(
            select(t.requests.c.id).where(
                t.requests.c.eng == row.id, t.requests.c.status != "CLOSED"
            )
        ),
        "Address open review issues": open_task
        or any(i.rule != "X08" for i in r["issues"].values()),
        "Complete outstanding requirements": any(
            not i["fulfilled"] for i in view["items"]
        ),
        "Finish document processing": any(
            not d["job"] or d["job"].state != "COMPLETED" for d in view["documents"]
        ),
        "Match all supported draft entries": any(
            l.status != "MATCHED" for l in r["lines"].values() if l.entries
        ),
        "Verify included amounts": any(
            c.status == "included" and not c.accepted_by
            for l in r["lines"].values()
            for c in l.entries
        ),
    }
    return [k for k, v in checks.items() if v]


class StaffNote(Change):
    document: str | None = None
    observation: str | None = None
    task: str | None = None


@router.post("/engagements/{id}/notes")
def staff_note(id: str, data: StaffNote, u: User, db: DB, key: Key) -> dict:
    row = access(db, u, id, STAFF, True)

    def apply():
        check(row.revision, data.revision)
        target = id
        for table, ref in [(t.docs, data.document), (t.obs, data.observation), (t.tasks, data.task)]:
            if ref is None:
                continue
            if target != id or resource(db, u, table, ref).eng != id:
                raise HTTPException(422, "Select one item in this engagement")
            target = ref
        record(db, id, u.id, "Reviewer comment" if u.role == "reviewer" else "Internal note", target, data.reason)
        return {"saved": True}

    return once(db, u, key, ["staff-note", id, data], apply)
