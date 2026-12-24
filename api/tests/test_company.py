import sqlite3
import json
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app import ai_usage, company_search
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app.company import Companies, ResearchError
from app.migrations import ensure_v2_schema, schema_status
from tests.test_api import build_database

SITE = "https://example.org"
FACT = dict(category="Services", summary="Runs regional networks.", url=SITE + "/about",
            passage="We operate regional networks for local schools and libraries.")


class CompanyStorage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.db"
        build_database(self.path)
        self.repo = Companies(self.path)
        with closing(self.repo.connect()) as db, db:
            db.execute("INSERT INTO jobs(id,company) VALUES(912,'Another listing')")
            db.execute("CREATE TABLE v2_schema_migrations(version INTEGER PRIMARY KEY,applied_at TEXT NOT NULL)")
            db.execute("INSERT INTO v2_schema_migrations VALUES(15,CURRENT_TIMESTAMP)")

    def test_backup_precedes_schema_and_second_start_is_idle(self):
        ensure_v2_schema(self.path)
        ensure_v2_schema(self.path)
        backup, = list((self.path.parent/"backups").glob("premigration_research_*.db"))
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(db.execute("SELECT max(version) FROM v2_schema_migrations").fetchone()[0],15)
            self.assertFalse(db.execute("PRAGMA table_info(v2_employers)").fetchall())
            self.assertTrue(db.execute("SELECT 1 FROM jobs WHERE id=912").fetchone())
        self.assertTrue(schema_status(self.path)["schema_ok"])
        with closing(self.repo.connect()) as db:
            self.assertEqual(db.execute("SELECT max(version) FROM v2_schema_migrations").fetchone()[0],16)

    def test_backup_failure_leaves_database_unchanged(self):
        before = self.path.read_bytes()
        with patch("app.migrations._backup_database",side_effect=OSError),self.assertRaises(OSError):
            ensure_v2_schema(self.path)
        self.assertTrue(before == self.path.read_bytes())

    def test_reuse_confirmed_company_but_not_letter_choices(self):
        ensure_v2_schema(self.path)
        self.repo.identify(1,"direct","Example",SITE)
        self.repo.identify(912,"agency"," example ","https://www.example.org/")
        employer = self.repo.read(1)["company"]["id"]
        self.repo.save(1,employer,[FACT],refresh=True)
        fact = self.repo.read(912)["facts"][0]
        self.repo.change(912,employer,fact["id"],selected=True)
        self.assertFalse(self.repo.read(1)["facts"][0]["selected"])
        self.assertTrue(self.repo.read(912)["facts"][0]["selected"])
        self.repo.identify(912,"agency","Example","https://second.org")
        self.assertFalse(self.repo.read(912)["facts"])
        with self.assertRaises(ResearchError):
            self.repo.change(912,employer,fact["id"],selected=True)

    def test_unknown_client_and_changed_listing_do_not_reuse_employer(self):
        ensure_v2_schema(self.path)
        self.repo.identify(1,"unknown","","")
        self.assertIsNone(self.repo.read(1)["company"]["id"])
        self.repo.identify(1,"agency","Example",SITE)
        with closing(self.repo.connect()) as db, db:
            db.execute("UPDATE jobs SET company='Changed' WHERE id=1")
        self.assertIsNone(self.repo.read(1)["company"])


class ResearchAPI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"test.db"
        build_database(self.path)
        self.client = TestClient(create_app(Settings(self.path,self.path.parent/"excluded.db")),
                                 base_url="http://127.0.0.1:8765",headers={"X-Studio-Settings":"1"})
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)
        self.base = "/api/jobs/1/company"
        state = self.client.post(self.base+"/identify",json=dict(kind="direct",name="Example",site=SITE)).json()
        self.link = {"employer":state["company"]["id"]}

    def search(self,refresh=False):
        return self.client.post(self.base+"/search",json=dict(self.link,refresh=refresh))

    def test_manual_correction_clears_approval_and_keeps_evidence(self):
        state = self.client.post(self.base+"/facts",json=dict(FACT,**self.link)).json()
        url = self.base+"/facts/"+str(state["facts"][0]["id"])
        self.client.patch(url,json=dict(self.link,selected=True))
        edited = self.client.patch(url,json=dict(self.link,summary="Regional school networks.")).json()["facts"][0]
        self.assertFalse(edited["selected"])
        self.assertEqual(edited["passage"],FACT["passage"])
        self.assertEqual(edited["origin"],"Edited")
        self.assertFalse(self.client.patch(url,json=dict(self.link,remove=True)).json()["facts"])

    def test_rejects_unsourced_and_off_domain_results(self):
        other = "https://other.org/about"
        facts = [FACT,dict(FACT,url=other),dict(FACT,url=SITE+"/missing"),
                 dict(FACT,passage="This invented claim has no evidence on the employer site.")]
        with patch("app.company_search.page_text",return_value=FACT["passage"]) as read:
            result = company_search.verified_facts(self.reply(facts,[FACT["url"],other]),SITE)
        self.assertEqual(len(result),1)
        read.assert_called_once_with(FACT["url"])

    @staticmethod
    def reply(facts,urls):
        return {"status":"completed","usage":{"input_tokens":100,"output_tokens":50},"output":[
            {"type":"web_search_call","action":{"sources":[{"url":u} for u in urls]}},
            {"type":"message","content":[{"type":"output_text","text":json.dumps({"facts":facts})}]}]}

    @patch("app.ai_usage.credentials",return_value=("dummy","gpt-6.2-sol"))
    @patch("app.company_search.page_text",return_value=FACT["passage"])
    @patch("app.ai_usage.httpx.post")
    def test_paid_search_only_on_click_cached_and_metered(self,post,read,credentials):
        post.return_value.status_code=200
        post.return_value.json.return_value=self.reply([FACT],[FACT["url"]])
        self.client.get(self.base)
        post.assert_not_called()
        self.assertEqual(self.search().status_code,200)
        self.assertEqual(len(self.search().json()["facts"]),1)
        post.assert_called_once()
        body=post.call_args.kwargs["json"]
        self.assertEqual(json.loads(body["input"]),{"domain":"example.org","employer":"Example"})
        self.assertFalse(body["store"])
        row=ai_usage.summary(self.client.app.state.studio_settings)["rows"][0]
        self.assertEqual(row["task"],"research")
        self.assertAlmostEqual(row["cost"],0.0107)

    def test_failed_refresh_keeps_previous_findings_and_stale_date(self):
        with patch("app.company_search.search",return_value=[FACT]):
            self.search()
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE v2_employers SET refreshed='2001-01-01T00:00:00+00:00'")
        with patch("app.company_search.search",return_value=[]) as search:
            self.assertTrue(self.search().json()["company"]["stale"])
            search.assert_not_called()
            self.assertEqual(self.search(True).status_code,409)
        self.assertEqual(len(self.client.get(self.base).json()["facts"]),1)

    def test_private_source_refused_before_connection(self):
        from app.job_intake import FetchError
        with patch("socket.getaddrinfo",return_value=[(None,None,None,None,("127.0.0.1",443))]), \
             patch("app.company_search.HTTPSConnection") as connect, self.assertRaises(FetchError):
            company_search.page_text(SITE)
        connect.assert_not_called()

    def test_research_requires_local_user_action(self):
        with patch("app.company_search.search") as search:
            result = self.client.post(self.base+"/search",json=self.link,headers={"Origin":"https://other.org"})
            self.assertEqual(result.status_code,403)
            search.assert_not_called()

    def test_refresh_preserves_manual_and_unchanged_selections(self):
        manual = self.client.post(self.base+"/facts",json=dict(FACT,**self.link)).json()["facts"][0]
        with patch("app.company_search.search",return_value=[dict(FACT,summary="Local services.")]):
            web = self.search().json()["facts"][1]
            self.client.patch(self.base+"/facts/"+str(web["id"]),json=dict(self.link,selected=True))
            state = self.search(True).json()
            self.assertEqual(len(state["facts"]),2)
            self.assertEqual(state["facts"][0]["id"],web["id"])
            self.assertTrue(state["facts"][0]["selected"])
            self.assertEqual(state["facts"][1]["id"],manual["id"])

    def test_disabled_research_and_zero_budget_preserve_manual_path(self):
        with patch("app.ai_usage.httpx.post") as post,patch("app.ai_usage.credentials",return_value=("",None)):
            self.assertEqual(self.search().status_code,409)
            ai_usage.set_limit(self.client.app.state.studio_settings,0)
            with patch("app.ai_usage.credentials",return_value=("dummy","gpt-6.2-sol")):
                self.assertEqual(self.search().status_code,409)
            post.assert_not_called()
        self.assertEqual(self.client.post(self.base+"/facts",json=dict(FACT,**self.link)).status_code,200)
