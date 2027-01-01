import socket

import pytest
from alembic import command
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Settings, database_engine
from app.main import create_app
from app.models import Organization


@pytest.mark.parametrize(
    "key,value",
    [
        ("POSTGRES_USER", ""),
        ("POSTGRES_DB", ""),
        ("POSTGRES_PASSWORD", ""),
        ("POSTGRES_HOST", ""),
        ("POSTGRES_PORT", "65536"),
        ("POSTGRES_PORT", "0"),
    ],
)
def test_invalid_config(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValidationError) as error:
        create_app()
    assert key.removeprefix("POSTGRES_").lower() in str(error.value)


def test_outage_keeps_process_live(monkeypatch, caplog):
    secret = "test-only:/@%#"
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        monkeypatch.setenv("POSTGRES_HOST", "127.0.0.1")
        monkeypatch.setenv("POSTGRES_PORT", str(unused.getsockname()[1]))
        monkeypatch.setenv("POSTGRES_PASSWORD", secret)
        with TestClient(create_app()) as client:
            response = client.get("/health/ready")
            assert response.status_code == 503
            assert response.json() == {"detail": "Database unavailable"}
            assert client.get("/health/live").json() == {"status": "alive"}
    assert "Database request failed" in caplog.text
    assert secret not in caplog.text


def test_migration_cycle(database):
    with TestClient(create_app()) as client:
        assert client.get("/health/ready").status_code == 503
        command.upgrade(database, "head")
        command.upgrade(database, "head")
        command.check(database)
        assert client.get("/health/ready").json() == {"status": "ready"}
        command.downgrade(database, "base")
        assert client.get("/health/ready").status_code == 503
        command.upgrade(database, "head")
        assert client.get("/health/ready").status_code == 200


def test_organization(database):
    command.upgrade(database, "head")
    engine = database_engine(Settings())
    try:
        with Session(engine) as session:
            session.add(Organization(name="Office"))
            session.commit()
            office = session.scalars(select(Organization)).one()
            assert office.id and office.created_at.tzinfo and office.name == "Office"
            session.add(Organization(name="   "))
            with pytest.raises(IntegrityError):
                session.commit()
    finally:
        engine.dispose()
