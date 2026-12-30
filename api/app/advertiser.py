"""Local, per-listing suggestions. Only a user decision changes research identity."""
import re


def key(name):
    return re.sub(r"\W+", "", re.sub(r"\s+(?:pty\s+)?(?:ltd|limited)\.?$", "", name.strip(), flags=re.I)).casefold()


def detect(listed, description, role="", evidence=""):
    text = description or ""
    behalf = re.search(r"\b(?:our client (?:is|has|seeks|requires|needs)|our client[,:]|"
                       r"(?:^|recruiting |hiring |advertising |acting )on behalf of|on behalf of our client|"
                       r"(?:recruiting|hiring|seeking .{1,60}) for (?:our|a) client|client name:)", text, re.I)
    if behalf:
        # Require a delimiter and a proper name. Leave prose and ambiguous names for review.
        names = re.findall(r"(?i:\b(?:our client[,:]|client name:|on behalf of))\s*"
                           r"([A-Z][\w&'-]*(?: +(?:[A-Z][\w&'-]*|of|and)){0,6})"
                           r"(?=[,.:\n]| (?:is|has|to|we|are)\b|$)", text)
        clients = {name for name in names if key(name) != key(listed)
                   and not re.search(r"\b(?:A|An|Our|The Client|Confidential|Undisclosed|Unknown|Leading|TBC|NDA)\b", name)}
        if len(clients) == 1:
            return "agency", clients.pop(), "The ad appears to name a client. Check the name before researching."
        return "unknown", None, "The ad describes hiring for a client without a clear client name."
    if re.search(r"\b(?:join our (?:own|internal|in-house) team|internal (?:vacancy|position|role)|"
                 r"for our own team|join us at " + re.escape(listed) + r")\b", text, re.I):
        return "direct", None, "The ad describes an internal role."
    if re.search(r"\b(?:recruitment|recruiting|staffing|recruiters|labour hire|talent solutions)\b", listed, re.I):
        return "unknown", None, "The advertiser’s name suggests a recruitment business. Check for an internal role."
    if re.search(r"\b(?:we are|is) (?:a |an |a leading )?(?:recruitment|staffing) (?:agency|firm|consultancy)\b", text, re.I):
        return "unknown", None, "The ad describes a recruitment business."
    if re.search(r"\b(?:recruitment (?:services|agency|firm|consultancy|solutions)|staffing (?:agency|services)|labour hire)\b", evidence, re.I):
        return "unknown", None, "Saved research describes recruitment services. Check whether this is an internal role."
    if re.search(r"\b(?:agency recruiter|recruitment consultant)\b", role or "", re.I):
        return "unknown", None, "The contact’s role suggests agency recruitment."
    return "direct", None, "No clear signs of an agency in this listing. Check who is hiring."


def advertiser(db, job):
    listed = job["company"]
    saved = db.execute("""SELECT j.kind,j.confirmed,e.name FROM v2_research_jobs j
        LEFT JOIN v2_employers e ON e.id=j.employer_id WHERE j.job_id=? AND j.listed_company=?""",
        (job["id"], listed)).fetchone()
    if saved and saved["confirmed"]:
        kind = saved["kind"]
        client = saved["name"] if kind == "agency" else None
        return dict(kind=kind, client=client, confirmed=True, review=False, reason="Confirmed for this job.")
    # Refresh retires web findings, but selected passages remain in this job's
    # letter brief. Review those too, without sharing old choices across jobs.
    evidence = "\n".join(row[0] for row in db.execute("""SELECT f.summary || ' ' || f.passage
        FROM v2_employers e JOIN v2_facts f ON e.id=f.employer_id
        LEFT JOIN v2_research_jobs j ON j.job_id=? AND j.employer_id=e.id AND j.listed_company=?
        LEFT JOIN v2_fact_choices c ON c.job_id=j.job_id AND c.fact_id=f.id
        WHERE (j.kind='direct' AND (f.active=1 OR c.selected=1))
           OR (e.name=? COLLATE NOCASE AND f.active=1 AND e.site!='')
        ORDER BY f.id DESC""", (job["id"], listed, listed)))
    kind, client, reason = detect(listed, job.get("raw_description"), job.get("contact_role"), evidence)
    return dict(kind=kind, client=client, confirmed=False, reason=reason,
                review=bool(saved and saved["kind"] != kind))
