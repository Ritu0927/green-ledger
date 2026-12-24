"""A stream per engagement. Stored bytes are immutable, projections are disposable."""

from threading import RLock
from typing import Protocol

from .models import Asset, Decision, Event, Link, ReturnEntry, Run
from .versions import compare


class Repository(Protocol):
    def load(self, key: str) -> tuple[str, ...]: ...
    def append(self, key: str, expected: int, event: str) -> None: ...


class Memory:
    def __init__(self):
        self.streams = {}
        self.lock = RLock()

    def load(self, key):
        return self.streams.get(key, ())

    def append(self, key, expected, event):
        with self.lock:
            stream = self.load(key)
            if len(stream) != expected:
                raise ValueError("stale revision")
            self.streams[key] = stream + (event,)


class State:
    def __init__(self, scope, stream):
        self.scope = scope
        self.assets = {}
        self.runs = {}
        self.observations = {}
        self.latest = {}
        self.links = []
        self.actions = {}
        self.accepted = {}
        self.conflicts = {}
        self.returns = {}
        self.events = {}
        for raw in stream:
            e = Event.model_validate_json(raw)
            if (
                e.engagement != scope.id
                or e.revision != len(self.events)
                or e.previous != next(reversed(self.events), None)
                or e.id in self.events
            ):
                raise ValueError("invalid stream")
            self.apply(e)

    @property
    def revision(self):
        return len(self.events)

    def accepted_values(self):
        from .models import AcceptedValue

        return tuple(
            AcceptedValue(
                decision=e.id,
                observation=e.payload.observation,
                version=v,
                field=k,
                value=e.payload.accepted,
            )
            for (v, k), e in self.accepted.items()
        )

    def value(self, v, k):
        if (v, k) in self.accepted:
            return self.accepted[v, k].payload.accepted
        o = self.latest.get((v, k))
        return o.normalized_value if o else None

    def values(self, v):
        return {k: self.value(v, k) for a, k in self.latest if a == v}

    def apply(self, e):
        p = e.payload
        if e.role == "system" and not isinstance(p, (Asset, Run)):
            raise PermissionError("professional required")
        if isinstance(p, Asset):
            if p.engagement != self.scope.id or p.id in self.assets:
                raise ValueError("asset scope or repeat")
            self.assets[p.id] = p
        elif isinstance(p, Run):
            if p.id in self.runs or p.asset not in self.assets:
                raise ValueError("unknown asset or repeated run")
            a = self.assets[p.asset]
            for o in p.fields:
                if (
                    o.observation_id in self.observations
                    or o.document_content_hash != a.digest
                    or o.predicted_document_type != a.form
                ):
                    raise ValueError("unbound observation")
                k = (
                    p.asset,
                    o.canonical_field_name
                    + (f"#{o.occurrence}" if o.occurrence else ""),
                )
                self.observations[o.observation_id] = (p.id, k, o)
                self.latest[k] = o
                if k in self.accepted and self.value(*k) != o.normalized_value:
                    self.conflicts[k] = o.observation_id
            self.runs[p.id] = p
        elif isinstance(p, Decision):
            k = p.version, p.field
            if (
                k not in self.latest
                or p.observation != self.latest[k].observation_id
                or p.original != self.latest[k].normalized_value
            ):
                raise ValueError("stale observation")
            prior = self.actions.get(k)
            if p.previous != (prior.id if prior else None):
                raise ValueError("decision chain")
            if (
                k in self.conflicts or (prior and prior.payload.action == "escalate")
            ) and e.role != "reviewer":
                raise PermissionError("reviewer required")
            if prior and (
                prior.payload.action,
                prior.payload.observation,
                prior.payload.accepted,
            ) == (p.action, p.observation, p.accepted):
                raise ValueError("repeated decision")
            if p.action == "retain":
                if k not in self.conflicts or p.accepted != self.value(*k):
                    raise ValueError("no conflicting decision")
            elif p.action in ("verify", "correct"):
                if p.accepted is None or (p.action == "verify") != (
                    p.original == p.accepted
                ):
                    raise ValueError("invalid accepted value")
                if (
                    self.latest[k].data_type in ("cents", "year")
                    and type(p.accepted) != int
                ):
                    raise ValueError("integer required")
                if self.latest[k].data_type == "text" and not isinstance(
                    p.accepted, str
                ):
                    raise ValueError("text required")
                self.accepted[k] = e
            else:
                if p.accepted != None or (p.action == "reopen" and not prior):
                    raise ValueError("invalid transition")
                if p.action in ("reject", "reopen"):
                    self.accepted.pop(k, None)
            if p.action not in ("escalate", "request"):
                self.conflicts.pop(k, None)
            self.actions[k] = e
        elif isinstance(p, Link):
            if e.role != "reviewer":
                raise PermissionError("reviewer required")
            a, b = p.source, p.target
            if a == b or not {a, b} <= self.assets.keys():
                raise ValueError("invalid edge")
            if any(
                self.assets[z].digest == self.assets[x].digest
                for x in (a, b)
                for z in list(self.assets)[: list(self.assets).index(x)]
            ):
                raise ValueError("link the primary asset")
            pair = compare(
                self.assets[a], self.assets[b], self.values(a), self.values(b)
            )
            if (
                pair.decision == "independent"
                or pair.decision == "exact"
                or any({a, b} == {l.source, l.target} for l in self.links)
            ):
                raise ValueError("incompatible link")
            if any(
                self.value(a, k) != self.value(b, k)
                for k in ["tax_year", "recipient_id", "issuer_id"]
                if self.value(a, k) != None and self.value(b, k) != None
            ):
                raise ValueError("identity mismatch")
            if p.kind == "supersedes" and (
                not self.assets[a].corrected
                or pair.decision not in ("conflict", "correction")
            ):
                raise ValueError("unmarked replacement")
            if p.kind in ("duplicate", "alternative") and pair.decision != "probable":
                raise ValueError("no equivalent evidence")
            chain = {}
            for link in [*self.links, p]:
                if link.kind == "independent":
                    continue
                old, new = (
                    (link.target, link.source)
                    if link.kind == "supersedes"
                    else (link.source, link.target)
                )
                if old in chain:
                    raise ValueError("two parents")
                chain[old] = new
                while new in chain:
                    if new == old:
                        raise ValueError("cycle")
                    new = chain[new]
            self.links.append(p)
        elif isinstance(p, ReturnEntry):
            self.returns[p.line] = p.cents
        self.events[e.id] = e


class Ledger:
    def __init__(self, scope, store=None):
        self.scope = scope
        self.store = store or Memory()

    def at(self, n=None):
        rows = self.store.load(self.scope.id)
        if n is not None and not 0 <= n <= len(rows):
            raise ValueError("revision")
        return State(self.scope, rows[:n])

    def post(
        self,
        id,
        payload,
        expected,
        actor="reader",
        role="system",
        reason="source import",
        timestamp=None,
    ):
        if not id.strip() or not actor.strip() or not reason.strip():
            raise ValueError("audit detail")
        s = self.at()
        if id in s.events:
            prior = s.events[id]
            if (prior.payload, prior.actor, prior.role, prior.reason) != (
                payload,
                actor,
                role,
                reason,
            ):
                raise ValueError("operation id reused")
            return prior
        if expected != s.revision:
            raise ValueError("stale revision")
        if isinstance(payload, Decision) and reason == "source import":
            raise ValueError("reason required")
        e = Event(
            id=id,
            engagement=self.scope.id,
            actor=actor,
            role=role,
            reason=reason,
            payload=payload,
            revision=expected,
            previous=next(reversed(s.events), None),
            **({"timestamp": timestamp} if timestamp else {}),
        )
        s.apply(e)
        self.store.append(self.scope.id, expected, e.model_dump_json())
        return e
