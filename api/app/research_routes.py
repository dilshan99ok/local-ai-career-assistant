from datetime import date
from threading import Lock
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from . import ai_usage, company_search
from .ai_settings import local
from .company import Companies, ResearchError, source_url
from .company_sites import lookup_payload, public_name, suggest
from .letter_brief import letter_brief
from .repository import SnapshotError

router = APIRouter(prefix="/api/jobs/{job_id}/company")
search_lock = Lock()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)


class Identity(Input):
    kind: Literal["direct","agency","unknown"]
    name: str = Field(default="",max_length=120)
    site: str = Field(default="",max_length=500)


class Lookup(Input):
    name: str = Field(min_length=1,max_length=120)
    kind: Literal["direct","agency"]


class Linked(Input):
    employer: int = Field(gt=0)


class Search(Linked):
    refresh: bool = False


class Notes(Input):
    employer: int | None
    interest: str = Field(max_length=600)
    contribution: str = Field(max_length=600)


class Manual(Linked):
    category: Literal["Overview","Services","Values","Developments"]
    summary: str = Field(min_length=5,max_length=320)
    passage: str = Field(min_length=10,max_length=1200)
    url: str = Field(max_length=1500)
    published: date | None = None


class Change(Linked):
    selected: bool | None = None
    summary: str | None = Field(default=None,min_length=5,max_length=320)
    remove: bool = False


class SourcePage(Linked):
    url: str = Field(min_length=1,max_length=1500)


@router.post("/passages")
def passages(job_id: int, request: Request, body: SourcePage):
    local(request)
    company = repo(request).read(job_id)["company"]
    if not company or company["id"] != body.employer or request.app.state.job_intakes.get_job(job_id).advertiser["review"]:
        raise ResearchError("Check the employer before reading this page.")
    return {"passages": company_search.source_passages(body.url)}


def repo(request):
    return Companies(request.app.state.settings.database_path)


@router.get("")
def workspace(job_id: int, request: Request):
    store = repo(request)
    state = store.read(job_id)
    job = request.app.state.job_intakes.get_job(job_id)
    try:
        snapshot = request.app.state.repository.load_studio_snapshot(job_id)
    except (SnapshotError, ValueError, KeyError, TypeError, AttributeError):
        # A missing or malformed saved CV review must not block independent research.
        snapshot = None
    answers = store.confirmations(snapshot.recommended_cv.id) if snapshot and snapshot.state == "ready" else {}
    state["advertiser"] = job.advertiser
    state["brief"] = letter_brief(job.raw_description or "", state, snapshot, answers)
    del state["notes"]
    model = request.app.state.studio_settings.routes().get("research")
    company = state["company"]
    state["suggestion"] = None if job.advertiser["kind"] != "direct" or company and (company["site"] or company["kind"]!="direct" or
        company["name"].casefold()!=job.company.casefold()) else suggest(
        job.company, store.known_sites(job.company), job.source_url, job.raw_description, job.contact_email)
    # Bound the reservation for an edited client name of up to 120 Unicode characters.
    state["lookup_hold"] = (ai_usage.reservation(lookup_payload("🌏"*120,model))/ai_usage.UNITS
                            if model in ai_usage.RATES else None)
    state["reserve"] = None
    if not job.advertiser["review"] and company and company["id"] and company["site"] and model in ai_usage.RATES:
        body = company_search.payload(company["name"],company["site"],model)
        state["reserve"] = ai_usage.reservation(body)/ai_usage.UNITS
    return state


@router.post("/lookup")
def lookup(job_id: int, request: Request, body: Lookup):
    local(request)
    name = public_name(body.name)
    store = repo(request)
    listing = store.read(job_id)
    if body.kind == "agency" and name.casefold() == listing["listed"].strip().casefold():
        raise ResearchError("Enter the client name instead of the agency.")
    if not search_lock.acquire(blocking=False):
        raise HTTPException(409,"Research already running. Try again shortly.")
    try:
        return company_search.lookup(name)
    finally:
        search_lock.release()


@router.post("/identify")
def identify(job_id: int, request: Request, body: Identity):
    local(request)
    repo(request).identify(job_id,body.kind,body.name,body.site)
    return workspace(job_id,request)


@router.post("/notes")
def notes(job_id: int, request: Request, body: Notes):
    local(request)
    repo(request).save_notes(job_id,body.employer,body.interest,body.contribution)
    return workspace(job_id,request)


@router.post("/search")
def research(job_id: int, request: Request, body: Search):
    local(request)
    if not search_lock.acquire(blocking=False):
        raise HTTPException(409,"Research already running. Try again shortly.")
    try:
        data = repo(request)
        company = data.read(job_id)["company"]
        if (not company or not company["site"] or company["id"] != body.employer
                or request.app.state.job_intakes.get_job(job_id).advertiser["review"]):
            raise ResearchError("Confirm the employer before starting research.")
        if body.refresh or not company["refreshed"]:
            facts = company_search.search(company)
            data.save(job_id,body.employer,facts,refresh=True)
        return workspace(job_id,request)
    finally:
        search_lock.release()


@router.post("/facts")
def manual(job_id: int, request: Request, body: Manual):
    local(request)
    source_url(body.url)
    if body.published and body.published > date.today():
        raise ResearchError("Check the publication date.")
    repo(request).save(job_id,body.employer,[body.model_dump(mode="json")])
    return workspace(job_id,request)


@router.patch("/facts/{fact_id}")
def update(job_id: int, fact_id: int, request: Request, body: Change):
    local(request)
    if sum((body.selected is not None,body.summary is not None,body.remove)) != 1:
        raise ResearchError("Choose one change at a time.")
    if body.selected and request.app.state.job_intakes.get_job(job_id).advertiser["review"]:
        raise ResearchError("Review the advertiser before including findings.")
    repo(request).change(job_id,body.employer,fact_id,body.selected,body.summary)
    return workspace(job_id,request)
