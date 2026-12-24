"""Initialize only a positively identified private Green Ledger cluster."""

import os
from pathlib import Path

import psycopg
from psycopg import sql

if __name__ == "__main__":
    with psycopg.connect(
        host="127.0.0.1",
        port=os.environ["GL_PORT"],
        user="green",
        password=os.environ["GL_DB_PASSWORD"],
        dbname="postgres",
        autocommit=True,
    ) as c:
        directory = c.execute("show data_directory").fetchone()[0]
        if Path(directory).resolve() != Path("backend/.local/cluster").resolve():
            raise RuntimeError("foreign cluster")
        for name in ("green_development", "green_test"):
            if not c.execute(
                "select 1 from pg_database where datname=%s", (name,)
            ).fetchone():
                c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
                c.execute(
                    sql.SQL("ALTER DATABASE {} SET green.local = 'enabled'").format(
                        sql.Identifier(name)
                    )
                )
