import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.database import Settings, database_engine
from app.models import Organization

logger = logging.getLogger("uvicorn.error")


def create_app() -> FastAPI:
    engine = database_engine(Settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="LANBridge", lifespan=lifespan)

    @app.get("/health/live")
    def live() -> dict[str, Literal["alive"]]:
        return {"status": "alive"}

    @app.get(
        "/health/ready",
        responses={503: {"description": "Database or schema unavailable"}},
    )
    def ready() -> dict[str, Literal["ready"]]:
        try:
            with engine.connect() as connection:
                connection.execute(select(Organization).limit(0))
        except SQLAlchemyError as exc:
            logger.warning("Database readiness failed (%s)", type(exc).__name__)
            raise HTTPException(503, "Database unavailable") from None
        return {"status": "ready"}

    return app
