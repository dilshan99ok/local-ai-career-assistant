"""Company facts are shared by confirmed identity. Letter choices belong to a job."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import re
import sqlite3
from urllib.parse import urlsplit


class ResearchError(ValueError):
    pass


def source_url(value):
    value = value.strip()
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if (parsed.scheme == "https" and parsed.port in (None, 443) and
                re.fullmatch(r"(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,63}", host)
                and not host.endswith((".local", ".localhost", ".internal"))
                and parsed.username is None and len(value) <= 1500
                and not re.search(r"[\s\\\x00-\x1f]", value)):
            return value
    except ValueError:
        pass
    raise ResearchError("Use a public HTTPS website without login details.")


def domain(url):
    return urlsplit(source_url(url)).hostname.removeprefix("www.")


def now():
    return datetime.now(timezone.utc)


class Companies:
    def __init__(self, path):
        self.path = path

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def read(self, job_id):
        with closing(self.connect()) as db:
            job = db.execute("SELECT company FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not job:
                raise ResearchError("Job no longer available.")
            link = db.execute("""SELECT j.kind,e.* FROM v2_research_jobs j
                LEFT JOIN v2_employers e ON e.id=j.employer_id
                WHERE j.job_id=? AND j.listed_company=?""", (job_id, job[0])).fetchone()
            company = dict(link) if link else None
            facts = []
            if company and company["id"]:
                company.pop("identity")
                stamp = company["refreshed"]
                company["stale"] = bool(stamp and now() - datetime.fromisoformat(stamp) >= timedelta(days=30))
                for row in db.execute("""SELECT f.*, coalesce(c.selected,0) AS selected FROM v2_facts f
                    LEFT JOIN v2_fact_choices c ON c.fact_id=f.id AND c.job_id=?
                    WHERE f.employer_id=? AND f.active=1 ORDER BY selected DESC,f.id""", (job_id,company["id"])):
                    facts.append(dict(row))
            return dict(listed=job[0], company=company, facts=facts)

    def identify(self, job_id, kind, name, site):
        name = " ".join(name.split())
        if kind != "unknown":
            if not name or re.search(r"@|https?:|(?:\d[\s()+-]*){7}", name, re.I):
                raise ResearchError("Enter the public employer name only.")
            host = domain(site)
            if urlsplit(site).query or urlsplit(site).fragment:
                raise ResearchError("Use the company website without tracking parameters.")
            identity = name.casefold() + "|" + host
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            job = db.execute("SELECT company FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not job:
                raise ResearchError("Job no longer available.")
            employer = None
            if kind != "unknown":
                db.execute("""INSERT INTO v2_employers(name,identity,site) VALUES(?,?,?)
                    ON CONFLICT(identity) DO UPDATE SET site=excluded.site""",
                           (name,identity,site))
                employer = db.execute("SELECT id FROM v2_employers WHERE identity=?", (identity,)).fetchone()[0]
            db.execute("INSERT OR REPLACE INTO v2_research_jobs VALUES(?,?,?,?)", (job_id,employer,job[0],kind))

    @staticmethod
    def check(db, job_id, employer):
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("""SELECT 1 FROM v2_research_jobs j JOIN jobs ON jobs.id=j.job_id
                 WHERE j.job_id=? AND j.employer_id=? AND jobs.company=j.listed_company""",
                 (job_id,employer)).fetchone():
            raise ResearchError("The employer changed. Reload the page.")

    def save(self, job_id, employer, facts, *, refresh=False):
        if not facts:
            raise ResearchError("No sourced findings found. Try another official page or add a passage manually.")
        stamp = now().isoformat()
        with closing(self.connect()) as db, db:
            self.check(db,job_id,employer)
            if refresh:
                db.execute("UPDATE v2_facts SET active=0 WHERE employer_id=? AND origin='Web'", (employer,))
                db.execute("UPDATE v2_employers SET refreshed=? WHERE id=?", (stamp,employer))
            for fact in facts:
                fields = (employer,fact["category"],fact["summary"],source_url(fact["url"]),fact["passage"],fact.get("published"))
                existing = db.execute("""SELECT id,origin FROM v2_facts WHERE employer_id=? AND category=?
                    AND summary=? AND url=? AND passage=? AND published IS ? ORDER BY id DESC LIMIT 1""",fields).fetchone()
                if existing:
                    if existing["origin"] == "Web":
                        db.execute("UPDATE v2_facts SET active=1,retrieved=? WHERE id=?", (stamp,existing["id"]))
                else:
                    db.execute("""INSERT INTO v2_facts(employer_id,category,summary,url,passage,published,retrieved,origin)
                        VALUES(?,?,?,?,?,?,?,?)""", (*fields,stamp,"Web" if refresh else "Manual"))

    def change(self, job_id, employer, fact_id, selected=None, summary=None):
        with closing(self.connect()) as db, db:
            self.check(db,job_id,employer)
            if not db.execute("SELECT 1 FROM v2_facts WHERE employer_id=? AND id=? AND active=1",
                              (employer,fact_id)).fetchone():
                raise ResearchError("Finding unavailable. Reload the research.")
            if summary is not None:
                db.execute("UPDATE v2_facts SET summary=?,origin='Edited' WHERE id=?", (summary,fact_id))
                db.execute("DELETE FROM v2_fact_choices WHERE fact_id=?", (fact_id,))
            elif selected is not None:
                db.execute("INSERT OR REPLACE INTO v2_fact_choices VALUES(?,?,?)",(job_id,fact_id,int(selected)))
            else:
                db.execute("UPDATE v2_facts SET active=0 WHERE id=?", (fact_id,))
