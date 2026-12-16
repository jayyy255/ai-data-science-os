from sqlalchemy import inspect, text
from database.models import Base

SCHEMA_LOCK = 7_441_002   # any constant; Postgres advisory locks are keyed by number


def initialize_database(engine):
    """Create tables and add missing fields to older local installations.

    Several replicas (API pods, worker pods) start at once; on Postgres an advisory lock makes them
    take turns, so two processes never race to create the same table.
    """
    if engine.dialect.name == 'postgresql':
        with engine.connect() as lock:
            lock.execute(text('SELECT pg_advisory_lock(:key)'), {'key': SCHEMA_LOCK})
            try:
                _migrate(engine)
            finally:
                lock.execute(text('SELECT pg_advisory_unlock(:key)'), {'key': SCHEMA_LOCK})
                lock.commit()
    else:
        _migrate(engine)


def _migrate(engine):
    Base.metadata.create_all(bind=engine)
    for table in Base.metadata.sorted_tables:
        existing = {column['name'] for column in inspect(engine).get_columns(table.name)}
        for column in table.columns:
            if column.name not in existing:
                column_type = column.type.compile(dialect=engine.dialect)
                with engine.begin() as migration:
                    migration.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {column_type}'))
