from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from pydantic import StringConstraints, field_validator
from sqlalchemy import delete, select

from app.auth import DB, Code, Config, Current, Email, Input
from app.mail import consume, issue
from app.models import Membership, Organization, Site, Ticket, User

router = APIRouter(prefix="/organizations", tags=["Organizations"])


class Named(Input):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$"
        ),
    ]


class Location(Named):
    timezone: str = "UTC"

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Use an IANA time zone") from None
        return value


class Role(Input):
    role: Literal["operator", "viewer"]


class Invitation(Email, Role):
    pass


def member(organization_id: UUID, db: DB, login: Current) -> Membership:
    membership = db.get(Membership, (organization_id, login.user_id))
    if not membership:
        raise HTTPException(404, "Organization not found")
    return membership


Member = Annotated[Membership, Depends(member)]


def owner(db: DB, membership: Member) -> Membership:
    if membership.role != "owner":
        raise HTTPException(403, "Owner required")
    # Serialize administrative changes and recheck ownership after waiting.
    db.refresh(membership, with_for_update=True)
    if membership.role != "owner":
        raise HTTPException(403, "Owner required")
    return membership


Owner = Annotated[Membership, Depends(owner)]


def other_member(db: DB, admin: Membership, user_id: UUID) -> Membership:
    if admin.user_id == user_id:
        raise HTTPException(409, "Transfer ownership to another member first")
    target = db.get(Membership, (admin.organization_id, user_id))
    if not target:
        raise HTTPException(404, "Member not found")
    return target


@router.post("", status_code=201)
def create(body: Named, login: Current, db: DB):
    org = Organization(name=body.name)
    db.add(org)
    db.flush()
    db.add(Membership(organization_id=org.id, user_id=login.user_id, role="owner"))
    return {"id": org.id, "name": org.name, "role": "owner"}


@router.get("")
def organizations(login: Current, db: DB):
    rows = db.execute(
        select(Organization, Membership.role)
        .join(Membership)
        .where(Membership.user_id == login.user_id)
        .order_by(Organization.name)
    )
    return [{"id": org.id, "name": org.name, "role": role} for org, role in rows]


@router.post("/accept", status_code=201)
def accept(body: Code, login: Current, db: DB):
    ticket = consume(db, body.code, "invite")
    if ticket.email != db.get(User, login.user_id).email:
        raise HTTPException(403, "Invitation belongs to another account")
    db.add(
        Membership(
            organization_id=ticket.organization_id,
            user_id=login.user_id,
            role=ticket.role,
        )
    )
    return {"organization_id": ticket.organization_id, "role": ticket.role}


@router.get("/{organization_id}")
def detail(membership: Member, db: DB):
    org = db.get(Organization, membership.organization_id)
    return {"id": org.id, "name": org.name, "role": membership.role}


@router.patch("/{organization_id}")
def rename(body: Named, admin: Owner, db: DB):
    org = db.get(Organization, admin.organization_id)
    org.name = body.name
    return {"id": org.id, "name": org.name}


@router.post("/{organization_id}/invitations", status_code=202)
def invite(body: Invitation, admin: Owner, db: DB, config: Config):
    if db.scalar(
        select(Membership)
        .join(User)
        .where(
            Membership.organization_id == admin.organization_id,
            User.email == body.email,
        )
    ):
        raise HTTPException(409, "Already a member")
    issue(
        db,
        config,
        body.email,
        "invite",
        organization_id=admin.organization_id,
        role=body.role,
    )
    return {"status": "accepted"}


@router.post("/{organization_id}/invitations/revoke", status_code=204)
def revoke(body: Email, admin: Owner, db: DB):
    db.execute(
        delete(Ticket).where(
            Ticket.organization_id == admin.organization_id,
            Ticket.email == body.email,
            Ticket.purpose == "invite",
        )
    )


@router.get("/{organization_id}/members")
def members(admin: Owner, db: DB):
    rows = db.execute(
        select(User.id, User.email, Membership.role)
        .join(Membership)
        .where(Membership.organization_id == admin.organization_id)
        .order_by(User.email)
    )
    return [dict(row) for row in rows.mappings()]


@router.patch("/{organization_id}/members/{user_id}", status_code=204)
def change_role(user_id: UUID, body: Role, admin: Owner, db: DB):
    other_member(db, admin, user_id).role = body.role


@router.delete("/{organization_id}/members/{user_id}", status_code=204)
def remove(user_id: UUID, admin: Owner, db: DB):
    db.delete(other_member(db, admin, user_id))


@router.post("/{organization_id}/transfer/{user_id}", status_code=204)
def transfer(user_id: UUID, admin: Owner, db: DB):
    target = other_member(db, admin, user_id)
    admin.role = "operator"
    target.role = "owner"


@router.post("/{organization_id}/sites", status_code=201)
def create_site(body: Location, admin: Owner, db: DB):
    site = Site(organization_id=admin.organization_id, **body.model_dump())
    db.add(site)
    db.flush()
    return {"id": site.id, **body.model_dump()}


@router.get("/{organization_id}/sites")
def sites(membership: Member, db: DB):
    return [
        {"id": site.id, "name": site.name, "timezone": site.timezone}
        for site in db.scalars(
            select(Site)
            .where(Site.organization_id == membership.organization_id)
            .order_by(Site.name)
        )
    ]
