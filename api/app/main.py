from __future__ import annotations

from contextlib import asynccontextmanager
from io import BytesIO
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse

from .config import ConfigurationError, Settings
from .migrations import ensure_v2_schema
from .models import ApiError, StudioSnapshot, SuggestionUpdate, TailoringDraft
from .repository import SnapshotError, V1SnapshotRepository
from .tailoring import TailoringError, TailoringRepository


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active_settings = settings or Settings.from_environment()
        active_settings.validate()
        ensure_v2_schema(active_settings.database_path)
        app.state.settings = active_settings
        app.state.repository = V1SnapshotRepository(active_settings.database_path)
        app.state.tailoring = TailoringRepository(active_settings.database_path)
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
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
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

    @app.exception_handler(TailoringError)
    async def tailoring_error(_request: Request, error: TailoringError) -> JSONResponse:
        status = 404 if error.code == "DRAFT_NOT_FOUND" else 409
        payload = ApiError(code=error.code, message=str(error))
        return JSONResponse(status_code=status, content=payload.model_dump())

    @app.get("/api/health")
    def health(request: Request) -> dict:
        return {
            "status": "ok",
            "database": "isolated-development",
            "source_records_read_only": True,
            "v2_drafts_writable": True,
        }

    @app.get(
        "/api/jobs/{job_id}/studio",
        response_model=StudioSnapshot,
        responses={404: {"model": ApiError}, 409: {"model": ApiError}},
    )
    def studio(job_id: int, request: Request) -> StudioSnapshot:
        return request.app.state.repository.load_studio_snapshot(job_id)

    @app.get("/api/jobs/{job_id}/draft", response_model=TailoringDraft)
    def get_draft(job_id: int, request: Request) -> TailoringDraft:
        return request.app.state.tailoring.get_draft(job_id)

    @app.post("/api/jobs/{job_id}/draft", response_model=TailoringDraft)
    def create_draft(job_id: int, request: Request) -> TailoringDraft:
        return request.app.state.tailoring.create_draft(job_id)

    @app.patch(
        "/api/jobs/{job_id}/draft/suggestions/{suggestion_id}", response_model=TailoringDraft
    )
    def update_suggestion(
        job_id: int, suggestion_id: str, update: SuggestionUpdate, request: Request
    ) -> TailoringDraft:
        return request.app.state.tailoring.update_suggestion(
            job_id, suggestion_id, update.action_state, update.edited_text
        )

    @app.delete("/api/jobs/{job_id}/draft", status_code=204, response_class=Response)
    def discard_draft(job_id: int, request: Request) -> Response:
        request.app.state.tailoring.discard_draft(job_id)
        return Response(status_code=204)

    @app.get("/api/jobs/{job_id}/draft/download")
    def download_draft(job_id: int, request: Request) -> StreamingResponse:
        content, filename, output_hash = request.app.state.tailoring.export_draft(job_id)
        return StreamingResponse(
            BytesIO(content),
            media_type=(
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ),
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
                "X-Document-SHA256": output_hash,
            },
        )

    return app


app = create_app()
