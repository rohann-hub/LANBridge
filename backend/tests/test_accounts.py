from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email import message_from_bytes
from unittest.mock import patch

import jwt
import pytest
from alembic import command
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import Settings, database_engine
from app.mail import AuthSettings, digest
from app.main import create_app
from app.models import Login, Ticket, User

AUTH = "/api/v1/auth"
ORGS = "/api/v1/organizations"
PASSWORD = "test-only-long-password"


@pytest.fixture
def client(database):
    command.upgrade(database, "head")
    with TestClient(create_app()) as client:
        yield client


def mail(client, purpose):
    (path,) = client.app.state.auth.outbox.glob("*.eml")
    message = message_from_bytes(path.read_bytes())
    path.unlink()
    assert purpose in message["Subject"]
    return message.get_payload(decode=True).decode().splitlines()[2]


def bearer(tokens):
    return {"Authorization": "Bearer " + tokens["access_token"]}


def account(client, name="alice"):
    body = {"email": f"{name}@example.com", "password": PASSWORD}
    assert client.post(AUTH + "/register", json=body).status_code == 202
    assert (
        client.post(AUTH + "/verify", json={"code": mail(client, "verify")}).status_code
        == 201
    )
    return client.post(AUTH + "/login", json=body).json()


def test_registration(client):
    data = {"email": "Alice@Example.com", "password": PASSWORD}
    assert client.post(AUTH + "/register", json=data).json() == {"status": "accepted"}
    assert client.post(AUTH + "/login", json=data).status_code == 401
    code = {"code": mail(client, "verify")}
    assert (
        client.post(AUTH + "/verify", json=code).json()["email"] == "alice@example.com"
    )
    assert client.post(AUTH + "/verify", json=code).status_code == 400
    assert client.post(AUTH + "/register", json=data).json() == {"status": "accepted"}
    assert not list(client.app.state.auth.outbox.iterdir())
    assert (
        client.post(
            AUTH + "/login", json={**data, "password": "wrong-password"}
        ).status_code
        == 401
    )
    response = client.post(AUTH + "/register", json={**data, "password": "p4ss_echo"})
    assert response.status_code == 422 and "p4ss_echo" not in response.text
    assert (
        client.post(AUTH + "/register", json={**data, "email": "invalid"}).status_code
        == 422
    )
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(User.password_hash)).startswith("$argon2id$")


def test_token_rotation_and_logout(client):
    tokens = account(client)
    headers = bearer(tokens)
    assert client.get(AUTH + "/me", headers=headers).status_code == 200
    data = {"refresh_token": tokens["refresh_token"]}
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(Login.refresh_hash)) == digest(tokens["refresh_token"])
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: client.post(AUTH + "/refresh", json=data), range(2))
        )
    assert sorted(r.status_code for r in results) == [200, 401]
    new = next(r.json() for r in results if r.status_code == 200)
    assert new["refresh_token"] != tokens["refresh_token"]
    assert client.post(AUTH + "/logout", headers=bearer(new)).status_code == 204
    assert client.get(AUTH + "/me", headers=headers).status_code == 401
    assert (
        client.post(
            AUTH + "/refresh", json={"refresh_token": new["refresh_token"]}
        ).status_code
        == 401
    )


def test_token_expiry_and_validation(client):
    tokens = account(client)
    key = client.app.state.auth.jwt_secret.get_secret_value()
    claims = jwt.decode(
        tokens["access_token"], key, algorithms=["HS256"], audience="api"
    )
    for changes in [{"exp": 1}, {"iss": "other"}, {"aud": "other"}]:
        invalid = jwt.encode({**claims, **changes}, key, algorithm="HS256")
        assert (
            client.get(ORGS, headers=bearer({"access_token": invalid})).status_code
            == 401
        )
    assert client.get(ORGS).status_code == 401
    assert (
        client.get(ORGS, headers={"Authorization": "Bearer invalid"}).status_code == 401
    )
    with Session(client.app.state.engine) as db, db.begin():
        db.execute(
            update(Login).values(expires_at=datetime.now(UTC) - timedelta(days=1))
        )
    assert client.get(ORGS, headers=bearer(tokens)).status_code == 401
    assert (
        client.post(
            AUTH + "/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).status_code
        == 401
    )


def test_password_reset_and_logout_all(client):
    first = account(client)
    data = {"email": "alice@example.com", "password": PASSWORD}
    second = client.post(AUTH + "/login", json=data).json()
    assert client.post(AUTH + "/logout-all", headers=bearer(first)).status_code == 204
    for tokens in (first, second):
        assert client.get(AUTH + "/me", headers=bearer(tokens)).status_code == 401
    current = client.post(AUTH + "/login", json=data).json()
    for email in ["missing@example.com", data["email"]]:
        assert client.post(AUTH + "/forgot-password", json={"email": email}).json() == {
            "status": "accepted"
        }
    code = mail(client, "reset")
    assert client.post(AUTH + "/verify", json={"code": code}).status_code == 400
    reset = {"code": code, "password": "new-test-password"}
    assert client.post(AUTH + "/reset-password", json=reset).status_code == 204
    assert client.post(AUTH + "/reset-password", json=reset).status_code == 400
    assert client.get(ORGS, headers=bearer(current)).status_code == 401
    assert client.post(AUTH + "/login", json=data).status_code == 401
    assert (
        client.post(
            AUTH + "/login", json={**data, "password": reset["password"]}
        ).status_code
        == 200
    )


def test_expired_code(client):
    data = {"email": "alice@example.com", "password": PASSWORD}
    client.post(AUTH + "/register", json=data)
    with Session(client.app.state.engine) as db, db.begin():
        db.execute(
            update(Ticket).values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    assert (
        client.post(AUTH + "/verify", json={"code": mail(client, "verify")}).status_code
        == 400
    )


def test_isolation_and_sites(client):
    a, b = bearer(account(client)), bearer(account(client, "bob"))
    for h in (a, b):
        created = client.post(ORGS, json={"name": "Office"}, headers=h)
        assert created.status_code == 201
    orgs = client.get(ORGS, headers=a).json()
    assert len(orgs) == 1 and orgs[0]["role"] == "owner"
    org = ORGS + "/" + orgs[0]["id"]
    for suffix in ["", "/members", "/sites"]:
        assert client.get(org + suffix, headers=b).status_code == 404
    assert client.patch(org, headers=b, json={"name": "Other"}).status_code == 404
    assert client.patch(org, headers=a, json={"name": "New"}).json()["name"] == "New"
    site = {"name": "HQ", "timezone": "Asia/Kolkata"}
    assert client.post(org + "/sites", headers=a, json=site).status_code == 201
    assert client.post(org + "/sites", headers=a, json=site).status_code == 409
    assert client.post(org + "/sites", headers=b, json=site).status_code == 404
    assert (
        client.post(
            org + "/sites", headers=a, json={**site, "timezone": "No/Zone"}
        ).status_code
        == 422
    )
    assert client.get(org + "/sites", headers=a).json()[0]["name"] == "HQ"


def test_team_lifecycle(client):
    a, b = bearer(account(client)), bearer(account(client, "bob"))
    alice = client.get(AUTH + "/me", headers=a).json()["id"]
    bob = client.get(AUTH + "/me", headers=b).json()["id"]
    org = (
        ORGS + "/" + client.post(ORGS, json={"name": "Office"}, headers=a).json()["id"]
    )
    invite = org + "/invitations"
    body = {"email": "bob@example.com", "role": "viewer"}
    assert (
        client.post(invite, json={**body, "role": "owner"}, headers=a).status_code
        == 422
    )
    assert client.post(invite, json=body, headers=a).status_code == 202
    code = {"code": mail(client, "invite")}
    assert (
        client.post(
            invite + "/revoke", json={"email": body["email"]}, headers=a
        ).status_code
        == 204
    )
    assert client.post(ORGS + "/accept", headers=b, json=code).status_code == 400
    client.post(invite, json=body, headers=a)
    code = {"code": mail(client, "invite")}
    assert client.post(ORGS + "/accept", headers=a, json=code).status_code == 403
    assert client.post(ORGS + "/accept", headers=b, json=code).status_code == 201
    assert client.post(ORGS + "/accept", headers=b, json=code).status_code == 400
    assert client.post(invite, json=body, headers=a).status_code == 409
    assert len(client.get(org + "/members", headers=a).json()) == 2
    assert client.get(org, headers=b).json()["role"] == "viewer"
    assert client.get(org + "/members", headers=b).status_code == 403
    assert (
        client.post(org + "/sites", headers=b, json={"name": "HQ"}).status_code == 403
    )
    assert client.delete(org + "/members/" + alice, headers=a).status_code == 409
    assert (
        client.patch(
            org + "/members/" + bob, json={"role": "operator"}, headers=a
        ).status_code
        == 204
    )
    assert client.get(org, headers=b).json()["role"] == "operator"
    assert client.post(org + "/transfer/" + alice, headers=b).status_code == 403
    assert client.post(org + "/transfer/" + bob, headers=a).status_code == 204
    assert client.get(org + "/members", headers=a).status_code == 403
    assert client.delete(org + "/members/" + alice, headers=b).status_code == 204
    assert client.get(org, headers=a).status_code == 404


def test_smtp_delivery_and_rollback(client):
    config = client.app.state.auth
    config.outbox = None
    config.smtp_host = "smtp.example.com"
    config.sender = "accounts@example.com"
    body = {"email": "alice@example.com", "password": PASSWORD}
    with patch("app.mail.smtplib.SMTP") as smtp:
        connection = smtp.return_value.__enter__.return_value
        connection.send_message.side_effect = OSError()
        assert client.post(AUTH + "/register", json=body).status_code == 202
        with Session(client.app.state.engine) as db:
            assert not db.scalar(select(Ticket))
        connection.send_message.side_effect = None
        assert client.post(AUTH + "/register", json=body).status_code == 202
        assert connection.starttls.call_count == 2
        assert connection.send_message.call_args.args[0]["To"] == body["email"]


def test_neon_connection_settings():
    import certifi

    settings = Settings(
        host="example-pooler.neon.tech", direct_host="example.neon.tech"
    )
    with patch("app.database.create_engine") as create:
        for migrate, host in [(False, settings.host), (True, settings.direct_host)]:
            database_engine(settings, migrate=migrate)
            assert create.call_args.args[0].host == host
            options = create.call_args.kwargs["connect_args"]
            assert (
                options["sslmode"] == "verify-full"
                and options["sslrootcert"] == certifi.where()
                and options["channel_binding"] == "require"
            )
            assert "options" not in options and options["prepare_threshold"] is None

    local = Settings(host="127.0.0.1")
    with patch("app.database.create_engine") as create:
        database_engine(local)
        options = create.call_args.kwargs["connect_args"]
        assert options["sslmode"] == "prefer"
        assert "sslrootcert" not in options
        assert options["options"] == "-c statement_timeout=10000"


def test_short_key_rejected(monkeypatch):
    monkeypatch.setenv("LANBRIDGE_JWT_SECRET", "weak")
    with pytest.raises(ValidationError):
        AuthSettings()


def test_rate_limit(client):
    for _ in range(10):
        r = client.post(AUTH + "/refresh", json={"refresh_token": "invalid"})
        assert r.status_code == 401
    assert (
        client.post(AUTH + "/refresh", json={"refresh_token": "invalid"}).status_code
        == 429
    )
    assert client.get("/health/live").status_code == 200


def test_upgrade_preserves_existing_organization(database):
    from app.models import Organization

    command.upgrade(database, "0001")
    engine = database_engine(Settings())
    try:
        with Session(engine) as db, db.begin():
            db.add(Organization(name="Legacy"))
        for revision in ("head", "0001"):
            if revision == "head":
                command.upgrade(database, revision)
            else:
                command.downgrade(database, revision)
            with Session(engine) as db:
                assert db.scalar(select(Organization.name)) == "Legacy"
    finally:
        engine.dispose()
