import hashlib
import secrets
from datetime import timedelta
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import tables as t
from .config import SECURE
from .db import tx
from .domain import now

DB = Annotated[Session, Depends(tx, scope="function")]
STAFF = ("preparer", "reviewer")
ALL = ("client", *STAFF)
ph = PasswordHasher()
dummy = ph.hash(secrets.token_hex(32))
router = APIRouter(prefix="/auth", tags=["Session"])


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Body):
    model_config = ConfigDict(str_strip_whitespace=False)
    email: str = Field(max_length=160)
    password: str = Field(min_length=1, max_length=256)


class Identity(BaseModel):
    id: str
    email: str
    firm: str
    role: str
    csrf: str


def actor(request: Request, db: DB):
    session = digest(request.cookies.get("gl_session", ""))
    u = (
        db.execute(
            select(
                t.users.c.id,
                t.users.c.firm,
                t.users.c.email,
                t.users.c.role,
                t.sessions.c.csrf,
            )
            .join(t.sessions, t.sessions.c.actor == t.users.c.id)
            .where(
                t.sessions.c.id == session,
                t.sessions.c.expires > now(),
                t.users.c.active,
            )
        )
        .mappings()
        .first()
    )
    if not u:
        raise HTTPException(401, "Authentication required")
    token = request.headers.get("x-csrf-token")
    if request.method == "GET" and token is not None and token != u.csrf:
        raise HTTPException(401, "Session changed")
    if request.method != "GET" and not secrets.compare_digest(
        request.headers.get("x-csrf-token", "").encode(), u.csrf.encode()
    ):
        raise HTTPException(403, "Invalid CSRF token")
    db.info["request"] = request.state.cid
    return Identity(**u)


User = Annotated[Identity, Depends(actor)]


def require(u, roles):
    if u.role not in roles:
        raise HTTPException(403, "Forbidden")


def scope(u):
    return select(t.assign.c.eng).where(
        t.assign.c.actor == u.id, t.assign.c.firm == u.firm
    )


def one(db, q):
    x = db.execute(q).mappings().first()
    if not x:
        raise HTTPException(404, "Not found")
    return x


def access(db, u, e, roles=ALL, lock=False, *, reopen=False):
    require(u, roles)
    q = select(t.eng).where(
        t.eng.c.firm == u.firm, t.eng.c.id == e, t.eng.c.id.in_(scope(u))
    )
    row = one(db, q.with_for_update() if lock else q)
    if lock and not reopen and row.status == "CLOSED":
        raise HTTPException(409, "Review closed")
    return row


def resource(db, u, table, id, roles=STAFF, lock=False):
    require(u, roles)
    row = one(db, select(table).where(table.c.id == id, table.c.eng.in_(scope(u))))
    if lock:
        access(db, u, row.eng, roles, True)
        row = one(db, select(table).where(table.c.id == id))
    return row


@router.post("/login", response_model=Identity)
def login(data: Login, request: Request, response: Response, db: DB):
    email = data.email.strip().lower()
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415)
    key = digest(request.client.host + "|" + email)
    db.execute(insert(t.limits).values(id=key).on_conflict_do_nothing())
    limit = one(db, select(t.limits).where(t.limits.c.id == key).with_for_update())
    count = limit.attempts
    if now() - limit.since > timedelta(minutes=5):
        db.execute(update(t.limits).where(t.limits.c.id == key).values(since=now()))
        count = 0
    if count >= 6:
        raise HTTPException(429, "Too many attempts")
    u = db.execute(select(t.users).where(t.users.c.email == email)).mappings().first()
    try:
        valid = ph.verify(u.password if u else dummy, data.password)
    except VerifyMismatchError:
        valid = False
    if not valid or not u or not u.active:
        db.execute(
            update(t.limits).where(t.limits.c.id == key).values(attempts=count + 1)
        )
        return JSONResponse({"detail": "Invalid credentials"}, status_code=401)
    db.execute(delete(t.limits).where(t.limits.c.id == key))
    db.execute(
        delete(t.sessions).where(
            t.sessions.c.id == digest(request.cookies.get("gl_session", ""))
        )
    )
    raw = secrets.token_urlsafe(32)
    csrf = secrets.token_hex(32)
    db.execute(
        t.sessions.insert().values(
            id=digest(raw), actor=u.id, csrf=csrf, expires=now() + timedelta(hours=8)
        )
    )
    response.set_cookie(
        "gl_session",
        raw,
        max_age=28800,
        httponly=True,
        secure=SECURE,
        samesite="strict",
        path="/api/v1",
    )
    return Identity(id=u.id, firm=u.firm, email=email, role=u.role, csrf=csrf)


@router.get("/me")
def me(u: User) -> Identity:
    return u


@router.post("/logout")
def logout(u: User, db: DB, request: Request, response: Response):
    db.execute(
        delete(t.sessions).where(
            t.sessions.c.id == digest(request.cookies["gl_session"])
        )
    )
    response.delete_cookie("gl_session", path="/api/v1")
    return {"ok": True}
