from sqlalchemy.schema import CreateTable, CreateIndex
from sqlalchemy.dialects import postgresql
import app.models  # noqa
from app.core.database import Base
d = postgresql.dialect()
out = ["-- FraudShield : schéma PostgreSQL (généré depuis les modèles SQLAlchemy ; la référence reste Alembic).",
       "-- Pour appliquer : psql -U fraudshield -d fraudshield -f database/schema.sql", ""]
for t in Base.metadata.sorted_tables:
    out.append(str(CreateTable(t).compile(dialect=d)).strip() + ";")
    for ix in sorted(t.indexes, key=lambda i: i.name):
        out.append(str(CreateIndex(ix).compile(dialect=d)).strip() + ";")
    out.append("")
open("database/schema.sql", "w").write("\n".join(out))
print(len(Base.metadata.sorted_tables), "tables")
