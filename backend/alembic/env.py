from alembic import context

from app.core.config import get_settings
from app.core.database import Base, make_engine
import app.models  # noqa: F401  (enregistre les tables)

target_metadata = Base.metadata


def run_migrations_online() -> None:
    engine = make_engine(get_settings().database_url)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, compare_type=True,
                          render_as_batch=conn.dialect.name == "sqlite")
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
