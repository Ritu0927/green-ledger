"""PostgreSQL read models. Composite foreign keys enforce the custody boundary."""

from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

meta = MetaData()


def uid():
    return uuid4().hex


def col(name, t=String, **kw):
    return Column(name, t, nullable=False, **kw)


def opt(name, t=String):
    return Column(name, t)


def ref(name, target):
    return Column(name, String, ForeignKey(target + ".id"), nullable=False, index=True)


def stamp(name="created"):
    return col(name, DateTime(timezone=True), server_default=func.now())


def number(name):
    return col(name, Integer, server_default="0")


def tab(name, *fields):
    return Table(
        name,
        meta,
        Column("id", String, primary_key=True, default=uid),
        *fields,
        stamp(),
    )


def fk(a, b, table):
    return ForeignKeyConstraint([a, b], [table + ".id", table + "." + b])


def tenant(name, *fields):
    return tab(name, ref("firm", "firms"), *fields, UniqueConstraint("id", "firm"))


def scoped(name, *fields):
    return tab(name, ref("eng", "engagements"), *fields, UniqueConstraint("id", "eng"))


firms = tab("firms", col("name"))
users = tenant(
    "users",
    col("email", unique=True),
    col("password"),
    col("role"),
    col("active", Boolean, server_default="true"),
    CheckConstraint("role in ('client','preparer','reviewer','admin')"),
)
sessions = tab(
    "sessions",
    ref("actor", "users"),
    col("csrf"),
    col("expires", DateTime(timezone=True)),
)
limits = tab("limits", number("attempts"), stamp("since"))
clients = tenant(
    "clients",
    col("name"),
    col("owner"),
    number("revision"),
    UniqueConstraint("firm", "owner"),
)
eng = tenant(
    "engagements",
    col("client"),
    fk("client", "firm", "clients"),
    col("year", Integer),
    number("revision"),
    col("status", server_default="OPEN"),
    col("survey", JSONB, server_default="{}"),
    CheckConstraint("year between 2000 and 2099 and revision>=0"),
    CheckConstraint("status in ('OPEN','CLOSED')"),
    UniqueConstraint("client", "year"),
)
assign = tenant(
    "assignments",
    col("actor"),
    col("eng"),
    fk("actor", "firm", "users"),
    fk("eng", "firm", "engagements"),
    UniqueConstraint("actor", "eng"),
)
requirements = scoped(
    "requirements",
    col("form"),
    col("issuer"),
    col("label"),
    opt("account"),
    CheckConstraint("form in ('W-2','1099-INT')"),
    UniqueConstraint(
        "eng", "form", "issuer", "account", postgresql_nulls_not_distinct=True
    ),
)
docs = scoped(
    "documents",
    col("digest"),
    col("name"),
    col("size", Integer),
    col("pages", Integer),
    col("object_key", unique=True),
    col("submitted_by"),
    CheckConstraint("size>0 and pages between 1 and 12"),
)
Index("document_identity", docs.c.eng, docs.c.digest)
jobs = scoped(
    "jobs",
    col("document"),
    fk("document", "eng", "documents"),
    col("state", server_default="QUEUED"),
    number("attempts"),
    opt("lease", DateTime(timezone=True)),
    opt("claim"),
    opt("error"),
    opt("duration_ms", Integer),
    opt("wait_ms", Integer),
    stamp("available"),
    CheckConstraint(
        "state in ('QUEUED','RETRY_PENDING','PROCESSING','COMPLETED','FAILED','CANCELLED') and attempts between 0 and 3"
    ),
)
Index("jobs_schedule", jobs.c.state, jobs.c.available)
Index(
    "active_job",
    jobs.c.document,
    unique=True,
    postgresql_where=text("state in ('QUEUED','PROCESSING','RETRY_PENDING')"),
)
heartbeats = tab("heartbeats", stamp("seen"))
events = scoped(
    "events",
    col("revision", Integer),
    col("kind"),
    col("actor"),
    col("record", JSONB),
    UniqueConstraint("eng", "revision"),
    CheckConstraint("revision>=0"),
)
runs = scoped(
    "runs",
    col("document"),
    fk("document", "eng", "documents"),
    col("job", unique=True),
    fk("job", "eng", "jobs"),
    col("provider"),
    col("version"),
    col("duration_ms", Integer),
    col("route", JSONB),
    col("evidence", JSONB),
)
obs = scoped(
    "observations",
    col("run"),
    fk("run", "eng", "runs"),
    col("document"),
    fk("document", "eng", "documents"),
    col("field"),
    col("occurrence", Integer),
    opt("cents", BigInteger),
    col("proposal", JSONB),
    UniqueConstraint("run", "field", "occurrence"),
)
Index("obs_history", obs.c.document, obs.c.field)
decisions = scoped(
    "decisions",
    col("event", unique=True),
    fk("event", "eng", "events"),
    col("observation"),
    fk("observation", "eng", "observations"),
    col("actor"),
    col("action"),
    opt("accepted_cents", BigInteger),
    col("reason", Text),
)
entries = scoped(
    "return_entries",
    col("event", unique=True),
    fk("event", "eng", "events"),
    col("actor"),
    col("line"),
    col("cents", BigInteger),
    col("reason", Text),
    col("revision", Integer),
    UniqueConstraint("eng", "revision"),
)
tasks = scoped(
    "tasks",
    col("issue_key"),
    col("rule"),
    col("status"),
    col("detail", JSONB),
    opt("assigned_to"),
    opt("note", Text),
    UniqueConstraint("eng", "issue_key"),
    CheckConstraint("status in ('OPEN','ESCALATED','RESOLVED')"),
)
audit = scoped(
    "audit",
    col("actor"),
    col("kind"),
    col("target"),
    col("request"),
    opt("detail", Text),
)
Index("timeline", audit.c.eng, audit.c.created)
operations = tab(
    "operations",
    ref("actor", "users"),
    col("key"),
    col("fingerprint"),
    col("result", JSONB),
    UniqueConstraint("actor", "key"),
)
requests = scoped(
    "information_requests",
    col("task"),
    fk("task", "eng", "tasks"),
    ref("author", "users"),
    col("message", Text),
    col("status", server_default="PENDING"),
    number("revision"),
    CheckConstraint("status in ('PENDING','ANSWERED','CLOSED')"),
)
Index(
    "one_pending_request",
    requests.c.task,
    unique=True,
    postgresql_where=text("status!='CLOSED'"),
)
replies = scoped(
    "replies",
    col("request", unique=True),
    fk("request", "eng", "information_requests"),
    ref("author", "users"),
    col("message", Text),
)

intake_history = scoped(
    "intake_history",
    ref("author", "users"),
    col("revision", Integer),
    col("snapshot", JSONB),
    UniqueConstraint("eng", "revision"),
)
stages = scoped(
    "review_stages",
    ref("author", "users"),
    col("revision", Integer),
    col("ledger_revision", Integer),
    col("stage"),
    col("reason"),
    UniqueConstraint("eng", "revision"),
    CheckConstraint("stage in ('REVIEW','CHANGES','APPROVED')"),
)

turns = scoped(
    "copilot_turns",
    ref("actor", "users"),
    col("thread"),
    col("question", Text),
    col("answer", JSONB),
    col("snapshot"),
    opt("sent"),
)
Index("private_threads", turns.c.eng, turns.c.actor, turns.c.created)
