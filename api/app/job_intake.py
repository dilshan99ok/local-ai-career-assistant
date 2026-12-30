from __future__ import annotations

import ipaddress
import json
import logging
import re
import socket
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .job_analysis import canonical_state
from .models import ApplyDetectedDetails, DescriptionCorrection, JobDetail, JobIntake, JobIntakeCreate, JobIntakeUpdate, JobListItem, WorkRightsFinding
from .job_details import detect_arrangement, detect_field, detect_state, normalise_arrangement
from .categories import category_value


FETCH_TIMEOUT_SECONDS = 8.0
MAX_REDIRECTS = 4
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
SAFE_REQUEST_HEADERS = {
    "Accept": "text/html,text/plain;q=0.9",
    "User-Agent": "AI-Job-Assistant-v2/0.1",
}

STATE_NAMES = {
    "act": "ACT", "australian capital territory": "ACT", "nsw": "NSW", "new south wales": "NSW",
    "nt": "NT", "northern territory": "NT", "qld": "QLD", "queensland": "QLD",
    "sa": "SA", "south australia": "SA", "tas": "TAS", "tasmania": "TAS",
    "vic": "VIC", "victoria": "VIC", "wa": "WA", "western australia": "WA",
}


def state_conflict(location: str | None, stored_state: str | None) -> tuple[bool, str | None]:
    """Compare an explicitly stored state with a state name found in location text."""
    found = {value for key, value in STATE_NAMES.items() if re.search(rf"\b{re.escape(key)}\b", location or "", re.I)}
    stored = STATE_NAMES.get((stored_state or "").strip().casefold(), (stored_state or "").strip().upper())
    if not found or not stored or stored in {"UNKNOWN", "NOT SPECIFIED"}:
        return False, next(iter(found), None)
    suspected = next(iter(found))
    return stored != suspected, suspected


class IntakeError(RuntimeError):
    def __init__(self, code: str, message: str, *, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class FetchError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class FetchResponse:
    status: int
    headers: dict[str, str]
    body: bytes


Resolver = Callable[[str, int], Iterable[tuple]]
RequestOnce = Callable[[str, float, int], FetchResponse]


class _ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):  # noqa: ANN001
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _default_resolver(hostname: str, port: int) -> Iterable[tuple]:
    return socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)


def _is_forbidden_address(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return not ip.is_global


def validate_public_url(url: str, resolver: Resolver = _default_resolver) -> str:
    candidate = url.strip()
    parsed = urlsplit(candidate)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise FetchError("UNSUPPORTED_URL", "Use an HTTP or HTTPS job URL.")
    if not parsed.hostname:
        raise FetchError("INVALID_URL", "Enter a complete job URL.")
    if parsed.username or parsed.password:
        raise FetchError("URL_CREDENTIALS_BLOCKED", "URLs containing credentials are not allowed.")
    hostname = parsed.hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise FetchError("PRIVATE_DESTINATION", "This URL points to a local or private destination.")
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    try:
        literal = ipaddress.ip_address(hostname)
    except ValueError:
        literal = None
    if literal is not None:
        addresses = [str(literal)]
    else:
        try:
            addresses = sorted({result[4][0] for result in resolver(hostname, port)})
        except (OSError, socket.gaierror) as error:
            raise FetchError("URL_LOOKUP_FAILED", "The job site address could not be resolved.") from error
    if not addresses:
        raise FetchError("URL_LOOKUP_FAILED", "The job site address could not be resolved.")
    if any(_is_forbidden_address(address) for address in addresses):
        raise FetchError("PRIVATE_DESTINATION", "This URL resolves to a local, private or reserved address.")
    return candidate


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def _default_request_once(url: str, timeout: float, max_bytes: int) -> FetchResponse:
    request = Request(url, headers=SAFE_REQUEST_HEADERS, method="GET")
    opener = build_opener(_NoRedirect)
    try:
        response = opener.open(request, timeout=timeout)
    except HTTPError as error:
        response = error
    except (URLError, TimeoutError, OSError) as error:
        raise FetchError("URL_RETRIEVAL_FAILED", "The job page could not be retrieved.") from error
    with response:
        length = response.headers.get("Content-Length")
        if length:
            try:
                declared_length = int(length)
            except ValueError:
                declared_length = 0
            if declared_length > max_bytes:
                raise FetchError("RESPONSE_TOO_LARGE", "The job page is too large to import safely.")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = response.read(min(64 * 1024, max_bytes - total + 1))
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise FetchError("RESPONSE_TOO_LARGE", "The job page is too large to import safely.")
            chunks.append(chunk)
        return FetchResponse(
            status=int(response.status),
            headers={key.lower(): value for key, value in response.headers.items()},
            body=b"".join(chunks),
        )


class SafeUrlFetcher:
    def __init__(
        self,
        *,
        resolver: Resolver = _default_resolver,
        request_once: RequestOnce = _default_request_once,
        timeout: float = FETCH_TIMEOUT_SECONDS,
        max_redirects: int = MAX_REDIRECTS,
        max_bytes: int = MAX_RESPONSE_BYTES,
    ):
        self.resolver = resolver
        self.request_once = request_once
        self.timeout = timeout
        self.max_redirects = max_redirects
        self.max_bytes = max_bytes

    def fetch(self, url: str) -> tuple[str, str]:
        current = url
        for redirect_count in range(self.max_redirects + 1):
            current = validate_public_url(current, self.resolver)
            response = self.request_once(current, self.timeout, self.max_bytes)
            if response.status in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise FetchError("INVALID_REDIRECT", "The job site returned an invalid redirect.")
                if redirect_count >= self.max_redirects:
                    raise FetchError("TOO_MANY_REDIRECTS", "The job site redirected too many times.")
                current = urljoin(current, location)
                continue
            if response.status < 200 or response.status >= 300:
                raise FetchError("URL_RETRIEVAL_FAILED", f"The job site returned HTTP {response.status}.")
            content_type = response.headers.get("content-type", "").lower()
            if content_type and not (content_type.startswith("text/html") or content_type.startswith("text/plain")):
                raise FetchError("UNSUPPORTED_CONTENT", "The URL did not return a readable job page.")
            charset = "utf-8"
            if "charset=" in content_type:
                charset = content_type.split("charset=", 1)[1].split(";", 1)[0].strip()
            try:
                decoded = response.body.decode(charset, errors="replace")
            except LookupError:
                decoded = response.body.decode("utf-8", errors="replace")
            return current, decoded
        raise FetchError("TOO_MANY_REDIRECTS", "The job site redirected too many times.")


class _JobHtmlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.text: list[str] = []
        self.description_parts: list[str] = []
        self.json_ld: list[str] = []
        self._script_type = ""
        self._script_parts: list[str] = []
        self._ignored = 0
        self._description_depth = 0
        self.identity: dict[str, list[str]] = {}
        self._identity_stack: list[str] = []

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form"}
    _DESCRIPTION_MARKERS = (
        "show-more-less-html__markup", "description__text", "jobs-description-content__text",
        "jobs-box__html-content", "job-description", "jobdescription",
    )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        marker = " ".join(filter(None, (attributes.get("id"), attributes.get("class")))).lower()
        void = tag in {"br", "img", "meta", "link", "hr", "input", "source", "wbr", "area", "base", "col", "embed", "param", "track"}
        if not void:
            field = next((key for key, token in (("title", "top-card-layout__title"), ("company", "topcard__org-name-link"), ("location", "topcard__flavor--bullet")) if token in marker.split()), "")
            self._identity_stack.append(field or (self._identity_stack[-1] if self._identity_stack else ""))
        if not void and any(value in marker for value in self._DESCRIPTION_MARKERS):
            self._description_depth = 1
        elif not void and self._description_depth:
            self._description_depth += 1
        if tag in self._SKIP_TAGS:
            self._ignored += 1
        if tag == "script":
            self._script_type = (attributes.get("type") or "").lower()
            self._script_parts = []
        if tag in {"p", "div", "li", "h1", "h2", "h3", "br", "tr"} and not self._ignored:
            self.text.append("\n")
            if tag == "li":
                self.text.append("- ")
            if self._description_depth:
                self.description_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._identity_stack and tag not in {"br", "img", "meta", "link", "hr", "input", "source", "wbr", "area", "base", "col", "embed", "param", "track"}:
            self._identity_stack.pop()
        if tag == "script" and self._script_type == "application/ld+json":
            self.json_ld.append("".join(self._script_parts))
        if tag in self._SKIP_TAGS and self._ignored:
            self._ignored -= 1
        if tag in {"p", "div", "li", "h1", "h2", "h3", "tr"} and not self._ignored:
            self.text.append("\n")
            if self._description_depth:
                self.description_parts.append("\n")
        if self._description_depth and tag not in {"br", "img", "meta", "link", "hr", "input", "source", "wbr", "area", "base", "col", "embed", "param", "track"}:
            self._description_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._script_type == "application/ld+json" and self._ignored:
            self._script_parts.append(data)
        elif not self._ignored:
            if self._identity_stack and self._identity_stack[-1]:
                self.identity.setdefault(self._identity_stack[-1], []).append(data)
            self.text.append(data)
            if self._description_depth:
                self.description_parts.append(data)


def _job_posting_nodes(value):  # noqa: ANN001
    if isinstance(value, list):
        for item in value:
            yield from _job_posting_nodes(item)
    elif isinstance(value, dict):
        if value.get("@type") == "JobPosting" or "JobPosting" in value.get("@type", []):
            yield value
        for key in ("@graph", "mainEntity", "itemListElement"):
            if key in value:
                yield from _job_posting_nodes(value[key])


def _location_from_json(node: dict) -> str | None:
    locations = node.get("jobLocation")
    if not isinstance(locations, list):
        locations = [locations] if locations else []
    results: list[str] = []
    for location in locations:
        if not isinstance(location, dict):
            continue
        address = location.get("address", location)
        if not isinstance(address, dict):
            continue
        pieces = [address.get("addressLocality"), address.get("addressRegion"), address.get("addressCountry")]
        cleaned = [str(piece).strip() for piece in pieces if piece]
        if cleaned:
            value = ", ".join(cleaned)
            if value not in results:
                results.append(value)
    return "; ".join(results) if results else None


_NOISE_LINE = re.compile(
    r"^(sign in to create job alert|similar jobs|related jobs|recommended jobs|jobs for you|"
    r"get notified about new|cookie settings?|privacy policy|terms of use|all rights reserved|"
    r"easy apply|see who you know)\b",
    re.IGNORECASE,
)
_JOB_SIGNALS = re.compile(
    r"\b(about (?:the )?(?:role|job|company|us)|responsibilit(?:y|ies)|requirements?|"
    r"qualifications?|what you(?:'ll| will) do|skills and experience|key duties)\b",
    re.IGNORECASE,
)
_BOUNDARY_LINE = re.compile(r"^(jobs for you|similar jobs|recommended jobs|related jobs)\b", re.IGNORECASE)
_AMBIGUOUS_LISTING_LINE = re.compile(r"\b(another vacancy|partner listings|more opportunities|other roles)\b", re.IGNORECASE)


def clean_location(text: str | None) -> str:
    """Remove common posting UI noise while preserving the location wording."""
    value = " ".join((text or "").split()).strip()
    if not value:
        return ""
    if value.casefold() in {"reposted", "promoted", "employer", "client"}:
        return value
    for pattern in (
        r"\bover\s+\d+\s+applicants?\b", r"\b\d+\+?\s+applicants?\b",
        r"\b\d+\s+people\s+clicked\s+apply\b", r"\b\d+\s+clicked\s+apply\b",
        r"\bbe\s+an\s+early\s+applicant\b", r"\breposted(?:\s+\d+\s+(?:day|days|week|weeks)\s+ago)?\b",
        r"\bpromoted\b", r"\beasy\s+apply\b", r"\bactively\s+recruiting\b",
        r"\bresponses\s+managed\s+off\s+linkedin\b", r"\b\d+\s+(?:day|days|week|weeks)\s+ago\b",
    ):
        value = re.sub(pattern, " ", value, flags=re.IGNORECASE)
    value = re.sub(r"\s*[·•|]\s*", " ", value)
    value = re.sub(r"(?:,\s*|\s+)(?:Oceania|Australasia)\s*$", "", value, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", value).strip(" ,·•|-")


_PLACEHOLDER_COMPANY = re.compile(r"^(?:our client|client|confidential|leading company|a leading .+|hiring company|employer)$", re.IGNORECASE)


def clean_company(text: str | None) -> str:
    value = " ".join((text or "").split()).strip()
    return "" if _PLACEHOLDER_COMPANY.fullmatch(value) else value


def _workplace_tag(text: str) -> str:
    match = re.search(r"workplace\s+type\s*[:\-]?\s*(On-site|Hybrid|Remote)\b", text or "", re.IGNORECASE)
    return match.group(1).title() if match else ""


def _normalise_lines(value: str) -> list[str]:
    result: list[str] = []
    for raw in value.splitlines():
        line = " ".join(unescape(raw).split())
        if line and (not result or result[-1] != line):
            result.append(line)
    return result


def _filtered_body(lines: list[str]) -> tuple[list[str], bool, bool]:
    filtered: list[str] = []
    saw_noise = False
    clear_boundary = False
    for line in lines:
        if _BOUNDARY_LINE.match(line):
            saw_noise = True
            clear_boundary = True
            break
        if _NOISE_LINE.match(line):
            saw_noise = True
            continue
        if _AMBIGUOUS_LISTING_LINE.search(line):
            saw_noise = True
        filtered.append(line)
    return filtered, saw_noise, clear_boundary


def propose_text_correction(text: str) -> tuple[str, bool]:
    lines = _normalise_lines(text)
    filtered, saw_noise, clear_boundary = _filtered_body(lines)
    candidate = "\n".join(filtered)
    return candidate, bool(saw_noise and clear_boundary and candidate and candidate != "\n".join(lines))


def _meaningful(lines: list[str]) -> bool:
    text = " ".join(lines)
    return len(text.split()) >= 5 and bool(_JOB_SIGNALS.search(text))


def extract_job_details(content: str, source_url: str | None = None) -> dict[str, str | bool]:
    parser = _JobHtmlParser()
    parser.feed(content)
    title = company = location = work_mode = ""
    company_source = "none"
    title_source = location_source = "none"
    raw_location = ""
    body_lines = _normalise_lines("".join(parser.text))
    scoped_lines = _normalise_lines("".join(parser.description_parts))
    filtered_lines, saw_noise, clear_boundary = _filtered_body(body_lines)
    description_lines = scoped_lines if _meaningful(scoped_lines) else filtered_lines
    description_quality = "clean" if _meaningful(description_lines) and (not saw_noise or clear_boundary) else "needs_review"
    if not _meaningful(description_lines):
        description_quality = "needs_review"
    description = "\n".join(description_lines if description_quality == "clean" else body_lines)
    structured = []
    for script in parser.json_ld:
        try:
            parsed = json.loads(script)
        except json.JSONDecodeError:
            continue
        structured.extend(_job_posting_nodes(parsed))
    if len(structured) > 1:
        raise FetchError("AMBIGUOUS_POSTING", "Several postings were found. Paste the target job description.")
    for node in structured:
        title = str(node.get("title") or "").strip()
        organisation = node.get("hiringOrganization") or {}
        company = clean_company(str(organisation.get("name") or "").strip()) if isinstance(organisation, dict) else ""
        raw_location = _location_from_json(node) or ""
        location = clean_location(raw_location)
        work_mode = "Remote" if node.get("jobLocationType") == "TELECOMMUTE" else ""
        rich_description = str(node.get("description") or "").strip()
        if rich_description:
            nested = _JobHtmlParser()
            nested.feed(rich_description)
            description = "\n".join(_normalise_lines("".join(nested.text)))
            lines, noise, boundary = _filtered_body(description.splitlines())
            description = "\n".join(lines)
            description_quality = "clean" if len(description.split()) >= 5 and (not noise or boundary) else "needs_review"
        break
    hostname = urlsplit(source_url or "").hostname or ""
    if hostname == "linkedin.com" or hostname.endswith(".linkedin.com"):
        identity = {key: " ".join("".join(parts).split()) for key, parts in parser.identity.items()}
        if structured and title and identity.get("title") and title.casefold() != identity["title"].casefold():
            raise FetchError("AMBIGUOUS_POSTING", "The page identifies different jobs. Paste the target description.")
        title = title or identity.get("title", "")
        company = company or clean_company(identity.get("company", ""))
        raw_location = raw_location or identity.get("location", "")
        location = location or clean_location(raw_location)
        if not structured and not _meaningful(scoped_lines):
            description_quality = "needs_review"
        elif not structured:
            selected, noise, boundary = _filtered_body(scoped_lines)
            description = "\n".join(selected)
            description_quality = "clean" if _meaningful(selected) and (not noise or boundary) else "needs_review"
    lines = description.splitlines()
    labels = {"job title": "title", "title": "title", "company": "company", "location": "location", "work mode": "work_mode"}
    values = {"title": title, "company": clean_company(company), "location": clean_location(location), "work_mode": work_mode}
    for line in lines[:40]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        field = labels.get(key.strip().lower())
        if field and not values[field]:
            values[field] = clean_company(value) if field == "company" else clean_location(value) if field == "location" else value.strip()
            if field == "company" and values[field]: company_source = "label"
            if field == "location" and values[field]: location_source = "label"
            if field == "title" and values[field]: title_source = "label"
    identity_source = "structured_or_dom" if values["title"] else "missing"
    if not values["title"] and not source_url:
        header_lines = _normalise_lines(content)
        first_line = header_lines[0] if header_lines else ""
        if " , " in first_line and len(first_line.split(" , ", 1)[0].split()) >= 2:
            first_line = first_line.split(" , ", 1)[0].strip()
        first_line = re.sub(r"\s+(?:,\s*)?(?:[A-Z][A-Za-z .'-]+,\s*)?(?:ACT|NSW|NT|QLD|SA|TAS|VIC|WA)\s*,?\s*(?:AUS|AU|NZ|USA|UK)?$", "", first_line).strip(" ,")
        if first_line and not re.match(r"^(about|requirements?|qualifications?|responsibilities|skills|the role|description|job description)\b", first_line, re.IGNORECASE) and len(first_line) <= 160 and not first_line.endswith(".") and len(first_line.split()) <= 25:
            values["title"] = first_line
            identity_source = "first_line_guess"
            title_source = "header"
    if not values["location"] and not source_url:
        header_lines = _normalise_lines(content)
        for line in header_lines[:12]:
            match = re.match(r"(?:location|based in)\s*:\s*(.+)$", line, re.IGNORECASE)
            candidate = match.group(1).strip() if match else line
            if match or re.search(r"\b(?:ACT|NSW|NT|QLD|SA|TAS|VIC|WA)\b.*\b(?:AUS|AU|NZ|USA|UK)\b|\b(?:ACT|NSW|NT|QLD|SA|TAS|VIC|WA)\b$", candidate):
                raw_location = candidate
                values["location"] = clean_location(re.sub(r",\s*(?:AUS|AU|NZ|USA|UK)\s*$", "", raw_location, flags=re.IGNORECASE))
                location_source = "header"
                break
    if not raw_location:
        raw_location = location
    tagged_arrangement = _workplace_tag("\n".join(body_lines))
    if tagged_arrangement and not values["work_mode"]:
        values["work_mode"] = tagged_arrangement
    if not values["title"]:
        matches = re.findall(r"\b(?:[Ww]e['’]re|[Ww]e are) looking for (?:an?|the) ([A-Z][^\n.!?]+)", description)
        titles = {re.split(r"\s+(?:to|who|with|for|and)\s+", match, maxsplit=1)[0].strip() for match in matches}
        if len(titles) == 1:
            values["title"] = titles.pop()
            identity_source = "explicit_hiring_sentence"
    if not values["company"] and not source_url:
        names = {match.strip() for match in re.findall(r"(?m)^About ([A-Z][^\n.!?]{1,100})$", description)}
        names -= {"Us", "The Role", "The Job", "You"}
        if len(names) == 1:
            candidate = clean_company(names.pop())
            if candidate and len(candidate.split()) <= 4 and len(re.findall(rf"\b{re.escape(candidate)}\b", content)) >= 2:
                values["company"] = candidate
                company_source = "about"
    if not values["company"] and not source_url:
        candidates = re.findall(r"\b(?:At|Join)\s+([A-Z][A-Za-z&.-]*(?:\s+[A-Z][A-Za-z&.-]*){0,3})", description[:1500])
        counts = [(candidate, len(re.findall(rf"\b{re.escape(candidate)}\b", content))) for candidate in candidates]
        generic = {"The", "Our", "Your", "We", "Team", "Company", "Role", "Position", "Opportunity", "Client", "Business", "Organisation", "Department", "Us", "You", "This", "Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide"}
        counts = [(candidate, count) for candidate, count in counts if candidate not in generic and count >= 2 and clean_company(candidate)]
        if counts:
            values["company"] = max(counts, key=lambda item: item[1])[0]
            company_source = "at"
    logging.getLogger(__name__).info("intake_metadata method=deterministic model_request=false identity_source=%s title_present=%s company_present=%s",
                                     identity_source, bool(values["title"]), bool(values["company"]))
    return {
        **values,
        "diagnostics": {"method": "deterministic", "model_request": False, "identity_source": identity_source},
        "raw_description": description,
        "raw_location": raw_location,
        "company_source": company_source,
        "title_source": title_source,
        "location_source": location_source,
        "work_mode_source": "auto" if tagged_arrangement else "",
        "work_mode_evidence": "workplace type tag" if tagged_arrangement else "",
        "source_url": source_url or "",
        "description_quality": description_quality,
        "description_reviewed": False,
    }


class JobIntakeRepository:
    def __init__(self, database_path: Path, fetcher: SafeUrlFetcher | None = None):
        self.database_path = database_path
        self.fetcher = fetcher or SafeUrlFetcher()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, factory=_ClosingConnection)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    @staticmethod
    def _to_model(row: sqlite3.Row) -> JobIntake:
        details = json.loads(row["extracted_json"] or "{}")
        return JobIntake(
            id=row["id"], input_method=row["input_method"], source_url=row["source_url"],
            source_text=row["source_text"], fetch_state=row["fetch_state"],
            analysis_state=row["analysis_state"], failure_code=row["failure_code"],
            failure_message=row["failure_message"], title=details.get("title", ""),
            company=details.get("company", ""), company_source=details.get("company_source", "none"), title_source=details.get("title_source", "none"), location_source=details.get("location_source", "none"), location=details.get("location", ""), raw_location=details.get("raw_location", details.get("location", "")),
            state_territory=details.get("state_territory", ""), work_mode=details.get("work_mode", ""), work_mode_source=details.get("work_mode_source", ""), work_mode_evidence=details.get("work_mode_evidence", ""), field=details.get("field", ""), raw_description=details.get("raw_description", ""),
            description_quality=details.get("description_quality", "raw"),
            description_reviewed=bool(details.get("description_reviewed", False)),
            eligibility=[WorkRightsFinding.model_validate(item) for item in details.get("eligibility", [])],
            contact_name=details.get("contact_name", ""), contact_role=details.get("contact_role", ""),
            contact_email=details.get("contact_email", ""), contact_phone=details.get("contact_phone", ""),
            confirmed_job_id=row["confirmed_job_id"], created_at=row["created_at"], updated_at=row["updated_at"],
        )

    def create(self, payload: JobIntakeCreate) -> JobIntake:
        now = _utc_now()
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO v2_job_intakes(input_method, source_url, source_text, fetch_state, analysis_state, idempotency_key, created_at, updated_at) VALUES (?, ?, ?, 'pending', 'pending', ?, ?, ?)",
                (payload.input_method, payload.source_url, payload.source_text, payload.idempotency_key, now, now),
            )
            row = connection.execute("SELECT * FROM v2_job_intakes WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return self._to_model(row)

    def get(self, intake_id: int) -> JobIntake:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM v2_job_intakes WHERE id = ?", (intake_id,)).fetchone()
        if not row:
            raise IntakeError("INTAKE_NOT_FOUND", "The job intake was not found.", status_code=404)
        return self._to_model(row)

    def analyse(self, intake_id: int) -> JobIntake:
        intake = self.get(intake_id)
        if intake.confirmed_job_id:
            return intake
        try:
            if intake.input_method == "url" and not intake.source_text:
                if not intake.source_url:
                    raise FetchError("INVALID_URL", "Enter a job URL.")
                final_url, content = self.fetcher.fetch(intake.source_url)
                details = extract_job_details(content, final_url)
                if details["description_quality"] != "clean":
                    raise FetchError("POSTING_UNAVAILABLE", "The target posting could not be isolated. Paste its description to continue.")
                from .job_analysis import analyse_job_description
                details["eligibility"] = [item.model_dump() for item in analyse_job_description(str(details.get("raw_description", ""))).work_rights]
                fetch_state = "succeeded"
            else:
                if not intake.source_text or len(intake.source_text.strip()) < 40:
                    raise FetchError("DESCRIPTION_TOO_SHORT", "Paste more of the job description before analysing it.")
                details = extract_job_details(intake.source_text, intake.source_url)
                from .job_analysis import analyse_job_description
                details["eligibility"] = [item.model_dump() for item in analyse_job_description(str(details.get("raw_description", ""))).work_rights]
                fetch_state = "not_needed" if intake.input_method == "text" else "fallback"
            state = detect_state(details.get("location"), details.get("raw_description"))
            arrangement = detect_arrangement(details.get("raw_description"))
            field = detect_field(details.get("title"), details.get("raw_description"))
            if not details.get("state_territory") and state.value:
                details["state_territory"] = state.value
            if not details.get("work_mode") and arrangement.value:
                details["work_mode"] = arrangement.value
            if not details.get("field") and field.value:
                details["field"] = field.value
        except FetchError as error:
            logging.getLogger(__name__).warning("intake_fetch outcome=failed code=%s model_request=false", error.code)
            with self._connect() as connection:
                connection.execute(
                    "UPDATE v2_job_intakes SET fetch_state='failed', analysis_state='failed', failure_code=?, failure_message=?, updated_at=? WHERE id=?",
                    (error.code, str(error), _utc_now(), intake_id),
                )
            return self.get(intake_id)
        with self._connect() as connection:
            connection.execute(
                "UPDATE v2_job_intakes SET fetch_state=?, analysis_state='ready', failure_code=NULL, failure_message=NULL, extracted_json=?, updated_at=? WHERE id=?",
                (fetch_state, json.dumps(details), _utc_now(), intake_id),
            )
        return self.get(intake_id)

    def update(self, intake_id: int, payload: JobIntakeUpdate) -> JobIntake:
        intake = self.get(intake_id)
        if intake.confirmed_job_id:
            raise IntakeError("INTAKE_CONFIRMED", "This job intake has already been saved.", status_code=409)
        data = payload.model_dump(exclude_unset=True)
        if 'field' in data:
            with self._connect() as con:
                data['field'] = category_value(con, data['field'], intake.field)
        details = {
            "title": intake.title, "company": intake.company, "company_source": intake.company_source, "title_source": intake.title_source, "location_source": intake.location_source, "location": intake.location, "raw_location": intake.raw_location,
            "state_territory": intake.state_territory, "work_mode": intake.work_mode, "field": intake.field, "raw_description": intake.raw_description,
            "source_url": intake.source_url or "",
            "description_quality": intake.description_quality,
            "description_reviewed": intake.description_reviewed,
            "eligibility": [item.model_dump() for item in intake.eligibility],
            "contact_name": intake.contact_name, "contact_role": intake.contact_role,
            "contact_email": intake.contact_email, "contact_phone": intake.contact_phone,
        }
        for key in ("title", "company", "location", "state_territory", "work_mode", "field", "raw_description", "description_reviewed", "contact_name", "contact_role", "contact_email", "contact_phone"):
            if key in data:
                details[key] = data[key] or ""
        details["state_territory"] = canonical_state(details.get("state_territory", ""))
        input_method = data.get("input_method") or intake.input_method
        source_url = data.get("source_url", intake.source_url)
        source_text = data.get("source_text", intake.source_text)
        analysis_state = "pending" if "source_text" in data or "input_method" in data else intake.analysis_state
        with self._connect() as connection:
            connection.execute(
                "UPDATE v2_job_intakes SET input_method=?, source_url=?, source_text=?, analysis_state=?, failure_code=NULL, failure_message=NULL, extracted_json=?, updated_at=? WHERE id=?",
                (input_method, source_url, source_text, analysis_state, json.dumps(details), _utc_now(), intake_id),
            )
        return self.get(intake_id)

    def description_correction(self, job_id: int) -> DescriptionCorrection | None:
        with self._connect() as connection:
            job = connection.execute("SELECT raw_description FROM jobs WHERE id=?", (job_id,)).fetchone()
            existing = connection.execute("SELECT job_id, original_text, candidate_text, accepted FROM v2_job_description_corrections WHERE job_id=?", (job_id,)).fetchone()
            if job and not existing:
                candidate, available = propose_text_correction(str(job["raw_description"] or ""))
                if available:
                    now = _utc_now()
                    connection.execute("INSERT INTO v2_job_description_corrections(job_id, original_text, candidate_text, created_at, updated_at) VALUES (?,?,?,?,?)", (job_id, str(job["raw_description"] or ""), candidate, now, now))
                    existing = connection.execute("SELECT job_id, original_text, candidate_text, accepted FROM v2_job_description_corrections WHERE job_id=?", (job_id,)).fetchone()
        return DescriptionCorrection(job_id=existing["job_id"], original_text=existing["original_text"], candidate_text=existing["candidate_text"], accepted=bool(existing["accepted"])) if existing else None

    def accept_description_correction(self, job_id: int) -> DescriptionCorrection:
        with self._connect() as connection:
            row = connection.execute("SELECT raw_description FROM jobs WHERE id=?", (job_id,)).fetchone()
            correction = connection.execute("SELECT original_text, candidate_text FROM v2_job_description_corrections WHERE job_id=?", (job_id,)).fetchone()
            if not row or not correction:
                raise IntakeError("DESCRIPTION_CORRECTION_NOT_FOUND", "No reviewed description correction is available.", status_code=404)
            now = _utc_now()
            connection.execute("UPDATE jobs SET raw_description=?, analyzed_at=? WHERE id=?", (correction["candidate_text"], now, job_id))
            connection.execute("UPDATE v2_job_description_corrections SET accepted=1, updated_at=? WHERE job_id=?", (now, job_id))
        return DescriptionCorrection(job_id=job_id, original_text=correction["original_text"], candidate_text=correction["candidate_text"], accepted=True)

    def confirm(self, intake_id: int) -> int:
        intake = self.get(intake_id)
        if intake.confirmed_job_id:
            return intake.confirmed_job_id
        if intake.analysis_state != "ready" or not intake.title.strip() or not intake.company.strip():
            raise IntakeError("INTAKE_NOT_READY", "Add a job title and company before saving.", status_code=409)
        if intake.description_quality == "needs_review" and not intake.description_reviewed:
            raise IntakeError("DESCRIPTION_REVIEW_REQUIRED", "Review the extracted job description before saving.", status_code=409)
        with self._connect() as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
            category_value(connection, intake.field)
            values = {
                "job_title": intake.title.strip(), "company": intake.company.strip(),
                "state_territory": intake.state_territory.strip() or None, "location": intake.location.strip() or None, "work_mode": intake.work_mode.strip() or None, "field": intake.field.strip() or None,
                "raw_description": intake.raw_description.strip(), "source_url": intake.source_url,
                "arrangement_source": "auto" if intake.work_mode and intake.work_mode_source == "auto" else None,
                "created_at": _utc_now(), "analyzed_at": _utc_now(),
                # Older V2 schemas enforce uniqueness on jobs.source_file. Keep
                # the intake provenance while making each confirmed job unique.
                "source_file": f"v2-job-intake-{intake_id}", "content_hash": None,
                "extraction_model": "v2-structured-intake", "extraction_version": "1",
            }
            insertable = {key: value for key, value in values.items() if key in columns}
            names = ", ".join(insertable)
            placeholders = ", ".join("?" for _ in insertable)
            cursor = connection.execute(
                f"INSERT INTO jobs ({names}) VALUES ({placeholders})", tuple(insertable.values())
            )
            job_id = int(cursor.lastrowid)
            updated = connection.execute(
                "UPDATE v2_job_intakes SET confirmed_job_id=?, updated_at=? WHERE id=? AND confirmed_job_id IS NULL",
                (job_id, _utc_now(), intake_id),
            )
            if updated.rowcount != 1:
                raise IntakeError("INTAKE_CONFIRMATION_CONFLICT", "The job was already saved.", status_code=409)
        return job_id

    def list_jobs(self, search: str = "", state: str = "", work_mode: str = "", status: str = "", sort: str = "date", field: str = "", page: int = 1, page_size: int | None = None, order: str | None = None, eligibility: str = "") -> list[JobListItem]:
        with self._connect() as connection:
            job_columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
            status_expression = "NULL"
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "v2_applications" in tables:
                app_columns = {row[1] for row in connection.execute("PRAGMA table_info(v2_applications)")}
                status_column = "current_status" if "current_status" in app_columns else None
                if status_column:
                    status_expression = f"(SELECT a.{status_column} FROM v2_applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1)"
            elif "applications" in tables:
                app_columns = {row[1] for row in connection.execute("PRAGMA table_info(applications)")}
                status_column = "current_status" if "current_status" in app_columns else "status" if "status" in app_columns else None
                if status_column:
                    status_expression = f"(SELECT a.{status_column} FROM applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1)"
            title = "job_title" if "job_title" in job_columns else "title"
            state_expr = "j.state_territory" if "state_territory" in job_columns else "NULL"
            mode = "j.work_mode" if "work_mode" in job_columns else "NULL"
            field_expr = "j.field" if "field" in job_columns else "NULL"
            app_date = "(SELECT a.date_applied FROM v2_applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1)" if "v2_applications" in tables else "NULL"
            app_follow = "(SELECT a.follow_up_date FROM v2_applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1)" if "v2_applications" in tables else "NULL"
            app_contact = "(SELECT a.contact_name FROM v2_applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1)" if "v2_applications" in tables else "NULL"
            app_role = "(SELECT a.contact_role FROM v2_applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1)" if "v2_applications" in tables else "NULL"
            app_email = "(SELECT a.contact_email FROM v2_applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1)" if "v2_applications" in tables else "NULL"
            app_phone = "(SELECT a.contact_phone FROM v2_applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1)" if "v2_applications" in tables else "NULL"
            source_expr = lambda name: f"j.{name}" if name in job_columns else "NULL"
            query = f"SELECT j.id, COALESCE(j.{title}, '') AS title, COALESCE(j.company, '') AS company, j.location, {state_expr} AS state_territory, {mode} AS work_mode, {field_expr} AS field, {source_expr('field_source')} AS field_source, {source_expr('arrangement_source')} AS arrangement_source, {source_expr('state_source')} AS state_source, {status_expression} AS application_status, {app_date} AS date_added, {app_follow} AS follow_up_date, {app_contact} AS contact_name, {app_role} AS contact_role, {app_email} AS contact_email, {app_phone} AS contact_phone FROM jobs j"
            clauses = []
            params: list[str] = []
            if eligibility:
                from .job_analysis import _work_rights
                def mentions(value):
                    return any(item.category == eligibility for item in _work_rights(value or ""))
                connection.create_function("mentions_rights", 1, mentions)
                clauses.append("mentions_rights(j.raw_description)" if "raw_description" in job_columns else "0")
            if search.strip():
                clauses.append(f"(LOWER(COALESCE(j.{title}, '')) LIKE ? OR LOWER(COALESCE(j.company, '')) LIKE ? OR LOWER(COALESCE(j.location, '')) LIKE ?)")
                needle = f"%{search.strip().lower()}%"
                params.extend([needle, needle, needle])
            if state.strip():
                clauses.append(f"COALESCE({state_expr}, 'Unknown') = ?")
                params.append(state.strip())
            if work_mode.strip():
                clauses.append(f"COALESCE({mode}, 'Unknown') = ?")
                params.append(work_mode.strip())
            if status.strip():
                clauses.append(f"COALESCE({status_expression}, 'Not started') = ?")
                params.append(status.strip())
            if field.strip() and "field" in job_columns:
                clauses.append("COALESCE(j.field, 'Other') = ?")
                params.append(field.strip())
            if sort not in {"date", "title", "company", "follow_up"}:
                raise IntakeError("INVALID_SORT", "Use date, title, company or follow_up.")
            if order is not None and order not in {"asc", "desc"}:
                raise IntakeError("INVALID_ORDER", "Order must be asc or desc.")
            if page < 1 or (page_size is not None and not 1 <= page_size <= 100):
                raise IntakeError("INVALID_PAGE", "Page must be positive and page_size must be between 1 and 100.")
            if clauses:
                query += " WHERE " + " AND ".join(clauses)
            follow_expr = f"(SELECT a.follow_up_date FROM v2_applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1)"
            direction = order.upper() if order else ("DESC" if sort == "date" else "ASC")
            order_sql = f"j.id {direction}" if sort == "date" else f"LOWER(COALESCE(j.{title}, '')) {direction}" if sort == "title" else f"LOWER(COALESCE(j.company, '')) {direction}" if sort == "company" else f"COALESCE({follow_expr}, '9999-12-31') {direction}"
            if page_size is not None:
                query += f" ORDER BY {order_sql} LIMIT ? OFFSET ?"
                params.extend([page_size, (page - 1) * page_size])
            else:
                query += f" ORDER BY {order_sql}"
            rows = connection.execute(query, params).fetchall()
        items = []
        for row in rows:
            values = dict(row)
            values["state_conflict"] = state_conflict(values.get("location"), values.get("state_territory"))[0]
            values["arrangement_note"] = values.get("work_mode") if values.get("work_mode") not in {None, "On-site", "Hybrid", "Remote", "Unknown"} else None
            items.append(JobListItem(**values))
        return items

    def get_job(self, job_id: int, overrides: dict[str, str] | None = None) -> JobDetail:
        with self._connect() as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
            title = "job_title" if "job_title" in columns else "title"
            state = "state_territory" if "state_territory" in columns else "NULL AS state_territory"
            selected = ["id", f"COALESCE({title}, '') AS title", "COALESCE(company, '') AS company", "location", state, "field" if "field" in columns else "NULL AS field"]
            for name in ("field_source", "arrangement_source", "state_source"):
                selected.append(name if name in columns else f"NULL AS {name}")
            for name in ("work_mode", "source_url", "raw_description"):
                selected.append(name if name in columns else f"NULL AS {name}")
            row = connection.execute(f"SELECT {', '.join(selected)} FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            raise IntakeError("JOB_NOT_FOUND", "The saved job was not found.", status_code=404)
        values = dict(row)
        for key, value in (overrides or {}).items():
            if key in values:
                values[key] = value
        application_status = next((job.application_status for job in self.list_jobs() if job.id == job_id), None)
        application = None
        with self._connect() as connection:
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "v2_applications" in tables:
                application = connection.execute("SELECT id AS application_id, follow_up_date, contact_name, contact_role, contact_email, contact_phone FROM v2_applications WHERE job_id=? ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()
        values.update(dict(application) if application else {})
        with self._connect() as connection:
            tables = {item[0] for item in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "v2_research_jobs" in tables:
                from .advertiser import advertiser
                values["advertiser"] = advertiser(connection, values)
            if "v2_job_documents" in tables:
                values["tailored_versions"] = [dict(row) for row in connection.execute(
                    "SELECT id, created_at FROM v2_job_documents WHERE job_id=? ORDER BY id DESC", (job_id,)
                )]
            if "v2_cv_pool" in tables:
                preferred = values.get("field")
                has_review = connection.execute("SELECT 1 FROM v2_cv_recommendations WHERE job_id=?", (job_id,)).fetchone()
                default_cv = connection.execute("SELECT id, label, category FROM v2_cv_pool WHERE status='active' AND is_primary=1 AND category=? LIMIT 1", (preferred,)).fetchone() if preferred and not has_review else None
                values["default_cv"] = dict(default_cv) if default_cv else None
        values["state_conflict"] = state_conflict(values.get("location"), values.get("state_territory"))[0]
        values["has_application"] = bool(application)
        values["arrangement_note"] = values.get("work_mode") if values.get("work_mode") not in {None, "On-site", "Hybrid", "Remote", "Unknown"} else None
        return JobDetail(**values, application_status=application_status, source="Imported from URL" if values.get("source_url") else "Pasted description")

    def detect_details(self, job_id: int) -> dict:
        job = self.get_job(job_id)
        with self._connect() as connection:
            job_columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
        state_storage = "available" if "state_territory" in job_columns else "unavailable"
        state = detect_state(job.location, job.raw_description)
        arrangement = detect_arrangement(job.raw_description)
        field = detect_field(job.title, job.raw_description, job_id=job_id)
        cleaned_location = clean_location(job.location)
        location_changed = bool(cleaned_location and cleaned_location != (job.location or "").strip())
        removed_location_noise = (job.location or "").strip()
        if location_changed:
            removed_location_noise = re.sub(re.escape(cleaned_location), "", removed_location_noise, flags=re.IGNORECASE).strip(" ,·•|-")
        for name, result in (("state", state), ("work_mode", arrangement), ("field", field)):
            logging.getLogger(__name__).info("job_detail_detection job_id=%s field=%s method=%s result=%s", job_id, name, result.method, result.value)
        detections = {}
        for key, current, source, proposal in (("state_territory", job.state_territory, job.state_source, state), ("work_mode", job.work_mode, job.arrangement_source, arrangement), ("field", job.field, job.field_source, field)):
            proposed = proposal.value if proposal.value not in {"Unknown", ""} else None
            changed = proposed is not None and proposed != current
            effective_source = source or ("user" if current is not None else None)
            detections[key] = {"current": current, "current_source": effective_source, "proposed": proposed, "reason": proposal.reason, "method": proposal.method, "confidence": proposal.confidence, "will_change": changed, "would_overwrite_user_value": bool(effective_source == "user" and changed), "evidence": proposal.evidence[:60] if changed and proposal.evidence else None, "status": "change" if changed else ("same" if proposed is not None else "none")}
            if key == "state_territory": detections[key]["state_storage"] = state_storage
        detections["location"] = {"current": job.location, "current_source": None, "proposed": cleaned_location if location_changed else None, "reason": "Removed posting noise" if location_changed else "No clear evidence", "method": "rules", "confidence": "high" if location_changed else "low", "will_change": location_changed, "would_overwrite_user_value": False, "evidence": removed_location_noise[:60] if location_changed else None, "status": "change" if location_changed else "none"}
        return {"state_territory": detections["state_territory"], "work_mode": detections["work_mode"], "field": detections["field"], "location": detections["location"], "proposed_state_territory": state.value, "proposed_work_mode": arrangement.value, "proposed_field": field.value}

    def apply_detected_details(self, job_id: int, payload: ApplyDetectedDetails) -> JobDetail:
        proposal = self.detect_details(job_id)
        with self._connect() as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
            available_keys = [key for key in ("state_territory", "work_mode", "field", "location") if key in columns]
            current = connection.execute(
                f"SELECT {', '.join(available_keys)} FROM jobs WHERE id=?",
                (job_id,),
            ).fetchone() if available_keys else None
            updates = {}
            for key, source in (("state_territory", "state_source"), ("work_mode", "arrangement_source"), ("field", "field_source"), ("location", "")):
                if key not in payload.fields or (key != "location" and key not in columns):
                    continue
                proposed = proposal[key]["proposed"]
                current_value = (current[key] or "").strip() if current else ""
                if key == 'field' and proposed:
                    proposed = category_value(connection, proposed, current_value)
                current_source = connection.execute(f"SELECT {source} FROM jobs WHERE id=?", (job_id,)).fetchone()[0] if source and source in columns else None
                allowed = not current_value or current_source in (None, "auto") or (current_source == "user" and payload.overwrite_user_values)
                if allowed and proposed and proposed != current_value and not (key == "work_mode" and proposed == "Unknown"):
                    updates[key] = proposed
                    if source and source in columns: updates[source] = "auto"
            if updates:
                connection.execute(f"UPDATE jobs SET {', '.join(f'{key}=?' for key in updates)} WHERE id=?", (*updates.values(), job_id))
                detail_keys = [key for key in payload.fields if key in updates]
                if detail_keys:
                    expression = "detail_overrides_json"
                    params = []
                    for key in detail_keys:
                        expression = f"json_remove({expression}, '$.{key}')"
                    connection.execute(f"UPDATE v2_job_analysis SET detail_overrides_json={expression}, updated_at=? WHERE job_id=?", (_utc_now(), job_id))
        return self.get_job(job_id)

    def update_field(self, job_id: int, value: str | None) -> None:
        with self._connect() as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
            if "field" in columns:
                connection.execute("UPDATE jobs SET field=? WHERE id=?", (value, job_id))

    def mark_user_sources(self, job_id: int, keys: set[str]) -> None:
        source_by_key = {"state_territory": "state_source", "work_mode": "arrangement_source", "field": "field_source"}
        with self._connect() as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
            names = [source_by_key[key] for key in keys if key in source_by_key and source_by_key[key] in columns]
            if names:
                connection.execute(f"UPDATE jobs SET {', '.join(f'{name}=?' for name in names)} WHERE id=?", (*(["user"] * len(names)), job_id))
