"""Redis carries periodic triggers. PostgreSQL owns the durable work list."""

from functools import cache

from celery import Celery
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.exc import OperationalError

from app.database import Settings, database_engine
from app.metrics import process
from app.models import Batch, Rollup


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Settings.model_config["env_file"],
        env_prefix="LANBRIDGE_",
        extra="ignore",
        hide_input_in_errors=True,
    )
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:6379/0")
    raw_days: int = Field(default=30, ge=2, le=3650)
    hourly_months: int = Field(default=12, ge=1, le=120)
    daily_months: int = Field(default=24, ge=1, le=120)


settings = WorkerSettings()
app = Celery("lanbridge", broker=settings.redis_url.get_secret_value())
app.conf.update(
    accept_content=["json"],
    broker_connection_max_retries=None,
    worker_enable_remote_control=False,
    task_ignore_result=True,
    task_default_queue="lanbridge",
    worker_prefetch_multiplier=1,
    beat_schedule={
        "process": {
            "task": "metrics.process",
            "schedule": 10,
            "options": {"expires": 10},
        },
        "expire": {
            "task": "metrics.expire",
            "schedule": 30,
            "options": {"expires": 30},
        },
    },
)


@cache
def engine():
    # Open pools in the worker process after Celery forks.
    return database_engine(Settings())


@app.task(name="metrics.process", autoretry_for=(OperationalError,), retry_backoff=True)
def drain():
    for _ in range(10):
        with engine().begin() as conn:
            count = process(conn)
        if count < 100:
            break


def prune(conn, table, timestamp, condition):
    keys = list(table.primary_key)
    expired = (
        select(*keys)
        .where(condition)
        .order_by(timestamp)
        .limit(5000)
        .with_for_update(skip_locked=True)
    )
    return conn.execute(delete(table).where(tuple_(*keys).in_(expired))).rowcount


@app.task(name="metrics.expire", autoretry_for=(OperationalError,), retry_backoff=True)
def expire():
    with engine().begin() as conn:
        conn.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
        now = func.now()
        prune(
            conn,
            Batch.__table__,
            Batch.observed_at,
            Batch.processed
            & (
                Batch.observed_at < now - func.make_interval(0, 0, 0, settings.raw_days)
            ),
        )
        for period, months in (
            ("hour", settings.hourly_months),
            ("day", settings.daily_months),
        ):
            cutoff = func.date_trunc(period, now - func.make_interval(0, months))
            prune(
                conn,
                Rollup.__table__,
                Rollup.bucket,
                (Rollup.period == period) & (Rollup.bucket < cutoff),
            )
