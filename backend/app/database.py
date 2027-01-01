from pathlib import Path

import certifi
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_prefix="POSTGRES_",
        extra="ignore",
        hide_input_in_errors=True,
    )
    host: str = Field(default="127.0.0.1", min_length=1)
    direct_host: str | None = None
    sslmode: str = "prefer"
    sslrootcert: str | None = None
    port: int = Field(default=5432, ge=1, le=65535)
    db: str = Field(min_length=1)
    user: str = Field(min_length=1)
    password: SecretStr = Field(min_length=1)


def database_engine(settings: Settings, *, migrate: bool = False) -> Engine:
    host = (settings.direct_host if migrate else None) or settings.host
    url = URL.create(
        "postgresql+psycopg",
        username=settings.user,
        password=settings.password.get_secret_value(),
        host=host,
        port=settings.port,
        database=settings.db,
    )
    connect: dict[str, object] = {"connect_timeout": 5, "sslmode": settings.sslmode}
    if settings.sslrootcert:
        connect["sslrootcert"] = settings.sslrootcert
    if host.lower().endswith(".neon.tech"):
        connect.update(
            sslmode="verify-full",
            sslrootcert=settings.sslrootcert or certifi.where(),
            channel_binding="require",
            prepare_threshold=None,
        )
    else:
        connect["options"] = "-c statement_timeout=10000"
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_timeout=3,
        hide_parameters=True,
        connect_args=connect,
    )
