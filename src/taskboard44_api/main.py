"""FastAPI entry point for taskboard44-api."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import structlog
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tasks import PostgresTaskStore, StoreUnavailableError, TaskRepository, get_task_store
from .tasks import router as tasks_router
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()

logger = structlog.get_logger()


class HealthResponse(BaseModel):
    status: str


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    store: TaskRepository = app.state.task_store
    if not store.ping():
        logger.warning("task_store_unavailable", phase="startup")
    try:
        yield
    finally:
        close = getattr(store, "close", None)
        if close is not None:
            close()


def create_app(store: TaskRepository | None = None) -> FastAPI:
    """Build the application; the store defaults to Postgres configured from the environment."""
    application = FastAPI(title="taskboard44-api", version=__version__, lifespan=lifespan)
    application.state.task_store = store or PostgresTaskStore.from_env()
    application.add_middleware(MetricsMiddleware)
    if tracing_enabled():
        FastAPIInstrumentor.instrument_app(application)
    application.include_router(tasks_router)

    @application.exception_handler(StoreUnavailableError)
    async def store_unavailable(request: Request, exc: StoreUnavailableError) -> JSONResponse:
        cause = exc.__cause__ or exc
        logger.error("task_store_unavailable", error_type=type(cause).__name__)
        return JSONResponse(status_code=503, content={"detail": "The task store is unavailable."})

    @application.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Liveness probe: returns 200 as long as the process is responding."""
        return HealthResponse(status="ok")

    @application.get("/ready", response_model=HealthResponse)
    def ready(store: Annotated[TaskRepository, Depends(get_task_store)]) -> Response:
        """Readiness probe: 200 when the task store answers, else 503."""
        if store.ping():
            return JSONResponse({"status": "ready"})
        return JSONResponse(status_code=503, content={"status": "unavailable"})

    @application.get("/ping")
    def ping() -> dict[str, str]:
        """Simple ping endpoint."""
        return {"pong": "taskboard44-api"}

    @application.get("/metrics")
    def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
