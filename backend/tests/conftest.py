import secrets
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.database import Settings, database_engine
from app.main import create_app
from tests.accounts import ORGS, account, bearer


@pytest.fixture(autouse=True)
def private_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("LANBRIDGE_JWT_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("LANBRIDGE_OUTBOX", str(tmp_path))
    monkeypatch.setenv("POSTGRES_DIRECT_HOST", "")


@pytest.fixture
def database(monkeypatch):
    # Never run a downgrade on the configured database.
    name = f"lanbridge_test_{uuid4().hex}"
    settings = Settings()
    if settings.host.lower().endswith(".neon.tech"):
        pytest.fail("Use a local disposable PostgreSQL server for tests")
    admin = database_engine(settings)
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
        monkeypatch.setenv("POSTGRES_DB", name)
        try:
            yield Config("alembic.ini")
        finally:
            conn.exec_driver_sql(f"DROP DATABASE {name}")
    admin.dispose()


@pytest.fixture
def client(database):
    command.upgrade(database, "head")
    with TestClient(create_app()) as client:
        yield client


@pytest.fixture
def office(client):
    owner = bearer(account(client))
    org = (
        ORGS
        + "/"
        + client.post(ORGS, headers=owner, json={"name": "Team"}).json()["id"]
    )
    site = client.post(org + "/sites", headers=owner, json={"name": "HQ"}).json()["id"]
    pairing = org + "/sites/" + site + "/pairings"
    code = client.post(pairing, headers=owner, json={"name": "Monitor"}).json()
    return owner, org, org + "/agents/" + code["agent_id"], code["code"]
