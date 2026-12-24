from alembic import context

from backend.app.db import engine
from backend.app.tables import meta

with engine.connect() as c:
    context.configure(connection=c, target_metadata=meta)
    with context.begin_transaction():
        context.run_migrations()
