"""Owner-managed inventory and separate site-bound agent credentials."""

import secrets
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address, IPv4Network
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, Field, field_validator, model_validator
from sqlalchemy import func, select

from app.auth import DB, Code, Input
from app.mail import digest
from app.models import Agent, Batch, Device, Site
from app.organizations import Member, Named, Owner

router = APIRouter(tags=["Monitoring"])
ORG = "/organizations/{organization_id}"
NODE = ORG + "/agents/{agent_id}"
DEVICES = NODE + "/devices"
NETWORKS = tuple(
    IPv4Network(n)
    for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.1/32")
)
Percent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
Reading = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Index = Annotated[int, Field(gt=0, le=2147483647)]


class Address(Input):
    address: str

    @field_validator("address")
    @classmethod
    def local_only(cls, address):
        if not any(IPv4Address(address) in network for network in NETWORKS):
            raise ValueError("Use a private IPv4 address or loopback")
        return address


class Target(Named, Address):
    interface: Index | None = None


class Heartbeat(Input):
    version: str = Field(min_length=1, max_length=32)
    revision: int = Field(ge=0)
    queued: int = Field(ge=0)
    dropped: int = Field(ge=0)
    last_poll: AwareDatetime | None
    last_upload: AwareDatetime | None
    clock_offset_s: float | None = Field(default=None, allow_inf_nan=False)


class Host(Input):
    cpu_pct: Percent
    memory_pct: Percent
    disk_pct: Percent


class Check(Address):
    device_id: UUID
    sent: Literal[0, 3]
    replies: int = Field(ge=0, le=3)
    latency_ms: Reading | None
    loss_pct: Percent | None
    error: Literal["not_allowed", "icmp_unavailable"] | None = None
    interface: Index | None = None
    snmp: Literal["baseline", "unavailable", "ok"] | None = None
    in_bps: Reading | None = None
    out_bps: Reading | None = None

    @model_validator(mode="after")
    def consistent(self):
        expected = (
            round(100 * (self.sent - self.replies) / self.sent, 2)
            if self.sent
            else None
        )
        if (
            self.replies > self.sent
            or self.loss_pct != expected
            or bool(self.error) != (self.sent == 0)
            or bool(self.replies) != (self.latency_ms is not None)
        ):
            raise ValueError("Inconsistent ping result")
        if (self.snmp is not None and self.interface is None) or any(
            (v is not None) != (self.snmp == "ok") for v in (self.in_bps, self.out_bps)
        ):
            raise ValueError("Inconsistent interface counters")
        return self


class Upload(Input):
    batch_id: UUID
    observed_at: AwareDatetime
    revision: int = Field(gt=0)
    host: Host
    checks: list[Check] = Field(max_length=64)


def active(
    db: DB, bearer: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]
) -> Agent:
    # Serialize revocation and retries for this one agent.
    agent = db.scalar(
        select(Agent)
        .where(Agent.token_hash == digest(bearer.credentials), ~Agent.revoked)
        .with_for_update()
    )
    if agent is None:
        raise HTTPException(401, "Agent credential rejected")
    return agent


Credential = Annotated[Agent, Depends(active)]


def scoped(db: DB, organization_id: UUID, agent_id: UUID) -> Agent:
    agent = db.scalar(
        select(Agent)
        .join(Site)
        .where(Agent.id == agent_id, Site.organization_id == organization_id)
    )
    if agent is None:
        raise HTTPException(404, "Agent not found")
    return agent


def managed(db: DB, admin: Owner, agent_id: UUID) -> Agent:
    agent = scoped(db, admin.organization_id, agent_id)
    if agent.revoked:
        raise HTTPException(409, "Agent revoked")
    return agent


Managed = Annotated[Agent, Depends(managed)]


def inventory(db: DB, agent: Agent):
    return [
        {
            "device_id": d.id,
            "name": d.name,
            "address": d.address,
            "interface": d.interface,
        }
        for d in db.scalars(
            select(Device)
            .where(Device.agent_id == agent.id, ~Device.archived)
            .order_by(Device.name)
        )
    ]


@router.post(ORG + "/sites/{site_id}/pairings", status_code=201)
def pairing(site_id: UUID, body: Named, db: DB, admin: Owner, response: Response):
    if not db.scalar(
        select(Site.id).where(
            Site.id == site_id, Site.organization_id == admin.organization_id
        )
    ):
        raise HTTPException(404, "Site not found")
    code = secrets.token_urlsafe(24)
    agent = Agent(
        site_id=site_id,
        name=body.name,
        pairing_hash=digest(code),
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    db.add(agent)
    db.flush()
    response.headers["Cache-Control"] = "no-store"
    return {"agent_id": agent.id, "code": code, "expires_at": agent.expires_at}


@router.post("/agent/enroll", status_code=201)
def enroll(body: Code, db: DB, response: Response):
    agent = db.scalar(
        select(Agent)
        .where(
            Agent.pairing_hash == digest(body.code.get_secret_value()),
            Agent.expires_at > func.now(),
            ~Agent.revoked,
        )
        .with_for_update()
    )
    if not agent:
        raise HTTPException(400, "Invalid or expired code")
    token = secrets.token_urlsafe(48)
    agent.pairing_hash = None
    agent.token_hash = digest(token)
    response.headers["Cache-Control"] = "no-store"
    return {"agent_id": agent.id, "token": token}


@router.get(ORG + "/agents")
def list_agents(db: DB, membership: Member):
    now = datetime.now(UTC)
    results = []
    for agent in db.scalars(
        select(Agent)
        .join(Site)
        .where(Site.organization_id == membership.organization_id)
        .order_by(Agent.name)
    ):
        if agent.revoked:
            state = "revoked"
        elif not agent.token_hash:
            state = "pending" if agent.expires_at > now else "expired"
        elif not agent.last_seen:
            state = "paired"
        else:
            state = (
                "online" if now - agent.last_seen < timedelta(seconds=90) else "silent"
            )
        results.append(
            {
                "agent_id": agent.id,
                "site_id": agent.site_id,
                "name": agent.name,
                "state": state,
                "last_seen": agent.last_seen,
                "heartbeat": agent.heartbeat,
                "revision": agent.revision,
            }
        )
    return results


@router.post(NODE + "/revoke", status_code=204)
def revoke(db: DB, admin: Owner, agent_id: UUID):
    agent = scoped(db, admin.organization_id, agent_id)
    db.refresh(agent, with_for_update=True)
    agent.revoked = True
    agent.token_hash = agent.pairing_hash = None


@router.get(DEVICES)
def devices(agent_id: UUID, db: DB, membership: Member):
    return inventory(db, scoped(db, membership.organization_id, agent_id))


@router.post(DEVICES, status_code=201)
def add_device(agent: Managed, db: DB, body: Target):
    if (
        db.scalar(
            select(func.count())
            .select_from(Device)
            .where(Device.agent_id == agent.id, ~Device.archived)
        )
        >= 64
    ):
        raise HTTPException(409, "Agent device limit reached")
    device = Device(agent_id=agent.id, **body.model_dump())
    db.add(device)
    agent.revision += 1
    db.flush()
    return {"device_id": device.id, **body.model_dump()}


def find_device(db: DB, agent: Agent, device_id: UUID):
    device = db.get(Device, device_id)
    if not device or device.agent_id != agent.id or device.archived:
        raise HTTPException(404, "Device not found")
    agent.revision += 1
    return device


@router.put(DEVICES + "/{device_id}")
def edit_device(db: DB, agent: Managed, device_id: UUID, body: Target):
    device = find_device(db, agent, device_id)
    device.name, device.address, device.interface = (
        body.name,
        body.address,
        body.interface,
    )
    return {"device_id": device.id, **body.model_dump()}


@router.delete(DEVICES + "/{device_id}", status_code=204)
def archive_device(db: DB, agent: Managed, device_id: UUID):
    find_device(db, agent, device_id).archived = True


@router.get("/agent/config")
def config(agent: Credential, db: DB):
    return {"revision": agent.revision, "devices": inventory(db, agent)}


@router.post("/agent/heartbeat")
def heartbeat(agent: Credential, body: Heartbeat):
    agent.last_seen = datetime.now(UTC)
    agent.heartbeat = body.model_dump(mode="json")
    return {"server_time": agent.last_seen, "revision": agent.revision}


@router.post("/agent/batches", status_code=201)
def upload(agent: Credential, db: DB, body: Upload, response: Response):
    payload = body.model_dump(mode="json")
    existing = db.get(Batch, (agent.id, body.batch_id))
    if existing:
        if payload != existing.payload:
            raise HTTPException(409, "Batch id reused with different data")
        response.status_code = 200
        return {"stored": True}
    now = datetime.now(UTC)
    if (
        not now - timedelta(hours=25) <= body.observed_at <= now + timedelta(minutes=5)
        or body.revision > agent.revision
    ):
        raise HTTPException(422, "Invalid time or configuration revision")
    ids = {check.device_id for check in body.checks}
    assigned = {
        d.id: d
        for d in db.scalars(
            select(Device).where(Device.agent_id == agent.id, Device.id.in_(ids))
        )
    }
    if len(ids) != len(body.checks) or assigned.keys() != ids:
        raise HTTPException(422, "Invalid device assignment")
    # A buffered pre-edit sample keeps its original address and revision.
    if body.revision == agent.revision:
        for check in body.checks:
            device = assigned[check.device_id]
            if (
                device.archived
                or check.address != device.address
                or check.interface not in (None, device.interface)
            ):
                raise HTTPException(422, "Check does not match active device")
    db.add(
        Batch(
            agent_id=agent.id,
            batch_id=body.batch_id,
            observed_at=body.observed_at,
            payload=payload,
        )
    )
    return {"stored": True}


@router.get(NODE + "/latest")
def latest(db: DB, membership: Member, agent_id: UUID):
    agent = scoped(db, membership.organization_id, agent_id)
    batch = db.scalar(
        select(Batch)
        .where(Batch.agent_id == agent.id)
        .order_by(Batch.observed_at.desc(), Batch.received_at.desc())
        .limit(1)
    )
    if not batch:
        raise HTTPException(404, "No samples yet")
    return {"received_at": batch.received_at, "sample": batch.payload}
