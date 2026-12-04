import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.update({"DATABASE_URL": f"sqlite:///{_tmp}/test.db", "SECRET_KEY": "t" * 40, "APP_ENV": "test",
                   "AUTO_MIGRATE": "false", "ENABLE_BACKGROUND_JOBS": "false", "SEED_DEMO_DATA": "false"})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import ratelimit  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services import bootstrap, model_registry, seed  # noqa: E402

PW = "FraudShield#2026"


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    ratelimit.reset()
    model_registry.clear_cache()
    s = SessionLocal()
    bootstrap.ensure_base(s)
    seed.seed_users(s)
    s.commit()
    yield s
    s.close()


@pytest.fixture()
def client(db):
    with TestClient(create_app(run_startup=False)) as c:
        yield c


def login(client, who: str = "admin", password: str = PW) -> dict:
    r = client.post("/api/v1/auth/login", json={"identifier": f"{who}@fraudshield.local", "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_csv(rows: list[str]) -> bytes:
    head = "transaction_id,account_ref,transaction_timestamp,amount,currency,channel,merchant_category,country_code,device_ref,label_fraud\n"
    return (head + "\n".join(rows) + "\n").encode()


def burst_csv(prefix: str = "T") -> bytes:
    rows = [f"{prefix}-H{i},ACC-T1,2026-10-{10 + i:02d}T10:00:00Z,10000,XOF,web,retail,BJ,DEV-1," for i in range(7)]
    rows += [f"{prefix}-B{i},ACC-T1,2026-11-01T03:0{i}:00Z,{900000 if i == 5 else 400000},XOF,web,electronics,BJ,DEV-1," for i in range(6)]
    return make_csv(rows)
