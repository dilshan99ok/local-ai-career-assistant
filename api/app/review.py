"""Read-only application checks against the selected document, never a hiring score."""
import json
import hashlib
from contextlib import closing

from fastapi import APIRouter, Request, HTTPException

from . import letters
from .ai_settings import local
from .cv_library import extract_docx_text
from .recommendation import _tokens
from .studio_terms import alignment, requested_terms
from .v1_compat import parse_sections

router = APIRouter(prefix="/api/jobs/{job_id}/review")


@router.post("/source/{profile_id}")
def select(job_id: int, profile_id: int, request: Request):
    local(request)
    try:
        result = request.app.state.recommendation.recommend(job_id, choice=profile_id)
    except ValueError as error:
        raise HTTPException(409, "Choose an active, readable CV.") from error
    if result["state"] != "ready":
        raise HTTPException(409, "This CV is no longer available.")
    return {"selected": result["selected_profile_id"]}


def checks(text, terms, description, criteria):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    passages = [(line, _tokens(line)) for line in lines if len(line) > 14 and "@" not in line]
    required = []
    for item in criteria:
        if item.strength != "required":
            continue
        words = _tokens(item.text)
        hits, passage = max(((len(words & tokens), line) for line, tokens in passages), default=(0, ""))
        required.append({"text": item.text, "passage": passage if hits and hits >= min(2, len(words)) else ""})
    return dict(terms=alignment(terms, text, description, include_objectives=True), required=required)


def letter_checks(data, version):
    body = version["body"]
    normal = lambda s: " ".join(s.casefold().split())
    audience = data["audience"]
    warnings = []
    if version["context"] != data["context"]:
        warnings.append("The brief has changed since this version was written.")
    if not normal(body).startswith(normal(data["greeting"])):
        warnings.append("Check the greeting against the current contact.")
    if normal(data["inputs"]["role"]) not in normal(body):
        warnings.append("Check the role title.")
    employer = audience["employer"]
    if employer and normal(employer) not in normal(body):
        warnings.append("Check the employer name.")
    if audience["kind"] == "unknown":
        warnings.append("Client undisclosed. Check that the letter does not name a client.")
    if data["applicant"] and not normal(body).endswith(normal(data["applicant"])):
        warnings.append("Check your name at the end.")
    return dict(id=version["id"], created_at=version["created_at"], body=body, warnings=warnings)


def working_copy(db, job_id, selected, source):
    edits = db.execute(
        "SELECT s.* FROM v2_tailoring_drafts d JOIN v2_tailoring_suggestions s ON s.draft_id=d.id "
        "WHERE d.job_id=? AND d.source_profile_id=? AND d.source_text_sha256=? AND s.action_state='accepted'",
        (job_id, selected, hashlib.sha256(source.encode()).hexdigest())).fetchall()
    if not edits:
        return None
    sections = parse_sections(source)
    for edit in edits:
        section = next((s for s in sections if s["name"] == edit["section_name"]), None)
        index = edit["item_index"]
        if not section or not 0 <= index < len(section["items"]) or edit["review_required"]:
            return None
        item = section["items"][index]
        if item["text"] != edit["original_text"]:
            return None
        item["text"] = edit["edited_text"] or edit["proposed_text"]
    return "\n".join(i["text"] for s in sections for i in s["items"])


@router.get("")
def review(job_id: int, request: Request, document: int | None = None):
    state = request.app.state
    job = state.job_intakes.get_job(job_id)
    description = job.raw_description or ""
    ranking = state.recommendation.recommend(job_id, preview=True)
    versions = job.tailored_versions
    if document is None and versions:
        document = versions[0]["id"]
    selected = None
    source = ""
    provenance = None
    with closing(state.recommendation._connect()) as db:
        for table in ("v2_cv_recommendations", "job_resume_recommendations"):
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
                continue
            row = db.execute(f"SELECT result_json FROM {table} WHERE job_id=?", (job_id,)).fetchone()
            if row:
                selected = json.loads(row[0]).get("selected_profile_id")
                break
        if selected:
            row = db.execute("SELECT resume_text FROM resume_profiles WHERE id=?", (selected,)).fetchone()
            source = (row[0] or "") if row else ""
        skills = [dict(row) for row in db.execute("SELECT raw_skill,specific_skill FROM job_skills WHERE job_id=?", (job_id,))]
        working = working_copy(db, job_id, selected, source) if source else None
        if document:
            row = db.execute("SELECT d.source_profile_id FROM v2_job_documents j JOIN v2_tailoring_exports e "
                             "ON e.output_blob_sha256=j.digest JOIN v2_tailoring_drafts d ON d.id=e.draft_id "
                             "WHERE j.job_id=? AND d.job_id=j.job_id AND j.id=? ORDER BY e.id DESC LIMIT 1",
                             (job_id, document)).fetchone()
            provenance = row[0] if row else None
    text = extract_docx_text(state.tailoring.document(job_id, document)) if document else source
    terms = requested_terms(skills, description)
    letter = letters.read(job_id, request)
    criteria = state.analysis.get(job_id).criteria
    return dict(selected=selected, suggested=ranking.get("suggested"), candidates=ranking.get("candidates", []),
                versions=versions, document=document, provenance=provenance,
                check=checks(text, terms, description, criteria) if text else None,
                working=checks(working, terms, description, criteria) if working else None,
                letters=[letter_checks(letter, version) for version in letter["versions"]],
                research=letter["inputs"]["research"], greeting=letter["greeting"], role=letter["inputs"]["role"],
                audience=letter["audience"])
