from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from lanbridge_agent.cli import Agent
from lanbridge_agent.store import Store
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Agent as Node
from app.models import Batch
from tests.accounts import ORGS, account, bearer, mail

API = "/api/v1/agent/"
DEVICE = {"name": "Test", "address": "127.0.0.1"}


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


def enroll(client, code):
    response = client.post(API + "enroll", json={"code": code})
    assert response.status_code == 201
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_pairing_race_and_revocation(client, office):
    owner, org, node, code = office
    with ThreadPoolExecutor(2) as pool:
        responses = list(
            pool.map(
                lambda _: client.post(API + "enroll", json={"code": code}), range(2)
            )
        )
    assert sorted(r.status_code for r in responses) == [201, 400]
    token = next(r.json()["token"] for r in responses if r.status_code == 201)
    headers = {"Authorization": "Bearer " + token}
    assert client.get(API + "config", headers=owner).status_code == 401
    assert client.get(ORGS, headers=headers).status_code == 401
    assert client.get(API + "config", headers=headers).status_code == 200
    assert client.post(node + "/revoke", headers=owner).status_code == 204
    assert client.get(API + "config", headers=headers).status_code == 401
    listing = client.get(org + "/agents", headers=owner)
    assert token not in listing.text and listing.json()[0]["state"] == "revoked"


def test_expired_pairing(client, office):
    with Session(client.app.state.engine) as db, db.begin():
        db.execute(
            update(Node).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert client.post(API + "enroll", json={"code": office[3]}).status_code == 400


def test_inventory_and_roles(client, office):
    owner, org, node, code = office
    agent = enroll(client, code)
    bob = bearer(account(client, "bob"))
    foreign = (
        ORGS + "/" + client.post(ORGS, headers=bob, json={"name": "Other"}).json()["id"]
    )
    path = node + "/devices"
    assert client.get(path, headers=bob).status_code == 404
    assert (
        client.post(path.replace(org, foreign), headers=bob, json=DEVICE).status_code
        == 404
    )
    client.post(
        org + "/invitations",
        headers=owner,
        json={"email": "bob@example.com", "role": "viewer"},
    )
    client.post(ORGS + "/accept", headers=bob, json={"code": mail(client, "invite")})
    assert client.get(path, headers=bob).json() == []
    assert client.post(path, headers=bob, json=DEVICE).status_code == 403
    assert client.post(node + "/revoke", headers=bob).status_code == 403
    for invalid in ("169.254.169.254", "example.com", "0.0.0.0", "192.168.2.0/24"):
        assert (
            client.post(
                path, headers=owner, json={**DEVICE, "address": invalid}
            ).status_code
            == 422
        )
    result = client.post(path, headers=owner, json=DEVICE)
    assert result.status_code == 201
    assert client.post(path, headers=owner, json=DEVICE).status_code == 409
    device = path + "/" + result.json()["device_id"]
    assert (
        client.put(device, json={**DEVICE, "interface": 2}, headers=owner).status_code
        == 200
    )
    cfg = client.get(API + "config", headers=agent).json()
    assert cfg["revision"] == 3 and cfg["devices"][0]["interface"] == 2
    assert client.delete(device, headers=owner).status_code == 204
    assert client.get(API + "config", headers=agent).json() == {
        "devices": [],
        "revision": 4,
    }
    assert client.post(path, headers=owner, json=DEVICE).status_code == 201


def test_batch_boundaries_and_retries(client, office):
    owner, _, node, code = office
    headers = enroll(client, code)
    item = client.post(node + "/devices", headers=owner, json=DEVICE).json()
    body = {
        "batch_id": str(uuid4()),
        "revision": 2,
        "observed_at": datetime.now(UTC).isoformat(),
        "host": {"cpu_pct": 2, "memory_pct": 3, "disk_pct": 5},
        "checks": [
            {
                "device_id": item["device_id"],
                "address": item["address"],
                "sent": 3,
                "replies": 2,
                "latency_ms": 5,
                "loss_pct": 33.33,
            }
        ],
    }

    def send(payload):
        return client.post(API + "batches", headers=headers, json=payload).status_code

    for change in [
        {"device_id": str(uuid4())},
        {"loss_pct": 0},
        {"address": "10.0.0.4"},
        {"latency_ms": None},
    ]:
        assert send({**body, "checks": [{**body["checks"][0], **change}]}) == 422
    assert client.get(node + "/latest", headers=owner).status_code == 404
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(send, [body, body])) == [200, 201]
    assert send({**body, "revision": 1}) == 409
    assert (
        send(
            {
                **body,
                "batch_id": str(uuid4()),
                "observed_at": (datetime.now(UTC) - timedelta(minutes=20)).isoformat(),
            }
        )
        == 201
    )
    assert (
        client.get(node + "/latest", headers=owner).json()["sample"]["batch_id"]
        == body["batch_id"]
    )


def test_agent_outage_and_restart(client, office, tmp_path):
    owner, org, node, code = office
    client.post(node + "/devices", headers=owner, json=DEVICE)
    offline = False

    def relay(request):
        if offline:
            raise httpx.ConnectError("offline")
        result = client.request(
            request.method,
            request.url.path,
            headers=dict(request.headers),
            content=request.content,
        )
        return httpx.Response(result.status_code, content=result.content)

    local = {"allow": ["127.0.0.1"], "server": "http://127.0.0.1"}

    def restart():
        transport = httpx.MockTransport(relay)
        http = httpx.Client(base_url=local["server"] + API, transport=transport)
        return Agent(local, Store(tmp_path / "store"), http)

    agent = restart()
    agent.pair(code)
    agent.connect()
    assert agent.cycle()
    sample = client.get(node + "/latest", headers=owner).json()["sample"]
    assert 0 <= sample["host"]["cpu_pct"] <= 100
    assert (
        sample["checks"][0]["replies"] == 3
        or sample["checks"][0]["error"] == "icmp_unavailable"
    )
    offline = True
    assert not agent.cycle()
    assert agent.store.pending() == 1 and agent.retry_at > 0
    agent.store.db.close()
    agent.client.close()
    agent = restart()
    agent.connect()
    assert agent.store.pending() == 1
    offline = False
    assert agent.cycle() and agent.store.pending() == 0
    assert client.get(org + "/agents", headers=owner).json()[0]["state"] == "online"
    with Session(client.app.state.engine) as db, db.begin():
        assert db.scalar(select(func.count()).select_from(Batch)) == 3
        db.execute(
            update(Node).values(last_seen=datetime.now(UTC) - timedelta(seconds=91))
        )
    assert client.get(org + "/agents", headers=owner).json()[0]["state"] == "silent"
    client.post(node + "/revoke", headers=owner)
    with pytest.raises(SystemExit, match="Credential rejected"):
        agent.cycle()
    assert agent.store.pending() == 0
    with pytest.raises(SystemExit):
        agent.connect()
    agent.store.db.close()
    agent.client.close()


def test_config_cache_and_retry_after(tmp_path):
    import time

    local = {"allow": [], "server": "http://127.0.0.1"}
    store = Store(tmp_path / "queue")
    original = {"revision": 1, "devices": []}
    store.set("config", original)

    def reply(request):
        if request.url.path.endswith("heartbeat"):
            return httpx.Response(
                200, json={"server_time": datetime.now(UTC).isoformat(), "revision": 2}
            )
        return httpx.Response(200, json={"revision": 2, "devices": [{}]})

    with httpx.Client(
        base_url=local["server"], transport=httpx.MockTransport(reply)
    ) as http:
        agent = Agent(local, store, http)
        assert not agent.cycle()
        assert store.get("config") == original and store.pending() == 1
        error = httpx.HTTPStatusError(
            "busy",
            request=httpx.Request("POST", local["server"]),
            response=httpx.Response(429, headers={"Retry-After": "120"}),
        )
        before = time.monotonic()
        agent.backoff(error)
        assert agent.retry_at >= before + 120
    store.db.close()
