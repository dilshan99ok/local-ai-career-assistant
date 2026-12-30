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
            self.assertEqual(db.execute("SELECT max(version) FROM v2_schema_migrations").fetchone()[0],18)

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
    def test_letter_contact_and_department_fallbacks(self):
        from app.letters import letter_greeting
        for contact in (None, "Recruitment", "Podium", "HR", "jobs@example.org", "Hiring team"):
            self.assertEqual(letter_greeting(contact, "direct", "Podium"), "Dear Hiring Manager,")
        for contact, kind in [("Recruitment team", "direct"), ("Recruitment", "agency"), (None, "unknown")]:
            self.assertEqual(letter_greeting(contact, kind, "Example"), "Dear Recruitment Team,")
        self.assertEqual(letter_greeting("  Ana-Maria O’Neil ", "agency", "Example"), "Dear Ana-Maria O’Neil,")

    def test_letter_title_preserves_specialisation_and_advertised_spelling(self):
        from app.letters import letter_title
        self.assertEqual(letter_title("Tech Filed Eng (T2) - Ballarat, VIC", "Melbourne VIC"), "Tech Filed Eng (T2)")
        role = "Application Integration Specialist - AI"
        self.assertEqual(letter_title(role, "Melbourne VIC"), role)
        self.assertEqual(letter_title(role+" – Melbourne VIC", None), role)
        self.assertEqual(letter_title(role+" | Melbourne", "Melbourne"), role)

    def test_complete_letter_local_name_and_audience(self):
        from types import SimpleNamespace as NS
        from app.letter_brief import applicant_name
        from app.letters import compose, payload
        item=NS(type="Detail",text="Alex Morgan")
        snapshot=NS(state="ready",sections=[NS(name="Header",items=[item])])
        inputs=dict(role="Endpoint Administrator",research=["The organisation provides community care."])
        data=dict(applicant=applicant_name(snapshot),greeting="Dear Sam,",inputs=inputs,
                  audience=dict(kind="direct",employer="Example Care"))
        request=payload("test",inputs,"")
        self.assertIn("one selected research point",request["instructions"])
        self.assertNotIn("Alex Morgan",json.dumps(request))
        body="What I enjoy is making work easier for staff providing community care."
        letter=compose(data,body)
        self.assertTrue(letter.startswith("Dear Sam,\n\nI’m applying for the Endpoint Administrator role at Example Care."))
        self.assertIn("Thank you for considering my application.",letter)
        self.assertNotIn("happy to chat",letter)
        self.assertTrue(letter.endswith("Kind regards,\nAlex Morgan"))
        data["audience"]["kind"]="agency"
        self.assertIn("your client, Example Care",compose(data,body))
        data["audience"]["kind"]="unknown"
        self.assertNotIn("Example Care",compose(data,body))
        self.assertIn("your client’s team",compose(data,body))
        for item.text in ["IT Support Engineer","alex@example.com","Curriculum Vitae","Alex Morgan | Melbourne"]:
            self.assertEqual(applicant_name(snapshot),"")

    def test_professional_letter_brief_with_limited_evidence(self):
        from app.letter_brief import VOICE
        from app.letters import payload
        inputs = dict(research=[], examples=[dict(text="Assisted with lab troubleshooting.")])
        request = payload("test", inputs, VOICE)
        self.assertEqual(json.loads(request["input"]), inputs)
        for phrase in ("short sentences", "170–230", "only when supported", "lab qualifiers",
                       "Do not speculate", "Do not repeat the same benefit"):
            self.assertIn(phrase, request["instructions"])
        self.assertNotIn("one selected research point", request["instructions"])

    def test_letter_job_labels_do_not_grant_candidate_experience(self):
        from app.letters import validate_body
        from app.letter_brief import role_insights
        duty = "You will provide comprehensive Level 1 and 2 technical support."
        boilerplate = "We recognise that diverse experiences and perspectives strengthen the communities we support."
        priorities = role_insights(duty+"\n"+boilerplate,[],[])["priorities"]
        self.assertEqual(priorities,[duty])
        inputs = dict(role="Endpoint Administrator",priorities=priorities,topics=["Windows 11"],
                      examples=[dict(text="Assisted with troubleshooting on Linux servers.")],notes={})
        body = "I’m drawn to the Level 1 and Level 2 support work. I enjoy helping users resolve issues."
        self.assertEqual(validate_body("Dear team,\n\n"+body+"\n\nKind regards,\n[Your Name]",inputs),body)
        for claim in ["I provided Level 1 and 2 technical support in my previous role.",
                      "I have 2 years of experience troubleshooting devices.",
                      "I managed Windows 11 deployments across the organisation.",
                      "The role involves Level 1 and 2 support. I managed 11 people."]:
            with self.assertRaises(ResearchError):
                validate_body(claim,inputs)
        inputs["examples"][0]["text"]="I supported Windows 11 devices in a lab."
        validate_body("In a lab, I supported Windows 11 devices during training.",inputs)

    def test_cited_brand_and_homepage_variants(self):
        from app.company_sites import lookup_result
        def find(url, *sources):
            data = self.reply([], list(sources))
            data["output"][1]["content"][0]["text"] = json.dumps({"url":url})
            return lookup_result(data,"Example Australia Limited")["site"]
        self.assertEqual(find(SITE,"https://www.example.org/about/"),"https://www.example.org")
        self.assertEqual(find("",SITE+"/news"),SITE)
        for url,links in [("",[SITE,"https://example.com"]),("",["https://example.org.fake.com"]),
                          ("https://other.org",[SITE]),("",["https://linkedin.com/example"])]:
            with self.assertRaises(ResearchError):
                find(url,*links)

    @patch("app.company_search.page_text")
    def test_read_source_without_saving_or_spending(self,page):
        page.return_value="Skip to main content\n"+FACT["passage"]+"\n"+FACT["passage"]
        path = self.base+"/passages"
        args = dict(self.link,url=SITE+"/about")
        with patch("app.ai_usage.post") as paid:
            self.assertEqual(self.client.post(path,json=args).json()["passages"],[FACT["passage"]])
            self.assertEqual(self.client.get(self.base).json()["facts"],[])
            self.assertEqual(self.client.post(path,json=dict(args,employer=999)).status_code,409)
            self.assertEqual(self.client.post(path,json=dict(args,url="http://localhost")).status_code,409)
            page.assert_called_once()
            paid.assert_not_called()

    def test_application_review(self):
        path = "/api/jobs/1/review"
        with patch("app.ai_usage.post") as paid:
            data = self.client.get(path).json()
            self.assertEqual(data["selected"], 7)
            self.assertTrue(data["check"])
            self.assertEqual(self.client.post(path+"/source/999").status_code, 409)
            self.assertEqual(self.client.post(path+"/source/7").json()["selected"], 7)
            self.assertEqual(self.client.get(path+"?document=918").status_code, 404)
            paid.assert_not_called()

    def test_rights_filter_before_pagination(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET raw_description='Must have the right to work in Australia.' WHERE id=1")
        data = self.client.get("/api/jobs?eligibility=general_work_rights&page_size=1").json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["items"][0]["id"], 1)
        self.assertEqual(self.client.get("/api/jobs?eligibility=sponsorship").json()["total"], 0)

    def test_letter_versions_export_and_conflicts(self):
        import io, zipfile, xml.etree.ElementTree as ET
        path = "/api/jobs/1/letter"
        data = self.client.get(path).json()
        payload = dict(context=data["context"],latest=None,body="Dear team,\n\nSupport & maintenance <test>")
        saved = self.client.post(path,json=payload).json()
        self.assertEqual(self.client.post(path,json=payload).status_code,409)
        self.assertEqual(self.client.get(path).json()["versions"],[saved])
        doc = self.client.get(path+"/"+str(saved["id"])+"/docx")
        with zipfile.ZipFile(io.BytesIO(doc.content)) as z:
            xml = ET.fromstring(z.read("word/document.xml"))
            self.assertIn("Support & maintenance <test>","".join(xml.itertext()))
        self.assertEqual(self.client.get("/api/jobs/912/letter/"+str(saved["id"])+"/docx").status_code,409)
        self.client.post(self.base+"/identify",json={"kind":"unknown"})
        self.assertEqual(self.client.post(path,json=dict(payload,latest=saved["id"])).status_code,409)
        self.assertNotEqual(self.client.get(path).json()["context"],saved["context"])

    @patch("app.ai_usage.httpx.post")
    def test_generate_letter_with_filtered_inputs_and_budget(self, post):
        path="/api/jobs/1/letter"
        self.client.post(self.base+"/identify",json={"kind":"unknown"})
        self.client.post(self.base+"/notes",json=dict(employer=None,interest="email me at private@example.org",
                         contribution="I helped users troubleshoot connectivity in a lab."))
        store=self.client.app.state.studio_settings
        with patch.object(store,"active",return_value=("synthetic","gpt-6-luna")):
            data = self.client.get(path).json()
            post.assert_not_called()
            self.assertTrue(data["omitted"])
            self.assertFalse(data["inputs"]["research"])
            self.assertEqual(data["inputs"]["audience"],"unknown")
            self.assertGreater(data["hold"],0)
            args=dict(context=data["context"])
            reply=dict(type="output_text",text="I helped users troubleshoot connectivity in a lab. I would bring that same patience to your client’s team.")
            post.return_value.status_code=200
            post.return_value.json.return_value=dict(status="completed",output=[dict(content=[reply])],
                usage=dict(input_tokens=100,output_tokens=50))
            response=self.client.post(path+"/generate",json=args)
            self.assertIn("in a lab",response.json()["body"])
            self.assertEqual(post.call_count,1)
            self.assertNotIn("private@",post.call_args.kwargs["json"]["input"])
            self.assertEqual(self.client.get(path).json()["versions"],[])
            reply["text"]="I independently managed 9000 production servers across the region."
            rejected=self.client.post(path+"/generate",json=args)
            self.assertEqual(rejected.status_code,409)
            self.assertIn("added a number",rejected.json()["message"])
            self.assertNotIn("9000",rejected.text)
            ai_usage.set_limit(store,0)
            self.assertEqual(self.client.post(path+"/generate",json=args).status_code,409)
            self.assertEqual(post.call_count,2)
            self.assertEqual(ai_usage.summary(store)["rows"][0]["task"],"letter")

    def test_refresh_keeps_selected_recruiter_signal_local_to_this_job(self):
        repo = Companies(self.path)
        employer = self.link["employer"]
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET company='Example', raw_description='' WHERE id=1")
            db.execute("UPDATE v2_research_jobs SET listed_company='Example',confirmed=0 WHERE job_id=1")
        repo.save(1, employer, [dict(FACT, summary="Its recruitment services cover temporary roles.")], refresh=True)
        fact = repo.read(1)["facts"][0]
        repo.change(1, employer, fact["id"], selected=True)
        repo.save(1, employer, [FACT], refresh=True)
        state = self.client.get(self.base).json()
        self.assertTrue(state["advertiser"]["review"])
        self.assertEqual(state["advertiser"]["kind"], "unknown")
        self.assertFalse(state["brief"]["sources"])
        self.assertIsNone(state["brief"]["audience"]["employer"])
        from app.advertiser import advertiser
        with closing(repo.connect()) as db:
            other = advertiser(db, dict(id=912,company="Example"))
            self.assertEqual(other["kind"], "direct")
        repo.identify(1,"direct","Example",SITE)
        confirmed = self.client.get(self.base).json()
        self.assertTrue(confirmed["advertiser"]["confirmed"])
        self.assertEqual(confirmed["advertiser"]["kind"],"direct")
        self.assertTrue(confirmed["brief"]["sources"][0]["previous"])

    def test_listing_signals(self):
        from app.advertiser import detect
        self.assertEqual(detect("Orbit Recruitment","Join our internal team")[0],"direct")
        self.assertEqual(detect("Orbit","We support our clients.","IT Recruiter")[0],"direct")
        self.assertEqual(detect("Orbit","Our client is a national bank")[0],"unknown")
        self.assertEqual(detect("Orbit","", "Recruitment Consultant")[0],"unknown")
        self.assertEqual(detect("Orbit","", evidence="Offers recruitment services")[0],"unknown")
        self.assertEqual(detect("Orbit","Our client, West Health, needs support.")[:2],("agency","West Health"))

    def test_review_and_manual_override(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE v2_research_jobs SET confirmed=0")
            db.execute("UPDATE jobs SET raw_description='Recruiting on behalf of West Health.' WHERE id=1")
        result = self.client.get(self.base).json()
        self.assertTrue(result["advertiser"]["review"])
        self.assertIsNone(result["suggestion"])
        self.assertEqual(self.search().status_code,409)
        path = self.base+"/identify"
        self.assertEqual(self.client.post(path,json=dict(kind="agency",name=result["listed"])).status_code,409)
        result = self.client.post(path,json=dict(kind="agency",name="South Health")).json()
        self.assertEqual(result["brief"]["audience"]["employer"],"South Health")
        self.assertEqual(result["brief"]["audience"]["recipient"],result["listed"])
        self.assertEqual(self.client.get("/api/jobs/1").json()["advertiser"],result["advertiser"])
        self.client.post(path,json=dict(kind="direct",name="Orbit"))
        result = self.client.get(self.base).json()
        self.assertEqual(result["advertiser"]["kind"],"direct")
        self.assertTrue(result["advertiser"]["confirmed"])
        result = self.client.post(path,json=dict(kind="unknown")).json()
        self.assertIsNone(result["brief"]["audience"]["employer"])
        self.assertIn("without guessing",result["brief"]["voice"])

    def test_version_16_upgrade_preserves_choice_and_blocks_conflicting_facts(self):
        fact = self.client.post(self.base+"/facts",json=dict(FACT,**self.link)).json()["facts"][0]
        self.client.patch(self.base+"/facts/"+str(fact["id"]),json=dict(self.link,selected=True))
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE jobs SET raw_description='Our client is looking for a technician.' WHERE id=1")
            db.execute("ALTER TABLE v2_research_jobs DROP COLUMN confirmed")
            db.execute("UPDATE v2_schema_migrations SET version=16 WHERE version=18")
        # Isolate the fixture setup backup from the simulated next startup.
        (self.path.parent/"backups").rename(self.path.parent/"fixture-backups")
        ensure_v2_schema(self.path)
        backup, = (self.path.parent/"backups").glob("premigration_research_*.db")
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute("SELECT max(version) FROM v2_schema_migrations").fetchone()[0],16)
        state = self.client.get(self.base).json()
        self.assertTrue(state["facts"][0]["selected"])
        self.assertFalse(state["brief"]["sources"])
        self.assertTrue(state["advertiser"]["review"])
        state = self.client.post(self.base+"/identify",json=dict(kind="direct",name="Example",site=SITE)).json()
        self.assertEqual(len(state["brief"]["sources"]),1)

    def test_contact_suggests_only_matching_domain_without_search(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("DELETE FROM v2_research_jobs")
            db.execute("UPDATE jobs SET company='Exampleton',source_url=NULL,raw_description='' WHERE id=1")
            db.execute("""INSERT INTO v2_applications(job_id,company,job_title,contact_email,current_status,created_at,updated_at)
                VALUES(1,'Exampleton','Support','person@exampletonxy.com.au.','Applied',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
        with patch("app.ai_usage.httpx.post") as post:
            result = self.client.get(self.base).json()
            post.assert_not_called()
        self.assertEqual(result["suggestion"],dict(site="https://exampletonxy.com.au",reason="Contact email"))
        self.assertNotIn("person@",json.dumps(result))
        self.assertIsNone(result["company"])

    def test_contact_domain_guardrails(self):
        from app.company_sites import suggest
        self.assertIsNone(suggest("Example", [], "", "", "person@agency.com"))
        self.assertIsNone(suggest("Example", [], "", "", "person@example.com.fake.org"))
        self.assertIsNone(suggest("Example", [], "", "", "person@exampleunrelated.org"))
        self.assertIsNone(suggest("Example", [], "", "a@example.org", "person@example.com"))
        self.assertEqual(suggest("Orbit", [], "", "Contact a@orbit.org.")["site"], "https://orbit.org")

    def test_missing_site_allows_notes_and_later_confirmation(self):
        identity=dict(kind="direct",name="Orbit")
        state=self.client.post(self.base+"/identify",json=identity).json()
        employer=state["company"]["id"]
        self.assertFalse(state["company"]["site"])
        self.assertFalse(Companies(self.path).known_sites("Orbit"))
        with patch("app.company_search.search") as search:
            self.assertEqual(self.client.post(self.base+"/search",json=dict(employer=employer)).status_code,409)
            search.assert_not_called()
        self.client.post(self.base+"/notes",json=dict(employer=employer,interest="Schools",contribution="Support"))
        self.client.post(self.base+"/facts",json=dict(FACT,employer=employer))
        linked=self.client.post(self.base+"/identify",json=dict(identity,site=SITE)).json()
        self.assertEqual(linked["brief"]["notes"]["interest"],"Schools")
        self.assertEqual(linked["facts"][0]["summary"],FACT["summary"])

    def test_automatic_suggestions_are_local_and_unconfirmed(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("DELETE FROM v2_research_jobs")
            db.execute("UPDATE jobs SET company='Orbit Pty Ltd',source_url='https://seek.com.au/job/1',raw_description='Visit https://orbit.com.au/jobs?id=123' WHERE id=1")
        with patch("app.ai_usage.httpx.post") as post:
            state = self.client.get(self.base).json()
            self.assertEqual(state["suggestion"],dict(site="https://orbit.com.au",reason="Job description"))
            self.assertIsNone(state["company"])
            with closing(sqlite3.connect(self.path)) as db,db:
                db.execute("UPDATE jobs SET company='Example',raw_description='' WHERE id=1")
            self.assertEqual(self.client.get(self.base).json()["suggestion"]["site"],SITE)
            post.assert_not_called()

    def test_conflicting_and_third_party_domains_do_not_autofill(self):
        from app.company_sites import suggest
        self.assertIsNone(suggest("Orbit", [], "https://orbit.com", "See www.orbit.com.au"))
        self.assertIsNone(suggest("Orbit", [], "https://orbit.com.other.org", "https://orbit.linkedin.com"))
        self.assertIsNone(suggest("Orbit", [], "https://other.com/orbit", "https://orbit.com@other.com"))
        self.assertIsNone(suggest("Unknown", [], "https://unknown.com", ""))
        self.assertEqual(suggest("Orbit", [], "https://careers.orbit.org/jobs", "")["site"],"https://careers.orbit.org")

    @patch("app.ai_usage.credentials",return_value=("dummy","gpt-6.2-sol"))
    @patch("app.ai_usage.httpx.post")
    def test_lookup_only_sends_name_and_requires_cited_site(self,post,credentials):
        path = self.base+"/lookup"
        body = dict(kind="agency",name="Orbit")
        for bad in ["unknown","a@example.org","https://example.org"]:
            self.assertEqual(self.client.post(path,json=dict(body,name=bad)).status_code,409)
        self.assertEqual(self.client.post(path,json=body,headers={"Origin":"https://other.org"}).status_code,403)
        post.assert_not_called()
        post.return_value.status_code=200
        for url,source,status in [("https://linkedin.com/jobs","https://linkedin.com/jobs",409),
                                   ("https://fake.org",SITE,409),(SITE+"/about",SITE+"/about",200)]:
            data = self.reply([], [source])
            data["output"][1]["content"][0]["text"] = json.dumps({"url":url})
            post.return_value.json.return_value=data
            result=self.client.post(path,json=body)
            self.assertEqual(result.status_code,status)
        self.assertEqual(result.json()["site"],SITE)
        self.assertEqual(json.loads(post.call_args.kwargs["json"]["input"]),{"employer":"Orbit"})
        self.assertEqual(self.client.get(self.base).json()["company"]["name"],"Example")
        ai_usage.set_limit(self.client.app.state.studio_settings,0)
        self.assertEqual(self.client.post(path,json=body).status_code,409)
        self.assertEqual(post.call_count,3)

    def test_brief_uses_only_selected_sources_and_job_specific_notes(self):
        chosen = self.client.post(self.base+"/facts",json=dict(FACT,**self.link)).json()["facts"][0]
        self.client.post(self.base+"/facts",json=dict(FACT,**self.link,summary="Unselected service."))
        self.client.patch(self.base+"/facts/"+str(chosen["id"]),json=dict(self.link,selected=True))
        values = dict(interest="I like helping local schools.", contribution="I could help explain fixes clearly.")
        with patch("app.ai_usage.httpx.post") as post:
            response = self.client.post(self.base+"/notes",json=dict(values,**self.link))
            self.assertEqual(response.status_code,200)
            brief = self.client.get(self.base).json()["brief"]
            post.assert_not_called()
        self.assertEqual(brief["notes"],values)
        self.assertEqual([f["id"] for f in brief["sources"]],[chosen["id"]])
        self.assertEqual(brief["sources"][0]["url"],FACT["url"])
        self.assertIn("without retelling",brief["voice"])
        changed = self.client.post(self.base+"/identify",json={"kind":"unknown"}).json()
        self.assertFalse(changed["brief"]["sources"])
        self.assertFalse(changed["brief"]["notes"]["interest"])
        self.assertEqual(self.client.post(self.base+"/notes",json=dict(values,**self.link)).status_code,409)
        self.assertEqual(self.client.post(self.base+"/notes",json=dict(values,employer=None)).status_code,200)

    def test_selected_source_survives_changed_search_but_can_be_deselected(self):
        with patch("app.company_search.search",return_value=[FACT]):
            web = self.search().json()["facts"][0]
        url = self.base+"/facts/"+str(web["id"])
        self.client.patch(url,json=dict(self.link,selected=True))
        with patch("app.company_search.search",return_value=[dict(FACT,summary="Updated finding.")]):
            brief = self.search(True).json()["brief"]
        self.assertTrue(brief["sources"][0]["previous"])
        self.assertEqual(brief["sources"][0]["summary"],FACT["summary"])
        state = self.client.patch(url,json=dict(self.link,selected=False)).json()
        self.assertEqual(len(state["facts"]),1)
        self.assertFalse(state["brief"]["sources"])

    def test_no_recommendation_still_allows_notes(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("DELETE FROM job_resume_recommendations")
        self.assertIsNone(self.client.get(self.base).json()["brief"]["profile_id"])

    def test_brief_keeps_lab_and_work_separate_and_omits_goals(self):
        from app.letter_brief import letter_brief
        from types import SimpleNamespace as NS
        def section(name, text):
            return NS(name=name,items=[NS(text=text,type="Bullet")])
        cv = NS(state="ready",recommended_cv=NS(id=123),sections=[
            section("Profile","Seeking Azure work."),section("Projects & Labs","Used hardware in a private lab."),
            section("Experience","Supported Linux at Private Employer."),section("Skills","DNS")])
        state = dict(notes={},facts=[dict(FACT,passage="Our Linux team helps local schools.",selected=1,
                    id=1,retrieved="today",active=1,origin="Manual",published=None)])
        jd = "Linux and hardware required. Azure and DNS. You will learn Python."
        answers = {"Hardware":"lab","Linux":"work"}
        brief = letter_brief(jd,state,cv,answers)
        self.assertEqual(brief["sources"][0]["topics"],["Linux"])
        topics = {topic["term"]:topic["references"] for topic in brief["topics"]}
        self.assertEqual(topics,{"Hardware":["Confirmed in a lab","Projects & Labs"],
                                "Linux":["Confirmed at work","Experience"],"DNS":["Skills"],"Azure":[]})
        self.assertNotIn("Private Employer",json.dumps(brief))
        self.assertEqual(brief["insights"]["examples"][0]["section"],"Projects & Labs")
        self.assertIn("Linux and hardware required.",brief["insights"]["priorities"])
        cv.state = "stale"
        self.assertFalse(any(t["references"] for t in letter_brief(jd,state,cv,answers)["topics"]))

    def test_web_boilerplate_rejected(self):
        noisy = dict(FACT,passage="Skip to main content. Apply now for new job alerts.")
        with patch("app.company_search.page_text",return_value=noisy["passage"]):
            self.assertFalse(company_search.verified_facts(self.reply([noisy],[FACT["url"]]),SITE))

    def test_edited_source_is_not_overwritten_or_duplicated_on_refresh(self):
        with patch("app.company_search.search",return_value=[FACT]):
            web = self.search().json()["facts"][0]
            self.client.patch(self.base+"/facts/"+str(web["id"]),json=dict(self.link,summary="Corrected wording."))
            facts = self.search(True).json()["facts"]
        self.assertEqual([fact["summary"] for fact in facts],["Corrected wording."])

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
