"""Client-safe message thread. Never expose an internal task detail as a message."""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, update

from . import tables as t
from .api import Body, Key, Paging, Reason, Revision, check, create, once
from .auth import ALL, DB, STAFF, User, require, resource, scope
from .domain import record

router = APIRouter(tags=["Clarifications"])


class Message(Body):
    message: Reason


class Answer(Revision, Message):
    pass


class Thread(BaseModel):
    id: str
    eng: str
    message: str
    created: datetime
    status: str
    revision: int
    response: str | None = None


@router.post("/exceptions/{id}/requests", status_code=201)
def send(id: str, data: Message, u: User, db: DB, key: Key) -> Thread:
    task = resource(db, u, t.tasks, id, STAFF, True)

    def apply():
        if task.status == "RESOLVED":
            raise HTTPException(409, "Closed exception")
        item = create(
            db, t.requests, task=id, eng=task.eng, author=u.id, message=data.message
        )
        record(db, task.eng, u.id, "request", item.id)
        return item

    return once(db, u, key, ["send", id, data], apply)


@router.get("/requests")
def inbox(
    u: User, db: DB, page: Paging, engagement: str | None = None, pending: bool = False
) -> list[Thread]:
    require(u, ALL)
    r = t.requests
    q = (
        select(r, t.replies.c.message.label("response"))
        .outerjoin(t.replies, t.replies.c.request == r.c.id)
        .where(r.c.eng.in_(scope(u)))
    )
    if engagement:
        q = q.where(r.c.eng == engagement)
    if pending:
        q = q.where(r.c.status == ("PENDING" if u.role == "client" else "ANSWERED"))
    return page.rows(db, q, r)


@router.post("/requests/{id}/respond")
def answer(id: str, data: Answer, u: User, db: DB, key: Key) -> Thread:
    row = resource(db, u, t.requests, id, ["client"], True)

    def apply():
        check(row.revision, data.revision)
        if row.status != "PENDING":
            raise HTTPException(409, "Already answered")
        create(
            db, t.replies, request=id, eng=row.eng, author=u.id, message=data.message
        )
        db.execute(
            update(t.requests)
            .where(t.requests.c.id == id)
            .values(status="ANSWERED", revision=data.revision + 1)
        )
        record(db, row.eng, u.id, "response", id)
        return {
            **row,
            "status": "ANSWERED",
            "revision": data.revision + 1,
            "response": data.message,
        }

    return once(db, u, key, ["answer", id, data], apply)


@router.post("/requests/{id}/close")
def close(id: str, data: Revision, u: User, db: DB, key: Key) -> dict:
    row = resource(db, u, t.requests, id, STAFF, True)

    def apply():
        check(row.revision, data.revision)
        if row.status != "ANSWERED":
            raise HTTPException(409, "Response required")
        db.execute(
            update(t.requests)
            .where(t.requests.c.id == id)
            .values(status="CLOSED", revision=data.revision + 1)
        )
        record(db, row.eng, u.id, "closed", id)
        return {"status": "CLOSED", "revision": data.revision + 1}

    return once(db, u, key, ["close", id, data], apply)
