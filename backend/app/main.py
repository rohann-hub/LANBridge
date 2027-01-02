import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import agents, auth, metrics, organizations
from app.database import Settings, database_engine
from app.mail import AuthSettings
from app.models import Base

logger = logging.getLogger("uvicorn.error")


def create_app() -> FastAPI:
    engine = database_engine(Settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="LANBridge", version="0.4.0", lifespan=lifespan)

    app.state.engine = engine
    app.state.limiter = FixedWindowRateLimiter(MemoryStorage())
    app.state.auth = AuthSettings()
    for router in (auth.router, organizations.router, agents.router, metrics.router):
        app.include_router(router, prefix="/api/v1")

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        # Never echo passwords, invitation codes or tokens in validation errors.
        return JSONResponse(
            {"detail": [{"loc": e["loc"], "type": e["type"]} for e in exc.errors()]},
            422,
        )

    @app.exception_handler(IntegrityError)
    async def conflict(request, exc):
        return JSONResponse({"detail": "Record conflicts with existing data"}, 409)

    @app.exception_handler(SQLAlchemyError)
    async def unavailable(request, exc):
        logger.warning("Database request failed (%s)", type(exc).__name__)
        return JSONResponse({"detail": "Database unavailable"}, 503)

    @app.get("/health/live")
    def live() -> dict[str, Literal["alive"]]:
        return {"status": "alive"}

    @app.get(
        "/health/ready",
        responses={503: {"description": "Database or schema unavailable"}},
    )
    def ready() -> dict[str, Literal["ready"]]:
        with engine.connect() as connection:
            for table in Base.metadata.sorted_tables:
                connection.execute(select(table).limit(0))
        return {"status": "ready"}

    return app
