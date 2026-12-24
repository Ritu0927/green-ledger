"""One process per worker. Claims are fenced by a random lease token."""

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from datetime import timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import tables as t
from .config import OCR, PRIVATE, ROOT
from .db import engine
from .domain import now, persist, record
from .storage import store

TIMEOUT = 120


class Unsupported(Exception):
    pass


def claim():
    with Session(engine) as db, db.begin():
        db.execute(
            insert(t.heartbeats)
            .values(id="worker")
            .on_conflict_do_update(index_elements=["id"], set_={"seen": now()})
        )
        j = t.jobs.c
        q = (
            select(t.jobs)
            .where(
                or_(
                    and_(
                        j.state.in_(["QUEUED", "RETRY_PENDING"]), j.available <= now()
                    ),
                    and_(j.state == "PROCESSING", j.lease < now()),
                )
            )
            .order_by(j.created)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        job = db.execute(q).mappings().first()
        if not job:
            return None
        if job.attempts >= 3:
            db.execute(
                update(t.jobs)
                .where(j.id == job.id)
                .values(state="FAILED", error="lease expired", lease=None, claim=None)
            )
            record(db, job.eng, "worker", "failed", job.id, "lease expired")
            return None
        token = t.uid()
        db.execute(
            update(t.jobs)
            .where(j.id == job.id)
            .values(
                state="PROCESSING",
                attempts=job.attempts + 1,
                lease=now() + timedelta(seconds=TIMEOUT + 45),
                claim=token,
                wait_ms=int((now() - job.created).total_seconds() * 1000),
            )
        )
        record(db, job.eng, "worker", "claimed", job.id)
        doc = (
            db.execute(select(t.docs).where(t.docs.c.id == job.document))
            .mappings()
            .one()
        )
        return job, token, doc


def extract(doc):
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PRIVATE) as root:
        from pathlib import Path

        path = Path(root) / "input.pdf"
        path.write_bytes(store.get(doc))
        out = Path(root) / "run"
        with subprocess.Popen(
            [str(OCR), "-m", "document_intelligence.hybrid", str(path), str(out)],
            cwd=ROOT,
            env={
                "LANG": "en_US.UTF-8",
                "PATH": "/usr/bin:/bin",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as proc:
            try:
                code = proc.wait(timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                raise
        if code:
            raise RuntimeError("extractor unavailable")
        r = json.loads((out / "hybrid.jsonl").read_text())
        if (
            r["predicted_document_type"] not in ("1099-INT", "W-2")
            or not r["observations"]
        ):
            raise Unsupported()
        if r["calls"]:
            raw = json.loads((out / "tess/pixels.jsonl").read_text())
            text = " ".join(w["text"] for p in raw["pages"] for w in p["words"])
        else:
            raw = json.loads((out / "layout/predictions.jsonl").read_text())
            text = " ".join(p["text"] for p in raw["result"]["pages"])
        return r, bool(re.search(r"\bCORRECTED\b", text, re.IGNORECASE))


def finish(item, result, elapsed, error=None, permanent=False):
    job, token, doc = item
    with Session(engine) as db, db.begin():
        db.execute(select(t.eng.c.id).where(t.eng.c.id == job.eng).with_for_update())
        live = (
            db.execute(
                select(t.jobs)
                .where(
                    t.jobs.c.id == job.id,
                    t.jobs.c.state == "PROCESSING",
                    t.jobs.c.claim == token,
                    t.jobs.c.lease > now(),
                )
                .with_for_update()
            )
            .mappings()
            .first()
        )
        if not live:
            return False
        if not error:
            persist(db, doc, job.id, *result, elapsed)
            state = "COMPLETED"
        else:
            state = "FAILED" if permanent or live.attempts >= 3 else "RETRY_PENDING"
        db.execute(
            update(t.jobs)
            .where(t.jobs.c.id == job.id)
            .values(
                state=state,
                claim=None,
                lease=None,
                duration_ms=elapsed,
                error=error,
                available=now() + timedelta(seconds=2**live.attempts),
            )
        )
        record(db, job.eng, "worker", state, job.id, error)
        return True


def once():
    item = claim()
    if not item:
        return False
    start = time.monotonic()

    def elapsed():
        return int((time.monotonic() - start) * 1000)

    try:
        res = extract(item[2])
        finish(item, res, elapsed())
    except Exception as exc:  # noqa: BLE001 - persist failure class and release claim
        finish(item, None, elapsed(), type(exc).__name__, isinstance(exc, Unsupported))
    return True


def main():
    stop = False

    def shutdown(*args):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    while not stop:
        work = once()
        if "--once" in sys.argv:
            break
        if not work:
            time.sleep(1)


if __name__ == "__main__":
    main()
