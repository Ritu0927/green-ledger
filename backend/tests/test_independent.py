"""Regression boundary tests. No reserved examples or live model needed."""

from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from backend.app import copilot as cp
from .test_backend import firm, login, eng, write, t, engine


@pytest.mark.parametrize(
    "status",
    [
        "VERSION_CONFLICT",
        "INCOMPLETE_EVIDENCE",
        "OWNERSHIP_CONFLICT",
        "DUPLICATE_CONFLICT",
        "PENDING_REVIEW",
    ],
)
def test_disputed_subtotal_hidden(status):
    line = SimpleNamespace(cents=500, entered=0, difference=500, status=status)
    answer = cp.Answer(
        plan=cp.Plan(intent="finance"),
        tools=["finance"],
        title="Review",
        next_step="Inspect",
        totals=[dict(line="1a", evidence=500, draft=0, difference=500, status=status)],
    )
    state = dict(answer=answer, context=SimpleNamespace(r={"lines": {"1a": line}}))
    out = cp.validate(state)["answer"]
    assert out.abstained
    assert out.totals[0]["draft"] == 0
    assert out.totals[0]["evidence"] is None and out.totals[0]["difference"] is None


@pytest.mark.parametrize("field", ["draft", "difference", "evidence"])
def test_mismatched_claim_rejected(field):
    line = SimpleNamespace(cents=500, entered=0, difference=500, status="MISMATCH")
    answer = cp.Answer(
        plan=cp.Plan(intent="finance"),
        tools=["finance"],
        title="Review",
        next_step="Inspect",
        totals=[
            dict(line="1a", evidence=500, draft=0, difference=500, status="MISMATCH")
        ],
    )
    answer.totals[0][field] += 1
    with pytest.raises(HTTPException) as error:
        cp.validate(
            dict(answer=answer, context=SimpleNamespace(r={"lines": {"1a": line}}))
        )
    assert error.value.status_code == 409


def test_thread_and_proposal_revocation(firm, monkeypatch):
    monkeypatch.setattr(cp, "infer", lambda *_: cp.Plan(intent="draft"))
    p = login(firm, "prep")
    path = eng(firm) + "/copilot"
    body = {"question": "Draft a request about outstanding statements"}
    turn = write(p, path, json=body)
    other = path.replace("avery", "other")
    assert p.get(other).json() == []
    write(p, other, 404, json=dict(**body, thread=turn["thread"]))
    write(p, other + "/" + turn["id"] + "/confirm", 404)
    with engine.begin() as db:
        db.execute(
            t.assign.delete().where(
                t.assign.c.eng == eng(firm).split("/")[1],
                t.assign.c.actor == firm + "-prep",
            )
        )
    assert p.get(path).status_code == 404
    write(p, path + "/" + turn["id"] + "/confirm", 404)
    assert not login(firm).get("requests").json()


def test_no_sources_no_totals(firm, monkeypatch):
    monkeypatch.setattr(cp, "infer", lambda *_: cp.Plan(intent="finance"))
    p = login(firm, "review")
    a = write(p, eng(firm) + "/copilot", json={"question": "Compare wages"})["answer"]
    assert a["abstained"] and not a["totals"] and not a["sources"]
