"""Runs only against guarded green_test. Each example owns a new tenant."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

if os.getenv("GL_ENV") != "test":
    pytest.skip("use backend/local.sh test", allow_module_level=True)
from backend.app import tables as t
from backend.app import worker
from backend.app.auth import digest
from backend.app.config import PRIVATE, ROOT
from backend.app.db import engine
from backend.app.domain import book, now
from backend.app.main import app
from backend.seed import seed

P = "/api/v1"
NATIVE = sorted((ROOT / "backend/tests/fixtures/native").glob("*.pdf"))
SCAN = ROOT / "backend/tests/fixtures/scan.pdf"


@pytest.fixture
def firm():
    f = "qa" + t.uid()
    seed([f])
    return f


def login(f, role="avery"):
    c = TestClient(app, base_url="http://testserver/api/v1/")
    r = c.post(
        "auth/login",
        json={
            "email": role + "@" + f + ".invalid",
            "password": os.environ["GL_DEMO_PASSWORD"],
        },
    )
    assert r.status_code == 200, r.text
    assert "httponly" in r.headers["set-cookie"].lower()
    c.headers.update({"X-CSRF-Token": r.json()["csrf"], "X-Synthetic-Only": "yes"})
    return c


def write(c, path, code=200, key=None, method="POST", **kwargs):
    r = c.request(method, path, headers={"Idempotency-Key": key or t.uid()}, **kwargs)
    assert r.status_code == code, (path, r.status_code, r.text[:120])
    return r.json()


def eng(f):
    return "engagements/" + f + "-avery-2025"


def upload(c, e, path, key=None):
    return write(
        c,
        e + "/documents",
        201,
        key,
        files={"file": ("../../demo.pdf", path.read_bytes(), "application/pdf")},
    )["id"]


def submit(c, d, key=None):
    return write(c, "documents/" + d + "/analyze", 202, key)["id"]


def test_ocr(firm):
    c = login(firm)
    p = login(firm, "prep")
    d = upload(c, eng(firm), SCAN)
    j = submit(c, d)
    assert worker.once()
    job = c.get("jobs/" + j).json()
    assert job["state"] == "COMPLETED", job
    path = "documents/" + d
    history = p.get(path + "/history").json()[0]
    print("Genuine scan", job["duration_ms"], history["route"])
    assert {"OCR_REQUIRED", "tess basic", "onnx none"} <= set(history["route"])
    assert any(
        x["field"] == "interest" and x["cents"] == 128412
        for x in p.get(path + "/observations").json()
    )


def test_native_ledger(firm):
    e = eng(firm)
    c = login(firm)
    p = login(firm, "prep")
    r = login(firm, "review")
    assert c.get(e + "/summary").json()["missing"] == 4
    for i, path in enumerate(NATIVE):
        d = upload(c, e, path)
        j = submit(c, d)
        assert worker.once() and c.get("jobs/" + j).json()["state"] == "COMPLETED"
        if i == 0:
            assert len(p.get("review-queue?rule=X01").json()) == 3

    def snap():
        return p.get(e + "/reconciliation").json()

    s = snap()
    assert all(
        p.get("documents/" + v + "/history").json()[0]["route"]
        == ["Layout 1.1", "native terminal"]
        for v in s["state"]
    )
    assert s["lines"]["1a"]["cents"] == 12460000 and s["lines"]["2b"]["cents"] == 170061
    assert sorted(s["state"].values()) == ["active"] * 4 + ["duplicate", "superseded"]
    assert all(x["fulfilled"] for x in c.get(e + "/requirements").json())
    write(
        p,
        e + "/return-entries/2b",
        method="PUT",
        json={"cents": 149861, "revision": s["revision"], "reason": "Trial draft"},
    )
    assert snap()["lines"]["2b"]["difference"] == 20200
    issue = p.get("review-queue?rule=X22").json()[0]["id"]
    write(p, "exceptions/" + issue + "/escalate", json={"reason": "Review difference"})
    assert r.get("exceptions/" + issue).json()["status"] == "ESCALATED"
    write(
        r, "exceptions/" + issue + "/resolve", 409, json={"reason": "Still discrepant"}
    )
    write(p, e + "/reconcile")
    assert len(p.get("review-queue?rule=X22").json()) == 1
    for v in p.get(e + "/contributions").json():
        if v["status"] == "included":
            assert p.get("contributions/" + v["id"] + "/lineage").json()["upstream"]
    assert p.get("documents/" + d + "/versions").json()
    assert p.get(e + "/audit-history").json()
    assert len(p.get(e + "/return-entries").json()) == 1
    before = snap()
    engine.dispose()
    assert login(firm, "review").get(e + "/reconciliation").json() == before


def test_x20_injected_only(firm):
    p = login(firm, "prep")
    r = login(firm, "review")
    c = login(firm)
    e = eng(firm)
    d = upload(c, e, NATIVE[4])
    path = "documents/" + d

    def inject():
        submit(p, d)
        item = worker.claim()
        result, corrected = worker.extract(item[2])
        field = next(
            o for o in result["observations"] if o["canonical_field_name"] == "interest"
        )
        assert field["normalized_value"] == 128412
        field.update(normalized_value=128472, raw_value="1,284.72")
        result["provider_name"] = "injected-test"
        assert worker.finish(item, (result, corrected), 0)
        return "observations/" + field["observation_id"]

    def body(action):
        return {
            "revision": p.get(e).json()["revision"],
            "reason": "Test injection review",
            "accepted": 128412,
            "action": action,
        }

    a = inject()
    b = body("correct")
    assert p.get(a + "/evidence").json()["cents"] == 128472
    write(c, a + "/decisions", 403, json=b)
    write(p, a + "/decisions", 422, json={**b, "accepted": "$1284.12"})
    write(p, a + "/decisions", 422, json={**b, "actor": "injected"})
    write(p, a + "/decisions", 409, json={**b, "revision": 0})
    key = t.uid()
    saved = write(p, a + "/decisions", key=key, json=b)
    assert write(p, a + "/decisions", key=key, json=b) == saved
    assert r.get("decisions/" + saved["id"]).json()["actor"] == firm + "-prep"
    latest = inject()
    assert len(r.get("review-queue?rule=X20").json()) == 1
    with Session(engine) as db:
        assert book(db, e.split("/")[1]).at().value(d, "interest") == 128412
    write(p, latest + "/decisions", 403, json=body("retain"))
    write(r, latest + "/decisions", json=body("retain"))
    assert not r.get("review-queue?rule=X20").json()
    assert len(r.get(path + "/decisions").json()) == 2


def test_auth(firm):
    c = login(firm)
    assert c.get("auth/me").json()["role"] == "client"
    assert c.post("auth/logout", headers={"X-CSRF-Token": "bad"}).status_code == 403
    assert (
        c.post("auth/logout", headers={"Origin": "https://else.invalid"}).status_code
        == 403
    )
    assert c.post("auth/logout").is_success and c.get("auth/me").status_code == 401
    c = login(firm)
    with engine.begin() as db:
        db.execute(
            update(t.sessions)
            .where(t.sessions.c.id == digest(c.cookies["gl_session"]))
            .values(expires=now() - timedelta(seconds=1))
        )
    assert c.get("auth/me").status_code == 401
    c = login(firm)
    with engine.begin() as db:
        db.execute(
            update(t.users).where(t.users.c.id == firm + "-avery").values(active=False)
        )
    assert c.get("auth/me").status_code == 401
    for i in range(7):
        assert c.post(
            "auth/login",
            json={"email": "avery@" + firm + ".invalid", "password": "invalid"},
        ).status_code == (429 if i == 6 else 401)


def test_scope(firm):
    c = login(firm)
    e = eng(firm)
    d = upload(c, e, NATIVE[0])
    j = submit(c, d)
    p = login(firm, "prep")
    seed(["pine"])
    for u in [
        login("pine", "prep"),
        login(firm, "spare"),
        login(firm, "other"),
        login(firm, "admin"),
    ]:
        for path in [
            e,
            e + "/documents",
            e + "/timeline",
            "jobs/" + j,
            "documents/" + d + "/preview",
            "documents/" + d + "/download",
            "documents/" + d + "/observations",
        ]:
            assert u.get(path).status_code in [403, 404]
        write(
            u,
            "documents/" + d + "/analyze",
            403 if u.get("auth/me").json()["role"] == "admin" else 404,
        )
    assert p.get("documents/" + d + "/download").content == NATIVE[0].read_bytes()
    assert c.get("documents/" + d + "/preview").content.startswith(b"\x89PNG")
    assert c.get("documents/" + d + "/preview?page=5").status_code == 404
    assert worker.once()
    with engine.begin() as db:
        db.execute(delete(t.assign).where(t.assign.c.actor == firm + "-prep"))
    assert p.get(e).status_code == 404


def test_admin_intake(firm):
    a = login(firm, "admin")
    c = login(firm)
    p = login(firm, "prep")
    data = {"name": "Robin Test", "owner": "TEST-P-123456789X"}
    write(c, "clients", 403, json=data)
    write(a, "clients", 422, json=dict(data, firm="pine"))
    client = write(a, "clients", 201, json=data)["id"]
    write(
        a,
        "clients/" + client,
        method="PATCH",
        json={"name": "Robin Example", "revision": 0},
    )
    new = write(a, "engagements", 201, json={"client": client, "year": 2025})["id"]
    write(a, "engagements/" + new + "/assign", json={"actor": firm + "-prep"})
    assert p.get("clients?q=Robin").json()[0]["id"] == client
    assert p.get("clients/" + client).json()["revision"] == 1
    assert a.get("engagements/" + new).status_code == 403
    write(
        a,
        "engagements/" + new + "/assign",
        json={"actor": firm + "-prep", "revoke": True},
    )
    assert p.get("engagements/" + new).status_code == 404
    e = eng(firm)
    answers = {"answers": {"employed": True}, "section": 1, "revision": 0}
    write(c, e + "/survey", method="PUT", json=answers)
    assert p.get(e + "/survey").json()["revision"] == 1
    write(c, e + "/survey", 409, method="PUT", json=answers)
    req = {
        "form": "1099-INT",
        "label": "Extra savings",
        "issuer": "TEST-I-6C7DBABF0B",
        "account": "DEMO-XX-TEST",
    }
    write(c, e + "/requirements", 201, json=req)
    write(c, e + "/requirements", 409, json=req)
    assert len(p.get("review-queue?rule=X01").json()) == 5


def test_constraints(firm):
    with pytest.raises(IntegrityError), engine.begin() as db:
        db.execute(t.firms.insert().values(id=firm + "temp", name="rollback"))
        db.execute(
            t.assign.insert().values(
                actor=firm + "-avery", firm=firm + "temp", eng=firm + "-avery-2025"
            )
        )
    with engine.connect() as db:
        assert not db.scalar(select(t.firms.c.id).where(t.firms.c.id == firm + "temp"))


def test_concurrent(firm):
    p, q = login(firm, "prep"), login(firm, "prep")
    path = eng(firm) + "/return-entries/2b"

    def attempt(user, key, revision):
        return user.put(
            path,
            headers={"Idempotency-Key": key},
            json={
                "cents": 100 + revision,
                "reason": "Independent draft",
                "revision": revision,
            },
        )

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(attempt, user, t.uid(), 0) for user in [p, q]]
        assert sorted(f.result().status_code for f in futures) == [200, 409]
        key = t.uid()
        futures = [pool.submit(attempt, user, key, 1) for user in [p, q]]
        a, b = [f.result() for f in futures]
        assert a.status_code == 200 and a.json() == b.json()
    assert attempt(p, key, 2).status_code == 409
    assert [x["status"] for x in p.get(eng(firm) + "/return-entries").json()] == [
        "SUPERSEDED",
        "DRAFT",
    ]


def test_retries(firm, monkeypatch):
    c = login(firm)
    e = eng(firm)
    key = t.uid()
    d = upload(c, e, NATIVE[0], key)
    assert d == upload(c, e, NATIVE[0], key)
    key = t.uid()
    j = submit(c, d, key)
    assert submit(c, d, key) == j
    old = worker.claim()
    assert not worker.claim()
    with engine.begin() as db:
        db.execute(
            update(t.jobs)
            .where(t.jobs.c.id == j)
            .values(lease=now() - timedelta(seconds=1))
        )
    monkeypatch.setattr(
        worker, "extract", lambda doc: (_ for _ in ()).throw(TimeoutError())
    )
    assert worker.once()
    assert not worker.finish(old, None, 0, "stale")
    assert c.get("jobs/" + j).json()["state"] == "RETRY_PENDING"
    with engine.begin() as db:
        db.execute(update(t.jobs).where(t.jobs.c.id == j).values(available=now()))
    assert worker.once()
    job = c.get("jobs/" + j).json()
    assert job["state"] == "FAILED" and job["attempts"] == 3
    write(login(firm, "prep"), "jobs/" + j + "/retry", 409)


def test_upload(firm, monkeypatch):
    c = login(firm)
    e = eng(firm)
    for data, mime, status in [
        (b"bad", "application/pdf", 415),
        (b"%PDF-1.4\n%%EOF", "application/pdf", 422),
        (b"a" * (12 * 1024**2 + 1), "application/pdf", 413),
        (NATIVE[0].read_bytes(), "text/plain", 415),
    ]:
        write(c, e + "/documents", status, files={"file": ("a.pdf", data, mime)})
    before = set((PRIVATE / "originals").glob("*"))

    def fail(*args, **kw):
        raise ValueError("after storage")

    monkeypatch.setattr("backend.app.api.create", fail)
    write(
        c,
        e + "/documents",
        409,
        files={"file": ("a.pdf", NATIVE[0].read_bytes(), "application/pdf")},
    )
    assert (
        set((PRIVATE / "originals").glob("*")) == before
        and not c.get(e + "/documents").json()
    )


def test_ownership(firm):
    c = login(firm, "other")
    p = login(firm, "review")
    e = "engagements/" + firm + "-other-2025"
    d = upload(c, e, NATIVE[0])
    submit(c, d)
    assert worker.once()
    assert p.get(e + "/reconciliation").json()["state"][d] != "active"
    assert p.get("review-queue?rule=X07").json()


def test_contract():
    c = TestClient(app)
    assert c.get(P + "/health").headers["X-Request-ID"]
    assert c.get(P + "/ready").json()["database"] == "ready"
    assert P + "/documents/{id}/analyze" in c.get("/openapi.json").json()["paths"]


def test_request_thread(firm):
    p = login(firm, "prep")
    c = login(firm)
    other = login(firm, "other")
    task = p.get("review-queue").json()[0]
    path = "exceptions/" + task["id"] + "/requests"
    data = {"message": "Please confirm the second employer."}
    thread = write(p, path, 201, json=data)
    write(p, path, 409, json=data)
    assert other.get("requests").json() == []
    assert c.get("requests?pending=true").json() == [thread]
    assert "task" not in thread
    req = "requests/" + thread["id"]
    answer = {"revision": 0, "message": "I will upload the second statement."}
    write(other, req + "/respond", 404, json=answer)
    write(c, req + "/respond", json=answer)
    write(c, req + "/respond", 409, json=answer)
    assert p.get("requests?pending=true").json()[0]["response"] == answer["message"]
    write(p, req + "/close", json={"revision": 1})
    assert p.get("requests?pending=true").json() == []
    assert p.get("exceptions/" + task["id"]).json()["status"] == "OPEN"


def test_concurrent_claims_and_retry(firm):
    c = login(firm)
    jobs = [submit(c, upload(c, eng(firm), path)) for path in NATIVE[:2]]
    with ThreadPoolExecutor(2) as pool:
        claims = list(pool.map(lambda _: worker.claim(), range(2)))
    assert {item[0].id for item in claims} == set(jobs)
    for item in claims:
        assert worker.finish(item, None, 1, "Unsupported", True)
    p = login(firm, "prep")
    retry = write(p, "jobs/" + jobs[0] + "/retry", 202)
    assert retry["state"] == "RETRY_PENDING"
    assert worker.once()
    assert p.get("jobs/" + jobs[0]).json()["state"] == "COMPLETED"


def test_rollback_and_replay(firm):
    from backend.app.domain import Postgres
    from document_intelligence.reconciliation.models import ReturnEntry

    key = firm + "-avery-2025"
    with pytest.raises(RuntimeError), Session(engine) as db, db.begin():
        book(db, key).post(
            t.uid(),
            ReturnEntry(line="2b", cents=10),
            0,
            firm + "-prep",
            "preparer",
            "Transient rollback",
        )
        raise RuntimeError("fail transaction")
    with Session(engine) as db, db.begin():
        repo = Postgres(db, key)
        assert repo.load(key) == ()
        with pytest.raises(ValueError):
            repo.load("other")
        ledger = book(db, key)
        event = ledger.post(
            t.uid(),
            ReturnEntry(line="2b", cents=11),
            0,
            firm + "-prep",
            "preparer",
            "Draft persistence",
        )
        with pytest.raises(ValueError):
            repo.append(key, 0, event.model_dump_json())
    with Session(engine) as db:
        ledger = book(db, key)
        assert ledger.at(0).revision == 0 and ledger.at().revision == 1


def test_private_notes(firm):
    e = eng(firm)
    staff, client = login(firm, "prep"), login(firm)
    data = {"revision": 0, "reason": "Compare internal records"}
    for role in [client, login(firm, "admin"), login(firm, "spare")]:
        assert role.post(e + "/notes", headers={"Idempotency-Key":t.uid()},json=data).status_code in (403,404)
    for _ in range(2):
        assert write(staff, e + "/notes", key="note-operation-123",json=data)["saved"]
    history = login(firm,"review").get(e+"/timeline").json()
    assert sum(x["detail"]==data["reason"] for x in history)==1
    assert client.get(e+"/timeline").status_code in (403,404)
    assert data["reason"] not in client.get(e+"/workspace").text
    write(staff,e+"/notes",409,json=dict(data,revision=25))

    doc = upload(client, e, NATIVE[0])
    rev = staff.get(e + "/workspace").json()["revision"]
    note = dict(data, revision=rev, document=doc)
    write(staff, e + "/notes", json=note)
    assert any(x["kind"] == "Internal note" and x["target"] == doc
               for x in staff.get(e + "/timeline").json())
    write(staff, e + "/notes", 404, json=dict(note, document=t.uid()))
