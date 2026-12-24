import json
import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from . import api, auth, clarifications, workspace, copilot, copilot_v2
from . import tables as t
from .config import ORIGIN
from .db import counter
from .domain import now

app = FastAPI(
    title="Green Ledger • Synthetic documents only",
    version="1.0",
    description="Local development only. Never upload real taxpayer data.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[ORIGIN],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH"],
    allow_headers=[
        "Content-Type",
        "X-CSRF-Token",
        "Idempotency-Key",
        "X-Synthetic-Only",
        "MCP-Protocol-Version",
    ],
    expose_headers=["X-Request-ID", "X-SQL-Count", "Server-Timing"],
)
prefix = "/api/v1"
app.include_router(auth.router, prefix=prefix)
app.include_router(clarifications.router, prefix=prefix)
app.include_router(workspace.router, prefix=prefix)
app.include_router(copilot.router, prefix=prefix)
app.include_router(copilot_v2.router, prefix=prefix)
app.include_router(api.router, prefix=prefix)


def error(status, detail):
    return JSONResponse(status_code=status, content={"detail": detail})


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return error(422, "Invalid request fields")


@app.exception_handler(ValueError)
@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return error(409, "Revision, relationship or value conflict")


@app.exception_handler(PermissionError)
async def denied(request, exc):
    return error(403, "Forbidden")


@app.exception_handler(SQLAlchemyError)
async def unavailable(request, exc):
    return error(503, "Database unavailable")


@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.monotonic()
    cid = uuid.uuid4().hex
    request.state.cid = cid
    queries = [0]
    counter.set(queries)
    try:
        if (
            request.headers.get("origin") not in (None, ORIGIN, "http://127.0.0.1:8187")
            and request.method != "GET"
        ):
            resp = error(403, "Untrusted origin")
        elif (
            request.method in ("POST", "PUT", "PATCH")
            and "content-length" not in request.headers
        ):
            resp = error(411, "Content length required")
        elif (
            not request.headers.get("content-length", "0").isdigit()
            or int(request.headers.get("content-length", "0")) > 13 * 1024**2
        ):
            resp = error(413, "Upload too large")
        else:
            resp = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - sanitize errors at the HTTP boundary
        logging.getLogger("uvicorn.error").error(
            json.dumps({"request": cid, "error": type(exc).__name__})
        )
        resp = error(500, "Request failed")
    ms = round((time.monotonic() - start) * 1000, 2)
    resp.headers.update(
        {
            "X-Request-ID": cid,
            "X-SQL-Count": str(queries[0]),
            "Server-Timing": f"app;dur={ms}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        }
    )
    logging.getLogger("uvicorn.error").info(
        json.dumps(
            {
                "request": cid,
                "method": request.method,
                "status": resp.status_code,
                "ms": ms,
                "queries": queries[0],
            }
        )
    )
    return resp


@app.get(prefix + "/health")
def health():
    return {"status": "ok", "synthetic_only": True}


@app.get(prefix + "/ready")
def ready(db: auth.DB):
    seen = db.scalar(select(t.heartbeats.c.seen).limit(1))
    return {
        "database": "ready",
        "worker_age_seconds": (now() - seen).total_seconds() if seen else None,
    }
