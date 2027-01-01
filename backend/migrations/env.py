from alembic import context

from app.database import Settings, database_engine
from app.models import Base

engine = database_engine(Settings(), migrate=True)
try:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
