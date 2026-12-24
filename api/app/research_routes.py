from datetime import date
from threading import Lock
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from . import ai_usage, company_search
from .ai_settings import local
from .company import Companies, ResearchError, source_url

router = APIRouter(prefix="/api/jobs/{job_id}/company")
search_lock = Lock()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)


class Identity(Input):
    kind: Literal["direct","agency","unknown"]
    name: str = Field(default="",max_length=120)
    site: str = Field(default="",max_length=500)


class Linked(Input):
    employer: int = Field(gt=0)


class Search(Linked):
    refresh: bool = False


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


def repo(request):
    return Companies(request.app.state.settings.database_path)


@router.get("")
def workspace(job_id: int, request: Request):
    state = repo(request).read(job_id)
    model = request.app.state.studio_settings.routes().get("research")
    company = state["company"]
    state["reserve"] = None
    if company and company["id"] and model in ai_usage.RATES:
        body = company_search.payload(company["name"],company["site"],model)
        state["reserve"] = ai_usage.reservation(body)/ai_usage.UNITS
    return state


@router.post("/identify")
def identify(job_id: int, request: Request, body: Identity):
    repo(request).identify(job_id,body.kind,body.name,body.site)
    return workspace(job_id,request)


@router.post("/search")
def research(job_id: int, request: Request, body: Search):
    local(request)
    if not search_lock.acquire(blocking=False):
        raise HTTPException(409,"Research already running. Try again shortly.")
    try:
        data = repo(request)
        company = data.read(job_id)["company"]
        if not company or company["id"] != body.employer:
            raise ResearchError("Confirm the employer before starting research.")
        if body.refresh or not company["refreshed"]:
            facts = company_search.search(company)
            data.save(job_id,body.employer,facts,refresh=True)
        return workspace(job_id,request)
    finally:
        search_lock.release()


@router.post("/facts")
def manual(job_id: int, request: Request, body: Manual):
    source_url(body.url)
    if body.published and body.published > date.today():
        raise ResearchError("Check the publication date.")
    repo(request).save(job_id,body.employer,[body.model_dump(mode="json")])
    return workspace(job_id,request)


@router.patch("/facts/{fact_id}")
def update(job_id: int, fact_id: int, request: Request, body: Change):
    if sum((body.selected is not None,body.summary is not None,body.remove)) != 1:
        raise ResearchError("Choose one change at a time.")
    repo(request).change(job_id,body.employer,fact_id,body.selected,body.summary)
    return workspace(job_id,request)
