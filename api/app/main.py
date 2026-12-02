from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import ConfigurationError, Settings
from .models import ApiError, StudioSnapshot
from .repository import SnapshotError, V1SnapshotRepository


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active_settings = settings or Settings.from_environment()
        active_settings.validate()
        app.state.settings = active_settings
        app.state.repository = V1SnapshotRepository(active_settings.database_path)
        yield

    app = FastAPI(
        title="AI Job Assistant v2 API",
        version="0.1.0",
        lifespan=lifespan,
    )
    configured_origins = settings.cors_origins if settings else ("http://localhost:5173",)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(configured_origins),
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.exception_handler(SnapshotError)
    async def snapshot_error(_request: Request, error: SnapshotError) -> JSONResponse:
        status = 404 if error.code == "JOB_NOT_FOUND" else 409
        payload = ApiError(code=error.code, message=str(error))
        return JSONResponse(status_code=status, content=payload.model_dump())

    @app.exception_handler(ConfigurationError)
    async def configuration_error(_request: Request, error: ConfigurationError) -> JSONResponse:
        payload = ApiError(code="UNSAFE_CONFIGURATION", message=str(error))
        return JSONResponse(status_code=500, content=payload.model_dump())

    @app.get("/api/health")
    def health(request: Request) -> dict:
        return {"status": "ok", "database": "isolated-development", "read_only": True}

    @app.get(
        "/api/jobs/{job_id}/studio",
        response_model=StudioSnapshot,
        responses={404: {"model": ApiError}, 409: {"model": ApiError}},
    )
    def studio(job_id: int, request: Request) -> StudioSnapshot:
        return request.app.state.repository.load_studio_snapshot(job_id)

    return app


app = create_app()
