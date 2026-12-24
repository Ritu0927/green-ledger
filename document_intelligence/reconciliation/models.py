"""Operational contracts. Source observations retain the Phase 5/6 schema."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from ..native.contracts import Observation


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Engagement(Record):
    id: str
    client: str
    year: StrictInt
    owner_id: str | None = None
    expected: tuple[tuple[str, str], ...] = ()  # form, issuer identifier
    whole_dollars: bool = False


class Asset(Record):
    id: str
    digest: str = Field(pattern="^[0-9a-f]{64}$")
    form: Literal["W-2", "1099-INT"]
    corrected: bool = False
    engagement: str


class Run(Record):
    id: str
    asset: str
    provider: str
    version: str
    observed_at: datetime | None = None
    fields: tuple[Observation, ...]

    @model_validator(mode="after")
    def unique(self):
        if not self.fields or len(
            {(o.canonical_field_name, o.occurrence) for o in self.fields}
        ) != len(self.fields):
            raise ValueError("empty or repeated field")
        return self


class Decision(Record):
    version: str
    field: str
    observation: str
    action: Literal[
        "verify", "correct", "reject", "request", "escalate", "reopen", "retain"
    ]
    original: StrictInt | str | None
    accepted: StrictInt | str | None = None
    previous: str | None = None


class Link(Record):
    source: str
    target: str
    kind: Literal["supersedes", "duplicate", "alternative", "independent"]


class ReturnEntry(Record):
    line: str
    cents: StrictInt


class Event(Record):
    id: str
    engagement: str
    revision: int
    actor: str
    role: Literal["system", "preparer", "reviewer"]
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    reason: str
    payload: Asset | Run | Link | Decision | ReturnEntry
    previous: str | None = None


class Pair(Record):
    a: str
    b: str
    decision: str
    matches: tuple[str, ...]
    differences: tuple[str, ...]
    review: bool
    reason: str
    disposition: str


class Issue(Record):
    rule: str
    key: str
    evidence: tuple[str, ...]
    detail: str
    severity: str
    role: str
    block: str
    resolution: str


class Contribution(Record):
    version: str
    field: str
    observation: str | None
    accepted_by: str | None
    extracted: StrictInt | None
    accepted: StrictInt | None
    amount: StrictInt | None
    status: str
    reason: str


class Total(Record):
    line: str
    entries: tuple[Contribution, ...]
    cents: StrictInt | None
    display_cents: StrictInt | None
    entered: StrictInt | None
    difference: StrictInt | None
    status: str


class Version(Record):
    id: str
    issuer: str | None
    state: str
    assets: tuple[str, ...]
    replaces: tuple[str, ...]


class LogicalDocument(Record):
    id: str
    engagement: str
    versions: tuple[Version, ...]
    active: str | None


class AcceptedValue(Record):
    decision: str
    observation: str
    version: str
    field: str
    value: StrictInt | str
