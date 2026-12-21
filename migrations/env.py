from alembic import context
from packages.core.db import engine

with engine.connect() as conn:
    context.configure(connection=conn)
    with context.begin_transaction():
        current=context.get_context().get_current_revision()
        if (current and conn.exec_driver_sql("SELECT current_schema()").scalar()=="public"
                and context.get_revision_argument()!=current):
            from packages.core.ops.recovery import snapshot
            snapshot(conn,"migration")
        context.run_migrations()
