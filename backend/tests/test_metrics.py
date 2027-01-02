import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import worker
from app.metrics import process
from app.models import Batch, Rollup
from tests.accounts import ORGS, account, bearer
from tests.test_agents import API, DEVICE, enroll


@pytest.fixture
def engine(client, monkeypatch):
    db = client.app.state.engine
    if os.getenv("LANBRIDGE_TEST_TIMESCALE") == "1":
        with db.begin() as conn:
            conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS timescaledb")
            conn.exec_driver_sql(Path("timescale.sql").read_text())
            assert (
                conn.exec_driver_sql(
                    "SELECT count(*) FROM timescaledb_information.hypertables WHERE hypertable_name='metric_rollups'"
                ).scalar_one()
                == 1
            )
    monkeypatch.setattr(worker, "engine", lambda: db)
    monkeypatch.setattr(
        worker,
        "settings",
        worker.WorkerSettings(raw_days=30, hourly_months=12, daily_months=24),
    )
    return db


def sample(at, cpu=10, checks=None):
    return {
        "batch_id": str(uuid4()),
        "revision": 1,
        "observed_at": at.isoformat(),
        "host": {"cpu_pct": cpu, "memory_pct": 30, "disk_pct": 50},
        "checks": checks or [],
    }


def test_history_replay_and_recovery(client, office, engine):
    owner, _, node, code = office
    headers = enroll(client, code)
    path = node + "/history"
    when = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(
        hours=2
    )
    params = {"start": when.isoformat(), "end": (when + timedelta(hours=1)).isoformat()}

    def read(period):
        response = client.get(path, params={**params, "period": period}, headers=owner)
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == "no-store"
        return response.json()

    def send(body):
        return client.post(API + "batches", json=body, headers=headers).status_code

    assert read("raw") == []
    newer = sample(when + timedelta(minutes=30), 50)
    assert send(newer) == 201
    assert send(newer) == 200
    assert send({**newer, "revision": 2}) == 409
    assert read("hour") == []
    with engine.connect() as conn:
        assert process(conn) == 1
        conn.rollback()
    worker.drain()
    assert read("hour")[0]["value"] == 50
    assert (
        send(sample(when.astimezone(tz=timezone(timedelta(hours=5, minutes=30)))))
        == 201
    )
    assert send(sample(when + timedelta(hours=1))) == 201
    worker.drain()
    worker.drain()
    assert [p["value"] for p in read("raw")] == [10, 50]
    assert read("hour") == [
        {"time": when.isoformat().replace("+00:00", "Z"), "value": 30, "samples": 2}
    ]
    assert (
        client.get(node + "/latest", headers=owner).json()["sample"]["host"]["cpu_pct"]
        == 10
    )


def test_device_gaps_and_archive(client, office, engine):
    owner, _, node, code = office
    headers = enroll(client, code)
    device = client.post(
        node + "/devices", headers=owner, json={**DEVICE, "interface": 2}
    ).json()
    target = {
        "device_id": device["device_id"],
        "address": device["address"],
        "interface": 2,
        "sent": 3,
    }
    when = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(
        hours=1
    )
    for i, check in enumerate(
        [
            {"replies": 0, "latency_ms": None, "loss_pct": 100, "snmp": "baseline"},
            {
                "replies": 3,
                "latency_ms": 12,
                "loss_pct": 0,
                "snmp": "ok",
                "in_bps": 0,
                "out_bps": 800,
            },
        ]
    ):
        body = sample(when + timedelta(minutes=i), checks=[{**target, **check}])
        assert (
            client.post(API + "batches", headers=headers, json=body).status_code == 201
        )
    worker.drain()
    assert (
        client.delete(
            node + "/devices/" + device["device_id"], headers=owner
        ).status_code
        == 204
    )

    def series(metric, period="hour"):
        params = {
            "device_id": device["device_id"],
            "metric": metric,
            "period": period,
            "start": when.isoformat(),
        }
        return client.get(node + "/history", headers=owner, params=params).json()

    assert [p["value"] for p in series("latency_ms", "raw")] == [None, 12]
    assert series("in_bps", "raw")[0]["samples"] == 0
    for metric, value, count in [
        ("latency_ms", 12, 1),
        ("loss_pct", 50, 2),
        ("in_bps", 0, 1),
        ("out_bps", 800, 1),
    ]:
        (point,) = series(metric)
        assert point["value"] == value and point["samples"] == count


def test_history_access_and_ranges(client, office):
    owner, org, node, code = office
    agent = enroll(client, code)
    path = node + "/history"
    other = bearer(account(client, "other"))
    foreign = (
        ORGS
        + "/"
        + client.post(ORGS, headers=other, json={"name": "Other"}).json()["id"]
    )
    assert client.get(path).status_code == 401
    assert client.get(path, headers=agent).status_code == 401
    other_site = client.post(
        foreign + "/sites", headers=other, json={"name": "Office"}
    ).json()["id"]
    foreign_node = client.post(
        foreign + "/sites/" + other_site + "/pairings",
        headers=other,
        json={"name": "Neighbor"},
    ).json()["agent_id"]
    device = client.post(
        foreign + "/agents/" + foreign_node + "/devices", headers=other, json=DEVICE
    ).json()
    assert (
        client.get(
            path,
            headers=owner,
            params={"metric": "latency_ms", "device_id": device["device_id"]},
        ).status_code
        == 404
    )
    assert client.get(path, headers=other).status_code == 404
    assert client.get(path.replace(org, foreign), headers=other).status_code == 404
    assert (
        client.get(
            path,
            params={"metric": "loss_pct", "device_id": str(uuid4())},
            headers=owner,
        ).status_code
        == 404
    )
    for params in [
        {"period": "minute"},
        {"end": "0001-01-01T00:00:00Z"},
        {"metric": "unknown"},
        {"metric": "loss_pct"},
        {"device_id": str(uuid4())},
        {"start": "2026-01-01T00:00:00"},
        {"start": "2026-01-03T00:00:00Z", "end": "2026-01-01T00:00:00Z"},
        {"start": "2026-01-01T00:00:00Z", "end": "2026-01-03T00:00:00Z"},
    ]:
        assert client.get(path, params=params, headers=owner).status_code == 422


def add(db, agent, when, cpu=10):
    payload = sample(when, cpu)
    db.add(
        Batch(
            agent_id=agent,
            batch_id=UUID(payload["batch_id"]),
            observed_at=when,
            payload=payload,
        )
    )


def test_weighted_weeks_and_retention(client, office, engine):
    owner, _, node, _ = office
    agent = UUID(node.split("/")[-1])
    now = datetime.now(UTC)
    monday = (now - timedelta(days=now.weekday() + 42)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    with Session(engine) as db, db.begin():
        for day, cpu in [(0, 10), (0, 20), (1, 90), (7, 100)]:
            add(db, agent, monday + timedelta(days=day), cpu)
        for days in [0, 400, 800]:
            add(db, agent, now - timedelta(days=days))
    worker.expire()
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(Batch)) == 7
    worker.drain()
    worker.expire()
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(Batch)) == 1
        oldest = select(func.min(Rollup.bucket))
        assert conn.scalar(oldest.where(Rollup.period == "hour")) == monday
        assert (
            conn.scalar(oldest.where(Rollup.period == "day")).date()
            == (now - timedelta(days=400)).date()
        )

    def read(period, days=7):
        params = {
            "period": period,
            "start": monday.isoformat(),
            "end": (monday + timedelta(days=days)).isoformat(),
        }
        return client.get(node + "/history", params=params, headers=owner).json()

    assert [p["value"] for p in read("day")] == [15, 90]
    assert read("week")[0]["value"] == 40
    assert read("week")[0]["samples"] == 3
    assert read("week", 1) == read("week")


def test_upgrade_backfills_and_downgrade_preserves_raw(database, office, engine):
    agent = UUID(office[2].split("/")[-1])
    command.downgrade(database, "0003")
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO agent_batches (agent_id,batch_id,observed_at,payload)
            VALUES (:agent,gen_random_uuid(),now(),'{"host":{"cpu_pct": 2},"checks":[]}')"""),
            {"agent": agent},
        )
    command.upgrade(database, "head")
    worker.drain()
    with engine.connect() as conn:
        assert conn.scalar(select(Rollup.total)) == 2
    command.downgrade(database, "0003")
    with engine.connect() as conn:
        assert conn.scalar(select(Batch.agent_id)) == agent


def test_parallel_workers_and_history_limit(client, office, engine):
    owner, _, node, _ = office
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO agent_batches (agent_id,batch_id,observed_at,payload)
            SELECT :agent,gen_random_uuid(),now()-i*interval '1 second',
                '{"host":{"cpu_pct": 2},"checks":[]}' FROM generate_series(1,5001) i"""),
            {"agent": UUID(node.split("/")[-1])},
        )
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda _: worker.drain(), range(6)))
    with engine.connect() as conn:
        assert (
            conn.scalar(select(func.sum(Rollup.samples)).where(Rollup.period == "hour"))
            == 5001
        )
        assert (
            conn.scalar(select(func.count()).select_from(Batch).where(~Batch.processed))
            == 0
        )
    start = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    params = {"start": start}
    assert (
        client.get(node + "/history", params=params, headers=owner).status_code == 422
    )
    result = client.get(
        node + "/history", params={**params, "period": "hour"}, headers=owner
    ).json()
    assert sum(p["samples"] for p in result) == 5001


def test_swagger_lists_all_history_metrics(client):
    path = "/api/v1/organizations/{organization_id}/agents/{agent_id}/history"
    operation = client.get("/openapi.json").json()["paths"][path]["get"]
    metric = next(p for p in operation["parameters"] if p["name"] == "metric")
    assert set(metric["schema"]["enum"]) == {
        "cpu_pct",
        "memory_pct",
        "disk_pct",
        "latency_ms",
        "loss_pct",
        "in_bps",
        "out_bps",
        "sent",
        "replies",
    }
