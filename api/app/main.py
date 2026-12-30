from __future__ import annotations

from contextlib import asynccontextmanager
from io import BytesIO
import logging
import os
from pathlib import Path
from urllib.parse import quote
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from .models import ExperienceAnswer
from .config import ConfigurationError, Settings
from .migrations import MIGRATION_VERSION, ensure_v2_schema, schema_status
from .job_intake import IntakeError, JobIntakeRepository, SafeUrlFetcher
from .job_analysis import JobAnalysisError, JobAnalysisRepository
from .models import (
    Application,
    ApplicationStatusEvent,
    ApplicationUpdate,
    ApiError,
    JobConfirmation,
    JobDetail,
    JobDetailUpdate,
    JobDetailsProposal,
    ApplyDetectedDetails,
    JobDetailsOptions,
    JobAnalysis,
    JobAnalysisUpdate, GatedPassageRequest, GatedPassageProposal,
    DescriptionCorrection,
    CvLibraryItem,
    CvUpdate,
    ResearchWorkspace,
    JobIntake,
    JobIntakeCreate,
    JobIntakeUpdate,
    JobListResponse,
    DashboardSummary,
    FollowUpEvent,
    StudioSnapshot,
    SuggestionUpdate,
    TailoringDraft,
)
from .repository import SnapshotError, V1SnapshotRepository
from .recommendation import RecommendationRepository
from .tailoring import TailoringError, TailoringRepository
from .tracking import ApplicationNotFound, TrackingRepository
from .cv_library import CvLibraryRepository, CvValidationError
from .categories import CategoryError, CategoryRepository, BUILTIN_CATEGORIES, category_value
from pydantic import BaseModel, ConfigDict

class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str

class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str | None = None
    status: str | None = None

logger = logging.getLogger(__name__)


from . import ai_usage
from .company import ResearchError
from .research_routes import router as research_router
from .letters import router as letter_router
from .ai_settings import StudioSettings, router as settings_router


def create_app(
    settings: Settings | None = None,
    *,
    intake_fetcher: SafeUrlFetcher | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active_settings = settings or Settings.from_environment()
        active_settings.validate()
        ensure_v2_schema(active_settings.database_path)
        logger.info("v2 schema version=%s", MIGRATION_VERSION)
        app.state.settings = active_settings
        app.state.repository = V1SnapshotRepository(active_settings.database_path)
        settings_dir = active_settings.database_path.parent if settings else Path(os.environ["LOCALAPPDATA"]) / "AI Job Assistant v2" if os.getenv("LOCALAPPDATA") else active_settings.database_path.parent
        app.state.studio_settings = StudioSettings(settings_dir / "studio.dpapi")
        app.state.tailoring = TailoringRepository(active_settings.database_path, app.state.studio_settings)
        app.state.job_intakes = JobIntakeRepository(
            active_settings.database_path, intake_fetcher
        )
        app.state.analysis = JobAnalysisRepository(active_settings.database_path)
        app.state.tracking = TrackingRepository(active_settings.database_path)
        app.state.recommendation = RecommendationRepository(active_settings.database_path)
        app.state.cv_library = CvLibraryRepository(active_settings.database_path)
        yield

    app = FastAPI(
        title="AI Job Assistant v2 API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(settings_router)
    app.include_router(research_router)
    app.include_router(letter_router)

    @app.exception_handler(ResearchError)
    @app.exception_handler(ai_usage.BudgetError)
    async def research_error(_request: Request, error: ValueError):
        return JSONResponse(status_code=409,content={"message":str(error)})

    @app.exception_handler(CategoryError)
    async def category_error(_request: Request, error: CategoryError):
        return JSONResponse(status_code=error.status, content={'message': str(error)})

    @app.get('/api/categories')
    def categories(request: Request, include_archived: bool = False):
        return CategoryRepository(request.app.state.settings.database_path).list(include_archived)

    @app.post('/api/categories')
    def create_category(payload: CategoryCreate, request: Request):
        return CategoryRepository(request.app.state.settings.database_path).create(payload.name)

    @app.patch('/api/categories/{category_id}')
    def update_category(category_id: int, payload: CategoryUpdate, request: Request):
        return CategoryRepository(request.app.state.settings.database_path).update(category_id, payload.model_dump(exclude_unset=True))

    @app.delete('/api/categories/{category_id}', status_code=204)
    def delete_category(category_id: int, request: Request):
        CategoryRepository(request.app.state.settings.database_path).delete(category_id)
        return Response(status_code=204)
    @app.exception_handler(CvValidationError)
    async def cv_validation_error(_request: Request, error: CvValidationError) -> JSONResponse:
        return JSONResponse(status_code=error.status_code, content={"code": error.code, "message": str(error)})
    @app.middleware("http")
    async def cache_policy(request: Request, call_next):
        token = ai_usage.current.set(getattr(request.app.state, "studio_settings", None))
        parts = request.url.path.split("/")
        job_token = ai_usage.job.set(int(parts[3]) if len(parts)>3 and parts[1:3] == ["api","jobs"] and parts[3].isascii() and parts[3].isdigit() and len(parts[3]) < 19 else None)
        try:
            response = await call_next(request)
        finally:
            ai_usage.current.reset(token)
            ai_usage.job.reset(job_token)
        path = request.url.path
        if path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        elif path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response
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

    @app.exception_handler(JobAnalysisError)
    async def job_analysis_error(_request: Request, error: JobAnalysisError) -> JSONResponse:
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

    @app.exception_handler(IntakeError)
    async def intake_error(_request: Request, error: IntakeError) -> JSONResponse:
        payload = ApiError(code=error.code, message=str(error))
        return JSONResponse(status_code=error.status_code, content=payload.model_dump())

    @app.exception_handler(ApplicationNotFound)
    async def application_not_found(_request: Request, error: ApplicationNotFound) -> JSONResponse:
        payload = ApiError(code=error.code, message=str(error))
        return JSONResponse(status_code=404, content=payload.model_dump())

    @app.get("/api/health")
    def health(request: Request) -> dict:
        schema = schema_status(request.app.state.settings.database_path)
        return {
            "status": "ok",
            "version": app.version,
            "database": "isolated-development",
            "source_records_read_only": True,
            "v2_drafts_writable": True,
            **schema,
        }

    @app.get("/api/jobs", response_model=JobListResponse)
    def jobs(request: Request, search: str = "", state: str = "", work_mode: str = "", status: str = "", sort: str = "date", order: str | None = None, field: str = "", page: int = 1, page_size: int = 25, eligibility: str = "") -> JobListResponse:
        items = request.app.state.job_intakes.list_jobs(search, state, work_mode, status, sort, field, page, page_size, order, eligibility)
        total = len(request.app.state.job_intakes.list_jobs(search, state, work_mode, status, sort, field, order=order, eligibility=eligibility))
        return JobListResponse(items=items, total=total)

    @app.get("/api/dashboard/summary", response_model=DashboardSummary)
    def dashboard_summary(request: Request) -> DashboardSummary:
        return request.app.state.tracking.dashboard_summary()

    @app.get("/api/job-details/options", response_model=JobDetailsOptions)
    def job_details_options(request: Request) -> JobDetailsOptions:
        from .job_details import JOB_FIELDS, WORK_ARRANGEMENTS
        return JobDetailsOptions(work_arrangements=list(WORK_ARRANGEMENTS), fields=[row['name'] for row in CategoryRepository(request.app.state.settings.database_path).list()], states=["ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA", "Unknown"])

    @app.get("/api/cvs")
    def cvs(request: Request, include_archived: bool = False, category: str | None = None):
        return request.app.state.cv_library.list(include_archived, category)

    @app.get("/api/cvs/pool")
    def cv_pool(request: Request): return request.app.state.cv_library.pool()

    @app.get("/api/cvs/{cv_id}")
    def cv_detail(cv_id: int, request: Request): return request.app.state.cv_library.detail(cv_id)

    @app.get("/api/cvs/{cv_id}/preview")
    def cv_preview(cv_id: int, request: Request, hide_contact: bool = True): return request.app.state.cv_library.preview(cv_id, hide_contact)

    @app.get("/api/cvs/{cv_id}/download")
    def cv_download(cv_id: int, request: Request, version: int | None = None):
        data, filename = request.app.state.cv_library.download(cv_id, version)
        return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": f'attachment; filename="{quote(filename)}"'})

    @app.post("/api/cvs")
    async def cv_create(request: Request):
        async with request.form() as form:
            upload = form.get("file")
            if upload is None or not hasattr(upload, "read"): raise CvValidationError("FILE_REQUIRED", "Choose a DOCX file.")
            return request.app.state.cv_library.create(str(form.get("label") or ""), str(form.get("category") or ""), await upload.read(), str(getattr(upload, "filename", "")), str(form.get("make_primary") or "false").lower() == "true")

    @app.patch("/api/cvs/{cv_id}")
    def cv_update(cv_id: int, payload: CvUpdate, request: Request): return request.app.state.cv_library.update(cv_id, payload.model_dump(exclude_unset=True))

    @app.put("/api/cvs/{cv_id}/file")
    async def cv_replace(cv_id: int, request: Request):
        async with request.form() as form:
            upload = form.get("file")
            if upload is None or not hasattr(upload, "read"): raise CvValidationError("FILE_REQUIRED", "Choose a DOCX file.")
            return request.app.state.cv_library.replace(cv_id, await upload.read(), str(getattr(upload, "filename", "")))

    @app.delete("/api/cvs/{cv_id}", status_code=204, response_class=Response)
    def cv_delete(cv_id: int, request: Request):
        request.app.state.cv_library.delete(cv_id)
        return Response(status_code=204)

    @app.get("/api/jobs/{job_id}/research", response_model=ResearchWorkspace)
    def research(job_id: int, request: Request) -> ResearchWorkspace:
        request.app.state.job_intakes.get_job(job_id)
        return request.app.state.repository.load_research(job_id)

    @app.get("/api/applications", response_model=list[Application])
    def applications(request: Request, search: str = "", status: str = "", sort: str = "date") -> list[Application]:
        return request.app.state.tracking.list_applications(search, status, sort)

    @app.patch("/api/applications/{application_id}", response_model=Application)
    def update_application(application_id: int, payload: ApplicationUpdate, request: Request) -> Application:
        return request.app.state.tracking.update(application_id, payload.model_dump(exclude_unset=True))

    @app.post("/api/applications/{application_id}/follow-up", response_model=Application)
    def mark_followed_up(application_id: int, request: Request, expected_date: str) -> Application:
        current = request.app.state.tracking.get(application_id)
        if (current.follow_up_date or "") != (expected_date or ""):
            raise HTTPException(status_code=409, detail="This reminder changed. Refresh and try again.")
        return request.app.state.tracking.mark_followed_up(application_id, expected_date)

    @app.delete("/api/applications/{application_id}/follow-up", response_model=Application)
    def remove_follow_up(application_id: int, request: Request, expected_date: str) -> Application:
        return request.app.state.tracking.clear_follow_up(application_id, expected_date)

    @app.post("/api/applications/{application_id}/reminder", response_model=Application)
    def set_reminder(application_id: int, request: Request) -> Application:
        return request.app.state.tracking.set_reminder(application_id)

    @app.delete("/api/applications/{application_id}/reminder", response_model=Application)
    def remove_reminder(application_id: int, request: Request) -> Application:
        current = request.app.state.tracking.get(application_id)
        if current.follow_up_date:
            return request.app.state.tracking.clear_follow_up(application_id, current.follow_up_date)
        return current

    @app.get("/api/applications/{application_id}", response_model=Application)
    def application(application_id: int, request: Request) -> Application:
        return request.app.state.tracking.get(application_id)

    @app.get("/api/applications/{application_id}/status-history", response_model=list[ApplicationStatusEvent])
    def application_status_history(application_id: int, request: Request) -> list[ApplicationStatusEvent]:
        return request.app.state.tracking.status_history(application_id)

    @app.get("/api/applications/{application_id}/follow-up-history", response_model=list[FollowUpEvent])
    def follow_up_history(application_id: int, request: Request) -> list[FollowUpEvent]:
        return request.app.state.tracking.follow_up_history(application_id)

    @app.delete("/api/applications/{application_id}", status_code=204, response_class=Response)
    def delete_application(application_id: int, request: Request) -> Response:
        request.app.state.tracking.delete(application_id)
        return Response(status_code=204)

    @app.get("/api/jobs/{job_id}", response_model=JobDetail)
    def job(job_id: int, request: Request) -> JobDetail:
        return request.app.state.job_intakes.get_job(
            job_id, request.app.state.analysis.details_overrides(job_id)
        )

    @app.patch("/api/jobs/{job_id}", response_model=JobDetail)
    def update_job(job_id: int, payload: JobDetailUpdate, request: Request) -> JobDetail:
        current = request.app.state.job_intakes.get_job(job_id)
        values = payload.model_dump(exclude_unset=True)
        def normalise(key: str, value):
            if key == "work_mode" and value in {None, "", "Unknown"}: return None
            if key in {"state_territory", "field"} and value in {None, "", "Not set"}: return None
            return value
        changed = {key for key, value in values.items() if normalise(key, value) != normalise(key, getattr(current, key, None))}
        if 'field' in values:
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(request.app.state.settings.database_path)) as con:
                values['field'] = category_value(con, normalise('field', values['field']), current.field)
        request.app.state.analysis.update_details(job_id, values)
        if 'field' in values:
            request.app.state.job_intakes.update_field(job_id, values['field'])
        request.app.state.job_intakes.mark_user_sources(job_id, changed)
        return request.app.state.job_intakes.get_job(
            job_id, request.app.state.analysis.details_overrides(job_id)
        )

    @app.post("/api/jobs/{job_id}/detect-details", response_model=JobDetailsProposal)
    def detect_job_details(job_id: int, request: Request) -> JobDetailsProposal:
        request.app.state.job_intakes.get_job(job_id)
        return JobDetailsProposal(**request.app.state.job_intakes.detect_details(job_id))

    @app.post("/api/jobs/{job_id}/apply-detected-details", response_model=JobDetail)
    def apply_detected_job_details(job_id: int, payload: ApplyDetectedDetails, request: Request) -> JobDetail:
        request.app.state.job_intakes.get_job(job_id)
        return request.app.state.job_intakes.apply_detected_details(job_id, payload)

    @app.get("/api/jobs/{job_id}/analysis", response_model=JobAnalysis)
    def analysis(job_id: int, request: Request) -> JobAnalysis:
        return request.app.state.analysis.get(job_id)

    @app.get("/api/jobs/{job_id}/description-correction", response_model=DescriptionCorrection)
    def description_correction(job_id: int, request: Request) -> DescriptionCorrection:
        correction = request.app.state.job_intakes.description_correction(job_id)
        if correction is None:
            raise HTTPException(status_code=404, detail="No description correction is available.")
        return correction

    @app.post("/api/jobs/{job_id}/description-correction/accept", response_model=DescriptionCorrection)
    def accept_description_correction(job_id: int, request: Request) -> DescriptionCorrection:
        return request.app.state.job_intakes.accept_description_correction(job_id)

    @app.post("/api/jobs/{job_id}/analysis", response_model=JobAnalysis)
    def analyse_job(job_id: int, request: Request) -> JobAnalysis:
        return request.app.state.analysis.analyse(job_id)

    @app.patch("/api/jobs/{job_id}/analysis", response_model=JobAnalysis)
    def update_analysis(job_id: int, payload: JobAnalysisUpdate, request: Request) -> JobAnalysis:
        return request.app.state.analysis.update_analysis(job_id, payload)

    @app.post("/api/jobs/{job_id}/analysis/split-by-headings", response_model=GatedPassageProposal)
    def split_analysis_passage(job_id: int, payload: GatedPassageRequest, request: Request) -> GatedPassageProposal:
        return request.app.state.analysis.split_by_headings(job_id, payload.passage)

    @app.post("/api/jobs/{job_id}/analysis/confirm-split", response_model=JobAnalysis)
    def confirm_analysis_split(job_id: int, payload: GatedPassageRequest, request: Request) -> JobAnalysis:
        return request.app.state.analysis.confirm_split(job_id, payload.passage, payload.items)

    @app.post("/api/jobs/{job_id}/analysis/ignore-passage", response_model=JobAnalysis)
    def ignore_analysis_passage(job_id: int, payload: GatedPassageRequest, request: Request) -> JobAnalysis:
        return request.app.state.analysis.ignore_passage(job_id, payload.passage)

    @app.post("/api/jobs/{job_id}/analysis/edit-manually", response_model=JobAnalysis)
    def edit_analysis_passage(job_id: int, payload: GatedPassageRequest, request: Request) -> JobAnalysis:
        return request.app.state.analysis.edit_manually(job_id, payload.passage, payload.items)

    @app.post("/api/job-intakes", response_model=JobIntake, status_code=201)
    def create_job_intake(payload: JobIntakeCreate, request: Request) -> JobIntake:
        if payload.input_method == "url" and not payload.source_url:
            raise IntakeError("URL_REQUIRED", "Enter a job URL.")
        if payload.input_method == "url" and urlsplit(payload.source_url or "").scheme.lower() not in {"http", "https"}:
            raise IntakeError("UNSUPPORTED_URL", "Use an HTTP or HTTPS job URL.")
        if payload.input_method == "text" and not payload.source_text:
            raise IntakeError("DESCRIPTION_REQUIRED", "Paste the job description.")
        return request.app.state.job_intakes.create(payload)

    @app.get("/api/job-intakes/{intake_id}", response_model=JobIntake)
    def get_job_intake(intake_id: int, request: Request) -> JobIntake:
        return request.app.state.job_intakes.get(intake_id)

    @app.post("/api/job-intakes/{intake_id}/analyse", response_model=JobIntake)
    def analyse_job_intake(intake_id: int, request: Request) -> JobIntake:
        return request.app.state.job_intakes.analyse(intake_id)

    @app.patch("/api/job-intakes/{intake_id}", response_model=JobIntake)
    def update_job_intake(
        intake_id: int, payload: JobIntakeUpdate, request: Request
    ) -> JobIntake:
        return request.app.state.job_intakes.update(intake_id, payload)

    @app.post(
        "/api/job-intakes/{intake_id}/confirm", response_model=JobConfirmation
    )
    def confirm_job_intake(intake_id: int, request: Request) -> JobConfirmation:
        job_id = request.app.state.job_intakes.confirm(intake_id)
        intake = request.app.state.job_intakes.get(intake_id)
        try:
            application = request.app.state.tracking.ensure_for_job(job_id)
        except Exception as error:
            logger.exception("job confirmation failed at tracking stage intake_id=%s job_id=%s", intake_id, job_id)
            raise IntakeError("CONFIRMATION_TRACKING_FAILED", "The job was saved, but its application tracking record could not be created. Check the API log.", status_code=500) from error
        contact = {key: getattr(intake, key) for key in ("contact_name", "contact_role", "contact_email", "contact_phone") if getattr(intake, key)}
        if contact:
            try:
                request.app.state.tracking.update(application.id, contact)
            except Exception as error:
                logger.exception("job confirmation failed at contact stage intake_id=%s job_id=%s", intake_id, job_id)
                raise IntakeError("CONFIRMATION_CONTACT_FAILED", "The job was saved, but its contact details could not be stored. Check the API log.", status_code=500) from error
        analysis = request.app.state.analysis
        try:
            if analysis.get(job_id).state == "not_assessed" and intake.state_territory:
                # Some imported v1 schemas have no state column.
                analysis.analyse(job_id)
                analysis.update_details(job_id, {"state_territory": intake.state_territory})
            elif analysis.get(job_id).state == "not_assessed":
                analysis.analyse(job_id)
        except Exception as error:
            logger.exception("job confirmation failed at analysis stage intake_id=%s job_id=%s", intake_id, job_id)
            raise IntakeError("CONFIRMATION_ANALYSIS_FAILED", "The job was saved, but its analysis could not be completed. Check the API log.", status_code=500) from error
        try:
            request.app.state.recommendation.ensure_for_job(job_id)
        except Exception as error:
            logger.exception("job confirmation failed at recommendation stage intake_id=%s job_id=%s", intake_id, job_id)
            raise IntakeError("CONFIRMATION_RECOMMENDATION_FAILED", "The job was saved, but CV recommendation could not be completed. Check the API log.", status_code=500) from error
        return JobConfirmation(job_id=job_id)

    from .review import router as review_router
    app.include_router(review_router)

    @app.post("/api/jobs/{job_id}/recommendation")
    def rerun_recommendation(job_id: int, request: Request) -> dict:
        return request.app.state.recommendation.rerun(job_id)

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

    @app.post("/api/jobs/{job_id}/draft/optimise", response_model=TailoringDraft)
    def optimise_cv(job_id: int, request: Request):
        return request.app.state.tailoring.optimise_cv(job_id)

    @app.post("/api/jobs/{job_id}/draft/refine", response_model=TailoringDraft)
    def refine_profile(job_id: int, request: Request):
        return request.app.state.tailoring.rewrite(job_id)

    @app.put("/api/jobs/{job_id}/draft/experience", response_model=TailoringDraft)
    def answer_experience(job_id: int, payload: ExperienceAnswer, request: Request):
        return request.app.state.tailoring.answer(job_id, payload.term, payload.context)

    @app.get("/api/jobs/{job_id}/documents/{version}")
    def saved_document(job_id: int, version: int, request: Request):
        content = request.app.state.tailoring.document(job_id, version)
        return Response(content, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition": f'attachment; filename="job-{job_id}-v{version}.docx"'})

    @app.post("/api/jobs/{job_id}/draft/layout", response_model=TailoringDraft)
    def check_layout(job_id: int, request: Request):
        from .ai_settings import local
        local(request)
        return request.app.state.tailoring.verify_layout(job_id)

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

    # Registered last so API routes are never shadowed by the client fallback.
    frontend_dist = Path(os.getenv("AIJA_FRONTEND_DIST", str(Path(__file__).resolve().parents[2] / "frontend" / "dist")))

    @app.get("/{frontend_path:path}")
    def frontend(frontend_path: str):
        if not frontend_dist.is_dir():
            return JSONResponse(status_code=503, content={"status": "frontend_build_missing", "message": "The frontend build is missing. Run npm run build in frontend."})
        requested = (frontend_dist / frontend_path).resolve()
        try:
            requested.relative_to(frontend_dist.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="Not found")
        if frontend_path and requested.is_file():
            return FileResponse(requested)
        index = frontend_dist / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse(status_code=503, content={"status": "frontend_build_missing", "message": "The frontend build is missing. Run npm run build in frontend."})

    return app


app = create_app()
