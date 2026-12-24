from contextvars import ContextVar

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from .config import DB, URL_LOCAL

engine = create_engine(
    URL_LOCAL,
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"connect_timeout": 4},
)
counter = ContextVar("queries", default=None)


@event.listens_for(engine, "connect")
def check(conn, record):
    with conn.cursor() as cur:
        cur.execute("select current_database(),current_setting('green.local',true)")
        if cur.fetchone() != (DB, "enabled"):
            raise RuntimeError("unrecognized database")
    conn.rollback()


@event.listens_for(engine, "before_cursor_execute")
def count(*args):
    item = counter.get()
    if item is not None:
        item[0] += 1


def tx():
    with Session(engine) as session:
        try:
            with session.begin():
                yield session
        except BaseException:
            for file in session.info.get("pending", []):
                file.unlink(missing_ok=True)
            raise
