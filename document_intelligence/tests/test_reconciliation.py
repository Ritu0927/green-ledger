import hashlib
import json
from itertools import permutations
from pathlib import Path

import pytest
from pydantic import ValidationError

from document_intelligence.native.contracts import Observation
from document_intelligence.reconciliation.demo import demo
from document_intelligence.reconciliation.finance import history, reconcile, rounded
from document_intelligence.reconciliation.lineage import Edge, graph
from document_intelligence.reconciliation.models import (
    Asset,
    Decision,
    Engagement,
    Link,
    ReturnEntry,
    Run,
)
from document_intelligence.reconciliation.service import Ledger, State
from document_intelligence.reconciliation.versions import compare


def ledger(**kwargs):
    return Ledger(Engagement(id="test", client="Fiction", year=2025, **kwargs))


def post(b, p, role="system", reason="test", id=None):
    n = b.at().revision
    return b.post(id or str(n), p, n, "unit", role, reason)


def submit(
    b,
    v,
    amount=100,
    account="one",
    issuer="bank",
    owner="person",
    corrected=False,
    digest=None,
    year=2025,
    form="1099-INT",
    run=None,
    region=True,
):
    digest = hashlib.sha256((digest or v).encode()).hexdigest()
    if not run:
        post(
            b,
            Asset(
                id=v, form=form, engagement="test", digest=digest, corrected=corrected
            ),
        )
    rid = run or "run" + v
    fields = []
    for key, val in {
        "issuer_id": issuer,
        "issuer_name": issuer,
        "recipient_id": owner,
        "recipient": "Test",
        "tax_year": year,
        "account": account,
        "wages" if form == "W-2" else "interest": amount,
        "federal": 10,
        "exempt": 12,
    }.items():
        fields.append(
            Observation(
                observation_id=rid + key,
                extraction_run_id=rid,
                document_content_hash=digest,
                provider_name="fixture",
                provider_version="1",
                predicted_document_type=form,
                canonical_field_name=key,
                occurrence=0,
                detected_label=key,
                detected_box_number=None,
                label_box=None,
                raw_value=str(val),
                normalized_value=val,
                data_type="year"
                if key == "tax_year"
                else "text"
                if isinstance(val, str)
                else "cents",
                page_number=1,
                bounding_box=(1, 2, 3, 4) if region else None,
                source_text=str(val),
                extraction_method="test",
                candidate_score=0,
                alternative_candidates=[],
                extraction_status="EXTRACTED",
                validation_flags=[],
                review_required=False,
                review_reason=None,
            )
        )
    post(b, Run(id=rid, asset=v, provider="fixture", version="1", fields=fields))


def act(b, action, value=None, v="a", role="preparer"):
    s = b.at()
    k = v, "interest"
    o = s.latest[k]
    return post(
        b,
        Decision(
            version=v,
            field=k[1],
            observation=o.observation_id,
            original=o.normalized_value,
            action=action,
            accepted=value,
            previous=s.actions[k].id if k in s.actions else None,
        ),
        role,
    )


def total(b, line="2b"):
    return reconcile(b.at())["lines"][line]


def rules(b):
    return [i.rule for i in reconcile(b.at())["issues"].values()]


def link(b, a, c, kind):
    return post(b, Link(source=a, target=c, kind=kind), "reviewer")


@pytest.mark.parametrize("order", list(permutations("abc")))
def test_order_and_zero(order):
    b = ledger()
    for t in order:
        submit(b, t, 0 if t == "c" else 111, account=t)
    assert total(b).cents == 222 and len(total(b).entries) == 3
    assert total(b, "2a").cents == 36 and total(b, "INT-withheld").cents == 30


def test_employers():
    b = ledger()
    for t in "ab":
        submit(b, t, issuer=t, form="W-2")
    assert total(b, "1a").cents == 200 and total(b, "25a").cents == 20


def test_repeat_and_resubmission():
    b = ledger()
    submit(b, "a")
    submit(b, "b", 123, corrected=True)
    submit(b, "c", digest="a")
    submit(b, "d", 123, digest="b", corrected=True)
    assert total(b).cents == 123 and rules(b).count("X08") == 2
    assert reconcile(b.at())["changes"]["a"]["interest"] == (100, 123)


def test_alternate():
    b = ledger()
    submit(b, "a")
    submit(b, "b")
    assert total(b).status == "DUPLICATE_CONFLICT" and total(b).cents is None
    assert rules(b).count("X09") == 1
    link(b, "b", "a", "alternative")
    assert total(b).cents == 100


def test_conflict_separate():
    b = ledger()
    submit(b, "a")
    submit(b, "b", 102)
    assert total(b).cents is None
    link(b, "a", "b", "independent")
    assert total(b).cents == 202


def test_correction_first():
    b = ledger()
    submit(b, "b", 140, corrected=True)
    assert total(b).status == "VERSION_CONFLICT"
    submit(b, "a")
    assert total(b).cents == 140


def test_conflicting_corrections():
    b = ledger()
    submit(b, "a")
    submit(b, "b", 122, corrected=True)
    submit(b, "c", 125, corrected=True)
    assert total(b).cents is None
    link(b, "c", "b", "supersedes")
    assert total(b).cents == 125
    with pytest.raises(ValueError):
        link(b, "b", "c", "supersedes")


def test_cycle():
    b = ledger()
    for i, t in enumerate("abc"):
        submit(b, t, 100 + i, corrected=True)
    link(b, "b", "a", "supersedes")
    link(b, "c", "b", "supersedes")
    with pytest.raises(ValueError):
        link(b, "a", "c", "supersedes")


def test_isolation():
    b = ledger()
    submit(b, "a")
    a = b.at().assets["a"]
    foreign = a.model_copy(update={"engagement": "another"})
    with pytest.raises(ValueError):
        post(b, foreign)
    with pytest.raises(ValueError):
        compare(a, foreign, {}, {})
    with pytest.raises(ValueError):
        link(b, "a", "unknown", "duplicate")
    with pytest.raises(ValueError):
        State(b.scope.model_copy(update={"id": "foreign"}), b.store.load("test"))


def test_year():
    b = ledger()
    submit(b, "a", year=2024)
    assert total(b).cents is None and "X10" in rules(b)


def test_incomplete():
    b = ledger(expected=(("1099-INT", "other"),))
    submit(b, "a", region=False)
    assert total(b).status == "INCOMPLETE_EVIDENCE" and {"X18", "X01"} <= set(rules(b))


def test_owner():
    b = ledger(owner_id="primary")
    submit(b, "a", owner="other")
    assert total(b).status == "OWNERSHIP_CONFLICT" and "X07" in rules(b)
    b = ledger()
    submit(b, "a")
    submit(b, "b", account="two", owner="other")
    assert total(b).cents is None
    b = ledger()
    submit(b, "a", owner=None)
    assert "X06" in rules(b)


@pytest.mark.parametrize(
    "n,d",
    [
        (0, 0),
        (49, 0),
        (50, 100),
        (150, 200),
        (-50, -100),
        (1000000000000050, 1000000000000100),
    ],
)
def test_rounding(n, d):
    assert rounded(n, True) == d and rounded(n, False) == n
    with pytest.raises(ValidationError):
        ReturnEntry(line="2b", cents=2.55)


def test_return():
    b = ledger(whole_dollars=True)
    submit(b, "a", 150)
    assert total(b).status == "UNAVAILABLE"
    post(b, ReturnEntry(line="2b", cents=100), "preparer")
    assert total(b).difference == 100 and "X22" in rules(b)
    post(b, ReturnEntry(line="2b", cents=200), "preparer")
    assert total(b).status == "MATCHED" and "X22" not in rules(b)


def test_verified_replacement():
    b = ledger()
    submit(b, "a")
    act(b, "verify", 100)
    submit(b, "b", 140, corrected=True)
    assert total(b).status == "PENDING_REVIEW" and total(b).cents is None
    act(b, "verify", 140, "b", "reviewer")
    assert total(b).cents == 140 and "X11" not in rules(b)


def test_preserve():
    b = ledger()
    submit(b, "a")
    e = act(b, "correct", 121)
    submit(b, "a", 121, run="agree")
    assert "X20" not in rules(b)
    for r in ["conflict", "again"]:
        submit(b, "a", 122, run=r)
    assert rules(b).count("X20") == 1 and total(b).cents == 121
    with pytest.raises(PermissionError):
        act(b, "retain", 121)
    act(b, "retain", 121, role="reviewer")
    assert "X20" not in rules(b)
    submit(b, "a", 133, run="changed")
    assert any("X20" in key and what == "reopened" for n, key, what in history(b))
    assert b.at(e.revision + 1).value("a", "interest") == 121
    assert b.at(2).value("a", "interest") == 100


def test_graph():
    b = ledger()
    submit(b, "a")
    e = act(b, "correct", 99)
    s = b.at()
    g = graph(s, reconcile(s))
    assert "decision:" + e.id in g.trace("return:2b")
    assert "return:2b" in g.trace("asset:a", False)
    with pytest.raises(ValueError):
        g.connect("return:2b", Edge.run, "asset:a")
    with pytest.raises(ValueError):
        g.connect("orphan", Edge.run, "asset:a")


@pytest.mark.parametrize("action", ["reject", "request", "escalate", "reopen"])
def test_hold(action):
    b = ledger()
    submit(b, "a")
    act(b, "verify", 100)
    act(b, action)
    assert total(b).cents is None and "X18" in rules(b)
    if action == "escalate":
        with pytest.raises(PermissionError):
            act(b, "verify", 100)
    act(b, "verify", 100, role="reviewer")
    assert total(b).cents == 100


def test_stale_and_retry():
    b = ledger()
    submit(b, "a")
    with pytest.raises(PermissionError):
        act(b, "correct", 150, role="system")
    e = act(b, "correct", 121)
    assert b.post(e.id, e.payload, e.revision, e.actor, e.role, e.reason) == e
    assert b.at().revision == 3
    with pytest.raises(ValueError):
        b.post("next", e.payload, e.revision, e.actor, e.role, e.reason)
    with pytest.raises(ValueError):
        b.post(e.id, e.payload, 3, "other", e.role, e.reason)
    with pytest.raises(ValueError):
        b.store.append("test", 2, "bad")
    with pytest.raises(ValueError):
        post(b, e.payload, "reviewer")


@pytest.mark.parametrize("mode", ["native", "scan", "combined", "mixed"])
def test_demo(mode):
    if not Path("data/ocr-v1/raw/avery/hybrid.jsonl").exists():
        pytest.skip("local Avery provider artifacts")
    b, frames, _ = demo(mode)
    expected = json.loads(
        Path("docs/document-intelligence/sample/avery.json").read_text()
    )["stages"][-1]
    for frame in frames[-2:]:
        assert frame["lines"]["1a"]["cents"] == expected["wages"]
        assert frame["lines"]["2b"]["cents"] == expected["interest"]
        assert (
            frame["lines"]["2b"]["display_cents"]
            == 100 * expected["rounded_interest_dollars"]
        )
    assert any(i["rule"] == "X20" for i in frames[-2]["issues"])
    assert "X20" not in rules(b)


def test_no_duplicated_request():
    b = ledger()
    submit(b, "a")
    act(b, "request")
    with pytest.raises(ValueError):
        act(b, "request")
    assert rules(b).count("X18") == 1


def test_fake_run_rejected():
    b = ledger()
    submit(b, "a")
    with pytest.raises(ValueError):
        submit(b, "a", run="fake", digest="b")
    with pytest.raises(ValueError):
        submit(b, "a", run="runa")
    assert total(b).cents == 100


def test_no_approval_from_agreement():
    from document_intelligence.reconciliation.review_policy import classify

    b = ledger()
    submit(b, "a")
    o = b.at().latest["a", "interest"].model_dump()
    o.update(review_required=True, validation_flags=["weak word"])
    r = dict(
        observations=[o],
        evidence_runs=[dict(observations=[o]), dict(observations=[o])],
        warnings=[],
    )
    assert classify(r, "C")["interest", 0] == 1
    assert classify(r, "B")["interest", 0] == 3
    r["evidence_runs"][1]["observations"] = [dict(o, bounding_box=[5, 6, 7, 8])]
    assert classify(r, "C")["interest", 0] == 3
    assert not b.at().accepted


@pytest.mark.parametrize("part", ["original", "dev"])
def test_review_denominators(part):
    if not Path("data/ocr-v1/raw/dev/hybrid.jsonl").exists():
        pytest.skip("optional local replay")
    from document_intelligence.reconciliation.audit import audit
    from document_intelligence.reconciliation.policy_report import compare

    counts = audit(part)
    assert counts["fp"] == counts["blank_flags"] + counts["correct_flags"]
    runs = compare(part)
    for m in runs.values():
        c = m["counts"]
        assert sum(c[k] for k in ["tp", "fp", "tn", "fn"]) == m["slots"]
        assert (
            sum(c[k] for k in ["doc_tp", "doc_fp", "doc_tn", "doc_fn"])
            == m["documents"]
        )
    assert runs["A2"]["counts"]["tp"] == counts["tp"]
    assert (
        runs["C2"]["counts"]["missed_missing"]
        == runs["C2"]["counts"]["missed_wrong"]
        == 0
    )


def test_two_experiments(tmp_path, monkeypatch):
    if not Path("data/ocr-v1/raw/original/hybrid.jsonl").exists():
        pytest.skip("optional local replay")
    from document_intelligence.reconciliation import evaluator

    monkeypatch.setattr(evaluator, "OUT", tmp_path)
    result = evaluator.run()
    for experiment in result.values():
        c = experiment["counts"]
        assert c["included"] == c["traced"] == c["hit"]
        assert c["selected"] <= c["corrections"]
        assert c["lines"] + c["empty_lines"] == 70
        assert c["spurious"] == 0 and c["expected"] == 89
        assert experiment["exact"]["hit"] == 7


def test_repeated_event_does_not_mutate():
    b = ledger()
    submit(b, "a")
    s = b.at()
    s.latest["a", "interest"].normalized_value = 800
    assert b.at().value("a", "interest") == 100
    with pytest.raises(ValueError):
        b.at(-1)


def test_economic_versions():
    from document_intelligence.reconciliation.versions import documents

    b = ledger()
    submit(b, "a")
    submit(b, "copy", digest="a")
    act(b, "correct", 109)
    submit(b, "b", 150, corrected=True)
    s = b.at()
    docs = documents(s, reconcile(s))
    assert len(docs) == 1 and docs[0].active == "b" and len(docs[0].versions) == 2
    assert docs[0].versions[0].assets == ("a", "copy")
    assert s.accepted_values()[0].value == 109


def test_competing_writes():
    from concurrent.futures import ThreadPoolExecutor

    b = ledger()
    submit(b, "a")

    def write(i):
        try:
            b.post(
                str(i + 20),
                ReturnEntry(line="2b", cents=i),
                2,
                "user",
                "preparer",
                "independent entry",
            )
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(write, [10, 11])) == 1
    assert b.at().revision == 3
