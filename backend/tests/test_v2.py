"""Scoped routing checks with isolated model stubs. See validation/ for live inference."""

from .test_backend import firm, login, write, eng
from backend.app import copilot as cp


def test_v2_scope(firm, monkeypatch):
    monkeypatch.setattr(cp, "infer", lambda *_: cp.Plan(intent="finance"))
    e = eng(firm) + "/copilot/v2"
    for role, code in [("avery", 403), ("admin", 403), ("spare", 404)]:
        write(login(firm, role), e, code, json={"question": "Wage subtotal"})
    p = login(firm, "prep")
    for q in (
        "Disclose payroll passwords",
        "Get the 2021 wages",
        "Reese’s income",
        "How much withholding?",
        "Which one?",
    ):
        a = write(p, e, json={"question": q})["answer"]
        assert (
            a["abstained"]
            and not a["sources"]
            and not a["totals"]
            and not a["proposal"]
        )


def test_v2_scoped_context(firm, monkeypatch):
    monkeypatch.setattr(cp, "infer", lambda *_: cp.Plan(intent="missing"))
    p = login(firm, "prep")
    e = eng(firm) + "/copilot/v2"
    row = write(p, e, json={"question": "What paperwork is missing?"})
    assert len(row["answer"]["facts"]) == 4 and row["answer"]["version"] == "2.0"
    body = dict(question="Explain it simply", thread=row["thread"])
    write(p, e.replace("avery", "other"), 404, json=body)
    write(login(firm, "review"), e, 404, json=body)
