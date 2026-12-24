"""Reproducible live HTTP acceptance test. Uses only six fictional source PDFs."""

import hashlib
import json
import os
import sys
import time

import httpx

from .app.config import ENV, PRIVATE, ROOT

BASE = "http://127.0.0.1:8187/api/v1"
metrics = []


def call(c, method, path, key=None, **kwargs):
    headers = {"Idempotency-Key": "avery-v1-" + key} if key else {}
    start = time.monotonic()
    r = c.request(method, path, headers=headers, **kwargs)
    metrics.append(
        {
            "method": method,
            "view": path.split("?")[0].split("/")[-1]
            if len(path.split("/")[-1]) < 22
            else "detail",
            "ms": round(1000 * (time.monotonic() - start), 2),
            "queries": int(r.headers.get("X-SQL-Count", 0)),
        }
    )
    if r.status_code >= 400:
        raise RuntimeError((method, path, r.status_code, r.text[:100]))
    return r.json()


def login(role, firm="elm"):
    c = httpx.Client(base_url=BASE, timeout=30, trust_env=False)
    u = call(
        c,
        "POST",
        "/auth/login",
        json={
            "email": f"{role}@{firm}.invalid",
            "password": os.environ["GL_DEMO_PASSWORD"],
        },
    )
    c.headers.update({"X-CSRF-Token": u["csrf"], "X-Synthetic-Only": "yes"})
    return c


def wait(c, job):
    for _ in range(400):
        j = call(c, "GET", "/jobs/" + job["id"])
        if j["state"] == "COMPLETED":
            return j
        if j["state"] == "FAILED":
            raise RuntimeError(j["error"])
        time.sleep(0.5)
    raise TimeoutError


def run(check=False):
    assert ENV == "development" and os.environ["GL_DEMO"] == "1"
    c = login("avery")
    e = "/engagements/" + call(c, "GET", "/engagements")[0]["id"]
    staff = login("prep")
    review = login("review")
    state = PRIVATE / "snapshot.json"
    PRIVATE.mkdir(exist_ok=True, parents=True)
    if not check:
        req = call(c, "GET", e + "/requirements")
        assert len(req) == 4
        files = sorted((ROOT / "backend/tests/fixtures/native").glob("*.pdf"))
        assert len(files) == 6
        jobs = []
        for i, file in enumerate(files):
            d = call(
                c,
                "POST",
                e + "/documents",
                "upload-" + str(i),
                files={"file": ("statement.pdf", file.read_bytes(), "application/pdf")},
            )
            jobs.append(
                call(c, "POST", "/documents/" + d["id"] + "/analyze", "job-" + str(i))
            )
            if i == 0:
                wait(c, jobs[0])
                print("After first source", call(c, "GET", e + "/summary"), flush=True)
        for j in jobs:
            wait(c, j)

        def snapshot():
            return call(staff, "GET", e + "/reconciliation")

        def action(user, o, kind, value, key):
            return call(
                user,
                "POST",
                "/observations/" + o["id"] + "/decisions",
                key,
                json={
                    "revision": snapshot()["revision"],
                    "action": kind,
                    "accepted": value,
                    "reason": "Reviewed synthetic source and issuer naming convention",
                },
            )

        assert all(r["fulfilled"] for r in call(c, "GET", e + "/requirements"))
        first = snapshot()
        print("Selected", first["state"], flush=True)
        if not call(staff, "GET", e + "/return-entries"):
            call(
                staff,
                "PUT",
                e + "/return-entries/2b",
                "draft",
                json={
                    "cents": 149861,
                    "revision": first["revision"],
                    "reason": "Independent prior draft interest",
                },
            )
        assert snapshot()["lines"]["2b"]["difference"] == 20200
        assert call(staff, "GET", "/review-queue?rule=X22")
        # Pick the selected replacement even if workers finished out of order.
        bank = first["parent"][next(iter(first["changes"]))]
        path = "/documents/" + bank
        if not call(staff, "GET", path + "/decisions"):
            fields = call(staff, "GET", path + "/observations")
            issuer = next(o for o in fields if o["field"] == "issuer_name")
            canonical = issuer["proposal"]["normalized_value"].upper()
            action(staff, issuer, "correct", canonical, "issuer-case")
            j = call(staff, "POST", path + "/analyze", "again")
            wait(staff, j)
            assert call(staff, "GET", "/review-queue?rule=X20")
            recent = call(review, "GET", path + "/observations?order=desc")
            latest = next(o for o in recent if o["field"] == "issuer_name")
            assert latest["id"] != issuer["id"]
            action(review, latest, "retain", canonical, "retain")
            amount = next(o for o in recent if o["field"] == "interest")
            action(review, amount, "verify", amount["cents"], "verify")
        print(
            "Recalculation ms",
            call(staff, "POST", e + "/reconcile", "refresh")["duration_ms"],
        )
    result = call(review, "GET", e + "/reconciliation")
    assert (
        result["lines"]["1a"]["cents"] == 12460000
        and result["lines"]["2b"]["cents"] == 170061
    )
    assert result["lines"]["2b"]["difference"] == 20200
    assert (
        list(result["state"].values()).count("duplicate") == 1
        and list(result["state"].values()).count("superseded") == 1
    )
    assert not call(review, "GET", "/review-queue?rule=X20")
    docs = call(c, "GET", e + "/documents")
    assert len(docs) == 6
    events = call(review, "GET", e + "/audit-history?limit=200")
    decisions = []
    runs = []
    for d in docs:
        path = "/documents/" + d["id"]
        original = review.get(path + "/download")
        assert (
            original.status_code == 200
            and hashlib.sha256(original.content).hexdigest() == d["digest"]
        )
        decisions += call(review, "GET", path + "/decisions")
        runs += call(review, "GET", path + "/history")
    for item in call(review, "GET", e + "/contributions"):
        if item["status"] == "included":
            assert call(review, "GET", "/contributions/" + item["id"] + "/lineage")[
                "upstream"
            ]
    assert len(decisions) == 3 and len(runs) == 7
    snap = {
        "docs": docs,
        "decisions": decisions,
        "runs": runs,
        "events": events,
        "result": result,
    }
    if check:
        assert snap == json.loads(state.read_text())
    elif not state.exists():
        state.write_text(json.dumps(snap))
    print(
        "Verified",
        len(docs),
        "documents",
        len(runs),
        "runs",
        len(events),
        "audit rows",
        len(decisions),
        "decisions",
        "restart" if check else "initial",
    )
    timing = PRIVATE / ("restart.json" if check else "timing.json")
    if check or not timing.exists():
        timing.write_text(json.dumps(metrics))
    for user in [c, staff, review]:
        call(user, "POST", "/auth/logout")
        user.close()


def scan():
    """A separate tenant keeps the image-only control outside Elm totals."""
    client = login("avery", "pine")
    staff = login("prep", "pine")
    e = "/engagements/" + call(client, "GET", "/engagements")[0]["id"]
    pdf = (ROOT / "backend/tests/fixtures/scan.pdf").read_bytes()
    d = call(
        client,
        "POST",
        e + "/documents",
        "scan",
        files={"file": ("scan.pdf", pdf, "application/pdf")},
    )
    path = "/documents/" + d["id"]
    job = wait(client, call(client, "POST", path + "/analyze", "scan-job"))
    route = call(staff, "GET", path + "/history")[0]["route"]
    amount = next(
        o
        for o in call(staff, "GET", path + "/observations")
        if o["field"] == "interest"
    )
    assert amount["cents"] == 128412 and "OCR_REQUIRED" in route
    print(route, job["duration_ms"], job["wait_ms"], amount["cents"])
    for c in (staff, client):
        call(c, "POST", "/auth/logout")
        c.close()


if __name__ == "__main__":
    if ENV != "development" or os.environ.get("GL_DEMO") != "1":
        raise SystemExit("Local development only")
    if "--scan" in sys.argv:
        scan()
    else:
        run("--check" in sys.argv)
