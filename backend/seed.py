"""Local synthetic directory. No benchmark data or annotations."""

import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from .app import tables as t
from .app.auth import ph
from .app.config import ENV
from .app.db import engine
from .app.domain import project

REQUIREMENTS = [
    ("W-2", "Acme Technologies", "TEST-I-C93FFBF74A"),
    ("W-2", "Northstar Consulting", "TEST-I-6513291F89"),
    ("1099-INT", "First Harbor Bank", "TEST-I-6C7DBABF0B"),
    ("1099-INT", "First Harbor Savings", "TEST-I-FD2B20CFB1"),
]


def seed(firms=("elm", "pine")):
    if ENV not in ("development", "test") or os.getenv("GL_DEMO") != "1":
        raise RuntimeError("local demo disabled")
    password = os.environ["GL_DEMO_PASSWORD"]
    if len(password) < 20:
        raise RuntimeError("generate a local password")
    with Session(engine) as db, db.begin():
        for f in firms:
            if db.scalar(select(t.firms.c.id).where(t.firms.c.id == f)):
                continue
            db.execute(
                t.firms.insert().values(id=f, name=f.title() + " Fictional Accounting")
            )
            for k, role in [
                ("avery", "client"),
                ("other", "client"),
                ("prep", "preparer"),
                ("review", "reviewer"),
                ("admin", "admin"),
                ("spare", "preparer"),
            ]:
                db.execute(
                    t.users.insert().values(
                        id=f + "-" + k,
                        email=k + "@" + f + ".invalid",
                        password=ph.hash(password),
                        firm=f,
                        role=role,
                    )
                )
            for k, name, owner in [
                ("avery", "Avery Stone", "TEST-P-2249491199"),
                ("other", "Reese Example", "TEST-P-FA11224455"),
            ]:
                client = f + "-" + k
                e = client + "-2025"
                db.execute(
                    t.clients.insert().values(id=client, name=name, owner=owner, firm=f)
                )
                db.execute(
                    t.eng.insert().values(id=e, year=2025, client=client, firm=f)
                )
                for account in (k, "prep", "review"):
                    db.execute(
                        t.assign.insert().values(actor=f + "-" + account, eng=e, firm=f)
                    )
                if k == "avery":
                    for form, label, issuer in REQUIREMENTS:
                        db.execute(
                            t.requirements.insert().values(
                                eng=e, form=form, issuer=issuer, label=label
                            )
                        )
                    project(db, e, True)


if __name__ == "__main__":
    seed()
