import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
)
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from limits import RateLimitItemPerMinute
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.mail import AuthSettings, consume, digest, issue
from app.models import Login, User


def protect(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if request.method != "POST" or not request.client:
        return
    if not request.app.state.limiter.hit(
        RateLimitItemPerMinute(10), request.client.host, request.url.path
    ):
        raise HTTPException(429, "Too many requests", headers={"Retry-After": "60"})


router = APIRouter(prefix="/auth", tags=["Accounts"], dependencies=[Depends(protect)])
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe())
unauthorized = "Valid login required"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Email(Input):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize(cls, value: str) -> str:
        return value.lower()


class Credentials(Email):
    password: SecretStr = Field(min_length=12, max_length=128)


class Code(Input):
    code: SecretStr = Field(min_length=1, max_length=128)


class Reset(Code):
    password: SecretStr = Field(min_length=12, max_length=128)


class Refresh(Input):
    refresh_token: SecretStr = Field(min_length=1, max_length=128)


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = 900


def session(request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        yield db


def settings(request: Request) -> AuthSettings:
    return request.app.state.auth


DB = Annotated[Session, Depends(session, scope="function")]
Config = Annotated[AuthSettings, Depends(settings)]


def current_login(
    db: DB,
    config: Config,
    bearer: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
) -> Login:
    try:
        claims = jwt.decode(
            bearer.credentials,
            config.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer="lanbridge",
            audience="api",
            options={"require": ["exp", "sub", "sid"]},
        )
        login = db.scalar(
            select(Login).where(
                Login.id == UUID(claims["sid"]),
                Login.user_id == UUID(claims["sub"]),
                Login.expires_at > func.now(),
            )
        )
    except (jwt.InvalidTokenError, ValueError):
        login = None
    if not login:
        raise HTTPException(401, unauthorized, headers={"WWW-Authenticate": "Bearer"})
    return login


Current = Annotated[Login, Depends(current_login)]


def rotate(config: AuthSettings, login: Login) -> Tokens:
    refresh = secrets.token_urlsafe(48)
    login.refresh_hash = digest(refresh)
    now = datetime.now(UTC)
    access = jwt.encode(
        {
            "sub": str(login.user_id),
            "sid": str(login.id),
            "iss": "lanbridge",
            "aud": "api",
            "iat": now,
            "exp": now + timedelta(minutes=15),
        },
        config.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    return Tokens(access_token=access, refresh_token=refresh)


def send_account_code(
    engine, config: AuthSettings, email: str, password_hash: str | None
):
    # Run after the generic 202 so SMTP failures and delays do not reveal account existence.
    try:
        with Session(engine) as db, db.begin():
            exists = db.scalar(
                select(User.id).where(User.email == email).with_for_update()
            )
            if password_hash and not exists:
                issue(db, config, email, "verify", password_hash=password_hash)
            elif not password_hash and exists:
                issue(db, config, email, "reset")
    except (HTTPException, SQLAlchemyError) as error:
        logging.getLogger("uvicorn.error").warning(
            "Account email failed (%s)", type(error).__name__
        )


@router.post("/register", status_code=202)
def register(
    body: Credentials, request: Request, tasks: BackgroundTasks, config: Config
):
    tasks.add_task(
        send_account_code,
        request.app.state.engine,
        config,
        body.email,
        hasher.hash(body.password.get_secret_value()),
    )
    return {"status": "accepted"}


@router.post("/verify", status_code=201)
def verify(body: Code, db: DB):
    ticket = consume(db, body.code, "verify")
    user = User(email=ticket.email, password_hash=ticket.password_hash)
    db.add(user)
    db.flush()
    return {"id": user.id, "email": user.email}


@router.post("/login")
def login(body: Credentials, db: DB, config: Config) -> Tokens:
    user = db.scalar(select(User).where(User.email == body.email).with_for_update())
    try:
        hasher.verify(
            user.password_hash if user else dummy_hash, body.password.get_secret_value()
        )
    except VerifyMismatchError:
        raise HTTPException(401, "Invalid email or password") from None
    if not user:
        raise HTTPException(401, "Invalid email or password")
    login = Login(
        id=uuid4(), user_id=user.id, expires_at=datetime.now(UTC) + timedelta(days=7)
    )
    db.add(login)
    return rotate(config, login)


@router.post("/refresh")
def refresh(body: Refresh, db: DB, config: Config) -> Tokens:
    login = db.scalar(
        select(Login)
        .where(
            Login.refresh_hash == digest(body.refresh_token.get_secret_value()),
            Login.expires_at > func.now(),
        )
        .with_for_update()
    )
    if not login:
        raise HTTPException(401, unauthorized)
    return rotate(config, login)


@router.get("/me")
def me(db: DB, login: Current):
    user = db.get(User, login.user_id)
    return {"id": user.id, "email": user.email, "session_id": login.id}


@router.post("/logout", status_code=204)
def logout(db: DB, login: Current):
    db.delete(login)


@router.post("/logout-all", status_code=204)
def logout_all(db: DB, login: Current):
    db.execute(delete(Login).where(Login.user_id == login.user_id))


@router.post("/forgot-password", status_code=202)
def forgot(body: Email, request: Request, tasks: BackgroundTasks, config: Config):
    tasks.add_task(
        send_account_code, request.app.state.engine, config, body.email, None
    )
    return {"status": "accepted"}


@router.post("/reset-password", status_code=204)
def reset(body: Reset, db: DB):
    ticket = consume(db, body.code, "reset")
    user = db.scalar(select(User).where(User.email == ticket.email).with_for_update())
    user.password_hash = hasher.hash(body.password.get_secret_value())
    db.execute(delete(Login).where(Login.user_id == user.id))
