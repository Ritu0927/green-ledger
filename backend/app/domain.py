"""Transaction-scoped adapter. Monetary arithmetic lives only in Phase 7."""

import json
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from document_intelligence.reconciliation.finance import reconcile
from document_intelligence.reconciliation.models import (
    Asset,
    Engagement,
    Event,
    Issue,
    Run,
)
from document_intelligence.reconciliation.review_policy import classify
from document_intelligence.reconciliation.service import Ledger

from . import tables as t


def now():
    return datetime.now(UTC)


def record(db, eng, actor, kind, target, detail=None):
    db.execute(
        t.audit.insert().values(
            eng=eng,
            actor=actor,
            kind=kind,
            target=target,
            request=db.info.get("request", "worker"),
            detail=detail,
        )
    )


class Postgres:
    def __init__(self, db, key):
        self.db = db
        self.key = key

    def load(self, key):
        if key != self.key:
            raise ValueError("scope")
        rows = self.db.scalars(
            select(t.events.c.record)
            .where(t.events.c.eng == key)
            .order_by(t.events.c.revision)
        )
        return tuple(json.dumps(r) for r in rows)

    def append(self, key, expected, event):
        e = Event.model_validate_json(event)
        if key != self.key or e.engagement != key or e.revision != expected:
            raise ValueError("scope")
        if (
            self.db.execute(
                update(t.eng)
                .where(t.eng.c.id == key, t.eng.c.revision == expected)
                .values(revision=expected + 1)
            ).rowcount
            != 1
        ):
            raise ValueError("stale")
        kind = type(e.payload).__name__
        self.db.execute(
            t.events.insert().values(
                id=e.id,
                eng=key,
                revision=expected,
                kind=kind,
                actor=e.actor,
                record=e.model_dump(mode="json"),
            )
        )
        record(self.db, key, e.actor, kind, e.id, e.reason)


def book(db, key):
    row = (
        db.execute(
            select(t.eng, t.clients.c.owner)
            .join(t.clients, t.clients.c.id == t.eng.c.client)
            .where(t.eng.c.id == key)
        )
        .mappings()
        .one()
    )
    req = db.execute(
        select(t.requirements.c.form, t.requirements.c.issuer).where(
            t.requirements.c.eng == key, t.requirements.c.account.is_(None)
        )
    ).all()
    return Ledger(
        Engagement(
            id=key,
            client=row.client,
            owner_id=row.owner,
            year=row.year,
            expected=tuple(map(tuple, req)),
        ),
        Postgres(db, key),
    )


def review_signals(db, s, result):
    """Merge quality issues into existing field tasks without changing financial outcomes."""
    for run in s.runs.values():
        if result["state"][run.asset] != "active" or not any(
            o.review_required for o in run.fields
        ):
            continue
        fields = [o.model_dump(mode="json") for o in run.fields]
        evidence = db.scalar(
            select(t.runs.c.evidence).where(
                t.runs.c.id == run.id, t.runs.c.eng == s.scope.id
            )
        )
        if evidence is None:
            continue
        levels = classify(
            dict(observations=fields, evidence_runs=evidence, warnings=[]), "C"
        )
        for o in run.fields:
            name = o.canonical_field_name
            level = levels.get((name, o.occurrence), 0)
            k = (run.asset, name + (f"#{o.occurrence}" if o.occurrence else ""))
            if level < 2 or k in s.accepted or s.latest.get(k) != o:
                continue
            key = s.scope.id + ":X18:" + "/".join(k)
            result["issues"].setdefault(
                key,
                Issue(
                    key=key,
                    rule="X18",
                    detail=o.review_reason or "Check extracted field",
                    evidence=(run.asset, o.observation_id),
                    role="preparer",
                    severity="H" if level == 3 else "M",
                    block="field" if level == 3 else "review",
                    resolution="Compare the reading to the statement",
                ),
            )


def project(db, key, save=False):
    s = book(db, key).at()
    req = t.requirements.c
    accounts = db.execute(
        select(req.form, req.issuer, req.account).where(
            req.eng == key, req.account.is_not(None)
        )
    ).all()
    result = reconcile(s, expected_accounts=accounts)
    if save:
        review_signals(db, s, result)
        existing = dict(
            db.execute(
                select(t.tasks.c.issue_key, t.tasks.c.status).where(
                    t.tasks.c.eng == key
                )
            ).all()
        )
        active = set()
        for k, i in result["issues"].items():
            active.add(k)
            if i.rule == "X08" and existing.get(k) == "RESOLVED":
                continue
            if k not in existing or existing[k] == "RESOLVED":
                record(db, key, "system", i.rule, k, i.detail)
            stmt = insert(t.tasks).values(
                eng=key,
                issue_key=k,
                status="OPEN",
                rule=i.rule,
                detail=i.model_dump(mode="json"),
            )
            db.execute(
                stmt.on_conflict_do_update(
                    index_elements=["eng", "issue_key"],
                    set_={"detail": stmt.excluded.detail},
                ).execution_options()
            )
        db.execute(
            update(t.tasks)
            .where(
                t.tasks.c.eng == key,
                t.tasks.c.issue_key.in_(active),
                t.tasks.c.rule != "X08",
                t.tasks.c.status == "RESOLVED",
            )
            .values(status="OPEN", assigned_to=None, note=None)
        )
        db.execute(
            update(t.tasks)
            .where(t.tasks.c.eng == key, t.tasks.c.issue_key.not_in(active))
            .values(status="RESOLVED")
        )
        for k, status in existing.items():
            if k not in active and status != "RESOLVED":
                record(db, key, "system", "resolved", k)
    return s, result


def persist(db, doc, job, r, corrected, elapsed):
    key = doc.eng
    if r["document_content_hash"] != doc.digest:
        raise ValueError("digest mismatch")
    ledger = book(db, key)
    s = ledger.at()
    if doc.id not in s.assets:
        ledger.post(
            t.uid(),
            Asset(
                id=doc.id,
                digest=doc.digest,
                form=r["predicted_document_type"],
                corrected=corrected,
                engagement=key,
            ),
            s.revision,
        )
    run = Run(
        id=r["extraction_run_id"],
        asset=doc.id,
        provider=r["provider_name"],
        version=r["provider_version"],
        observed_at=now(),
        fields=r["observations"],
    )
    ledger.post(t.uid(), run, ledger.at().revision)
    db.execute(
        t.runs.insert().values(
            id=run.id,
            document=doc.id,
            eng=key,
            job=job,
            provider=run.provider,
            version=run.version,
            duration_ms=elapsed,
            route=r["history"],
            evidence=r["evidence_runs"],
        )
    )
    db.execute(
        t.obs.insert(),
        [
            {
                "id": o.observation_id,
                "eng": key,
                "document": doc.id,
                "run": run.id,
                "field": o.canonical_field_name,
                "occurrence": o.occurrence,
                "cents": o.normalized_value if o.data_type == "cents" else None,
                "proposal": o.model_dump(mode="json"),
            }
            for o in run.fields
        ],
    )
    project(db, key, True)
