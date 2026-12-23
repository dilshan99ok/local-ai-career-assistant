import sqlite3
import os
from unittest.mock import patch
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.studio_terms import alignment, job_terms, focused_profile
from app.docx_export import inspect_target, apply_targets
from tests.test_api import build_database, make_docx


class StudioFlow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "sandbox.db"
        build_database(self.path)
        self.client = TestClient(create_app(Settings(self.path, self.path.parent / "excluded.db")))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def start(self, section, line):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET raw_description='Microsoft 365 and DNS required' WHERE id=1")
            db.execute("UPDATE resume_profiles SET resume_text=?, source_file=?, skills_json='[]' WHERE id=7",
                       (section + "\n" + line, make_docx(line)))
            db.execute("DELETE FROM job_skills")
        self.assertEqual(self.client.post("/api/jobs/1/recommendation").status_code, 200)
        return self.client.post("/api/jobs/1/draft").json()

    def accept(self, row):
        return self.client.patch("/api/jobs/1/draft/suggestions/" + row["id"],
                                 json={"action_state": "accepted", "edited_text": row["current_text"]}).json()

    def test_profile_accept_rescores_and_retains_export_after_discard(self):
        draft = self.start("Profile", "I support M365 users.")
        self.assertEqual(draft["optimisation"]["before"], draft["optimisation"]["after"])
        approved = self.accept(draft["suggestions"][0])
        self.assertEqual(approved["optimisation"]["after"]["score"], 50)
        self.assertEqual(approved["optimisation"]["before"]["score"], 25)
        response = self.client.get("/api/jobs/1/draft/download")
        self.assertEqual(response.status_code, 200)
        self.client.get("/api/jobs/1/draft/download")
        self.client.delete("/api/jobs/1/draft")
        versions = self.client.get("/api/jobs/1").json()["tailored_versions"]
        self.assertEqual(len(versions), 1)
        path = "/documents/" + str(versions[0]["id"])
        self.assertTrue(self.client.get("/api/jobs/1" + path).content == response.content)
        self.assertGreaterEqual(self.client.get("/api/jobs/2" + path).status_code, 400)

    def test_confirmed_lab_stays_lab_and_requires_approval(self):
        self.start("Skills", "Networking: TCP/IP.")
        url = "/api/jobs/1/draft/experience"
        draft = self.client.put(url, json={"term":"DNS", "context":"lab"}).json()
        self.assertFalse(draft["download_available"])
        row = draft["suggestions"][0]
        self.assertTrue("I have experience with DNS in a lab." in row["current_text"])
        self.assertTrue(self.accept(row)["download_available"])
        self.assertEqual(self.client.get("/api/jobs/1/draft").json()["optimisation"]["answers"]["DNS"], "lab")

    def test_skip_forget_and_reject_unknown_term(self):
        self.start("Skills", "Linux")
        url = "/api/jobs/1/draft/experience"
        for choice in ["skip", "forget"]:
            draft = self.client.put(url, json={"term":"DNS", "context":choice}).json()
            self.assertFalse(draft["suggestions"])
        self.assertFalse(draft["optimisation"]["answers"])
        self.assertGreaterEqual(self.client.put(url, json={"term":"Other", "context":"work"}).status_code, 400)

    def test_no_unrelated_skill_insertion(self):
        self.start("Skills", "Identity: MFA.")
        draft = self.client.put("/api/jobs/1/draft/experience", json={"term":"DNS", "context":"work"}).json()
        self.assertFalse(draft["suggestions"])

    def test_objective_does_not_earn_experience_credit(self):
        score = alignment({"Networking", "DNS"}, "I studied DNS. Seeking a role in networking.")
        self.assertEqual(score["missing"], ["Networking"])
        self.assertEqual(alignment({"Networking"}, "Seeking a role in networking.", include_objectives=True)["score"], 100)

    def test_confirmed_systems_skills_keep_context_until_accepted(self):
        self.start("Skills", "Systems and development: Linux.")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET raw_description='Hardware, IT infrastructure and data centre operations.' WHERE id=1")
        for term, setting in [("Hardware","lab"), ("Data Centre Operations","lab"), ("IT Infrastructure","work")]:
            draft = self.client.put("/api/jobs/1/draft/experience", json={"term":term,"context":setting}).json()
        row = next(r for r in draft["suggestions"] if r["job_target"] == "Highlight Confirmed skills")
        self.assertTrue(row["current_text"].endswith(
            "My workplace experience with IT infrastructure is complemented by lab practice in data centre operations and hardware."))
        self.assertEqual(draft["optimisation"]["after"]["score"], 0)
        self.assertEqual(self.accept(row)["optimisation"]["after"]["score"], 100)

    def test_training_only_is_visible_but_unscored(self):
        from app.studio_rewrite import training
        description = "DNS required. You will learn hardware diagnostics."
        terms = job_terms(description, [])
        self.assertEqual(terms, {"DNS"})
        self.assertEqual(training(description, terms), ["Hardware Troubleshooting"])

    def test_support_equivalence_and_priorities(self):
        score = alignment({"Technical Support", "DNS"}, "IT support", "Technical support required. DNS preferred.")
        self.assertEqual(score["related"], ["Technical Support"])
        self.assertEqual(score["score"], 38)
        self.assertEqual(alignment({"Technical Support"}, "No IT support")["matched"], 0)

    @patch.dict(os.environ, OPENAI_API_KEY="dummy", AIJA_V2_STUDIO_MODEL="gpt-6.2-sol")
    @patch("app.studio_rewrite.httpx.post")
    def test_refine_validates_choice_and_exports_only_after_approval(self, post):
        self.start("Profile", "I practise DNS. Seeking a position in operations.")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET raw_description='IT infrastructure and DNS' WHERE id=1")
        response = post.return_value.json
        def select(text):
            response.return_value = {"status":"completed","output":[{"content":[{"type":"output_text","text":text}]}]}
            return self.client.post("/api/jobs/1/draft/refine")
        self.assertTrue(400 <= select('{"id":0,"claim":"invented"}').status_code < 500)
        result = select('{"id":0}')
        self.assertEqual(result.status_code, 200)
        self.assertNotIn("practise", post.call_args.kwargs["json"]["input"])
        self.assertFalse(result.json()["download_available"])
        row = self.client.get("/api/jobs/1/draft").json()["suggestions"][0]
        self.assertTrue(row["job_target"].startswith("AI focus"))
        self.assertTrue(row["current_text"].startswith("I practise DNS. Seeking a role in IT infrastructure"))
        self.assertTrue(self.accept(row)["download_available"])
        self.assertEqual(self.client.get("/api/jobs/1/draft/download").status_code, 200)
        self.assertEqual(post.call_count, 2)

    @patch.dict(os.environ, OPENAI_API_KEY="dummy", AIJA_V2_STUDIO_MODEL="gpt-6.2-sol")
    @patch("app.ai_usage.httpx.post")
    def test_optimise_filters_and_exports_only_approved_edits(self, post):
        import json
        self.start("Experience", "Provided support for DNS in a lab.")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET raw_description='DNS required. Contact test@example.invalid for DNS.' WHERE id=1")
        def send(text):
            post.return_value.json.return_value = {"status":"completed","output":[{"content":[
                {"type":"output_text","text":json.dumps({"edits":[{"id":0,"text":text}]})}]}]}
            return self.client.post("/api/jobs/1/draft/optimise")
        self.assertTrue(400 <= send("Led DNS projects for 10 years.").status_code < 500)
        result = send("Supported DNS in a lab.")
        self.assertEqual(result.status_code, 200)
        self.assertNotIn("@",post.call_args.kwargs["json"]["input"])
        self.assertFalse(result.json()["download_available"])
        row = self.client.get("/api/jobs/1/draft").json()["suggestions"][0]
        self.assertEqual(row["job_target"],"AI · Experience")
        unsafe = self.client.patch("/api/jobs/1/draft/suggestions/"+row["id"],
                                   json={"action_state":"accepted","edited_text":"Supported DNS at work."})
        self.assertTrue(400 <= unsafe.status_code < 500)
        self.assertTrue(self.accept(row)["download_available"])
        self.assertEqual(self.client.get("/api/jobs/1/draft/download").status_code,200)
        self.assertEqual(post.call_count,2)

    def test_optimise_salvages_only_verified_goal_and_confirmed_skills(self):
        from app.optimise import checked_edit
        from types import SimpleNamespace
        ctx = SimpleNamespace(terms={"Networking"},resume_text="I study networking.")
        target = ("Profile",0,"I study networking. Seeking a role in support.",[])
        self.assertEqual(checked_edit(ctx,target,"Led 40 engineers. Seeking a role in networking."),
                         "I study networking. Seeking a role in networking.")
        target = ("Skills",0,"Systems: Linux.",["Lab practice in hardware, servers.","Workplace experience with IT infrastructure."])
        self.assertEqual(checked_edit(ctx,target,"Managed 500 servers."),
                         "Systems: Linux. My workplace experience with IT infrastructure is complemented by lab practice in hardware and servers.")

    @patch.dict(os.environ, OPENAI_API_KEY="dummy", AIJA_V2_STUDIO_MODEL="gpt-6.2-sol")
    @patch("app.ai_usage.httpx.post")
    def test_empty_ai_result_still_integrates_local_confirmations(self, post):
        self.start("Skills","Networking: TCP/IP.")
        self.client.put("/api/jobs/1/draft/experience",json={"term":"DNS","context":"lab"})
        post.return_value.json.return_value = {"status":"completed","output":[{"content":[
            {"type":"output_text","text":'{"edits":[]}'}]}]}
        result = self.client.post("/api/jobs/1/draft/optimise")
        self.assertEqual(result.status_code,200)
        row = result.json()["suggestions"][0]
        self.assertEqual(row["job_target"],"Integrate confirmed skills")
        self.assertTrue(row["current_text"]=="Networking: TCP/IP. I have experience with DNS in a lab.")
        self.assertTrue(self.accept(row)["download_available"])
        post.assert_called_once()

    def test_optimise_preserves_scope_and_blocks_contact_lines(self):
        from app.optimise import valid, clean
        for value in ["DNS test@example.invalid","DNS 0412 345 678","DNS at Example Company"]:
            self.assertFalse(clean(value))
        target = ("Skills",0,"Systems: Linux.",["Lab practice in hardware."])
        self.assertTrue(valid(None,target,"Systems: Linux, with lab practice in hardware."))
        self.assertFalse(valid(None,target,"Systems: Linux, with workplace experience in hardware."))
        self.assertFalse(valid(None,("Experience",0,"Assisted with DNS.",[]),"Managed DNS."))

    @patch.dict(os.environ, OPENAI_API_KEY="dummy", AIJA_V2_STUDIO_MODEL="gpt-6.2-sol")
    @patch("app.ai_usage.httpx.post")
    def test_single_request_export_and_reload(self, post):
        import json
        from unittest.mock import Mock
        def reply(data):
            response = Mock(status_code=200)
            response.json.return_value = {"status":"completed","output":[{"content":[
                {"type":"output_text","text":json.dumps(data)}]}]}
            return response
        for section,source,rewrite in [
            ("Profile","I support users and troubleshoot DNS issues.","DNS troubleshooting and user support are my focus."),
            ("Experience","Resolved user tickets involving DNS.","Resolved DNS tickets for users."),
            ("Skills","Systems: Linux and DNS in order to support users.","Systems: Linux and DNS to support users.")]:
            with self.subTest(section=section):
                self.start(section,source)
                post.reset_mock()
                post.side_effect = [reply({"edits":[{"id":0,"text":rewrite}]})]
                result = self.client.post("/api/jobs/1/draft/optimise")
                self.assertEqual(result.status_code,200)
                self.assertIn("requirements",json.loads(post.call_args.kwargs["json"]["input"]))
                row = self.client.get("/api/jobs/1/draft").json()["suggestions"][0]
                self.assertTrue(row["current_text"]==rewrite)
                self.assertTrue(self.accept(row)["download_available"])
                self.assertEqual(self.client.get("/api/jobs/1/draft/download").status_code,200)
                post.assert_called_once()

    @patch.dict(os.environ, OPENAI_API_KEY="dummy", AIJA_V2_STUDIO_MODEL="gpt-6.2-sol")
    @patch("app.ai_usage.httpx.post")
    def test_invented_task_rejected_locally(self,post):
        from unittest.mock import Mock
        before = self.start("Experience","Resolved DNS tickets.")
        def reply(raw):
            response = Mock(status_code=200)
            response.json.return_value = {"status":"completed","output":[{"content":[
                {"type":"output_text","text":raw}]}]}
            return response
        post.return_value = reply('{"edits":[{"id":0,"text":"Designed DNS architecture."}]}')
        self.assertTrue(400 <= self.client.post("/api/jobs/1/draft/optimise").status_code < 500)
        post.assert_called_once()
        self.assertTrue(before["suggestions"]==self.client.get("/api/jobs/1/draft").json()["suggestions"])

    def test_one_call_cost_and_mixed_rewrites(self):
        from app import optimise, ai_usage
        from types import SimpleNamespace
        ctx = SimpleNamespace(terms={"DNS"}, generation=SimpleNamespace(job_description="DNS required."))
        items = [("Experience",0,"Resolved user tickets involving DNS.",[]),
                 ("Experience",1,"Supported DNS in a lab.",[])]
        model = "gpt-6.2-sol"
        self.assertEqual(optimise.estimate(ctx,items,model),ai_usage.reservation(optimise.body(ctx,items,model)))
        with patch("app.optimise.request",return_value={"edits":[
                {"id":0,"text":"Resolved DNS tickets for users."},
                {"id":1,"text":"Built DNS infrastructure in a lab."}]}) as send:
            changes = optimise.generate(ctx,items,SimpleNamespace(active=lambda:("dummy",model)))
        send.assert_called_once()
        self.assertEqual(list(changes),[("Experience",0)])

    def test_audit_binding_and_scope(self):
        from app.optimise import verified, reviewed_id, eligible
        from types import SimpleNamespace
        ctx = SimpleNamespace(generation=SimpleNamespace(job_description="DNS"))
        target = ("Experience",0,"Assisted with DNS in a lab.",[])
        text = "Assisted in a lab with DNS."
        key = reviewed_id(ctx,target,text)
        self.assertTrue(verified(ctx,target,text,key))
        self.assertFalse(verified(ctx,target,text+" Added tooling.",key))
        for claim in ["Managed DNS.","Assisted with DNS at work.","Assisted in a lab for 3 years."]:
            self.assertFalse(eligible(target,claim))
        ctx.generation.job_description = "Linux"
        self.assertFalse(verified(ctx,target,text,key))

    def test_audit_blocks_added_tools_and_swapped_confirmations(self):
        from app.optimise import eligible
        target = ("Skills",0,"Systems: Linux.",["Lab practice in hardware.","Workplace experience with DNS."])
        self.assertTrue(eligible(target,"Linux systems, workplace experience in DNS and lab practice in hardware."))
        self.assertFalse(eligible(target,"Linux systems, workplace experience in hardware and lab practice in DNS."))
        self.assertFalse(eligible(target,"Linux and AWS systems, workplace experience in DNS and lab practice in hardware."))

    def test_legacy_review_survives_without_new_request(self):
        from app.optimise import reviewed_id, verified
        from types import SimpleNamespace
        ctx = SimpleNamespace(generation=SimpleNamespace(job_description="DNS"))
        target = ("Experience",0,"Resolved DNS tickets.",[])
        text = "Resolved DNS support tickets."
        key = reviewed_id(ctx,target,text,"audit1")
        self.assertTrue(verified(ctx,target,text,key))
        self.assertFalse(verified(ctx,target,text+" Added claims.",key))

    def test_profile_keeps_aspirations_separate(self):
        from app.optimise import grounded
        from types import SimpleNamespace
        ctx = SimpleNamespace(terms={"Networking"})
        target = ("Profile",0,"Learning DNS. Seeking a role in networking.",[])
        self.assertFalse(grounded(ctx,target,"Networking and DNS experience."))
        self.assertFalse(grounded(ctx,target,"DNS skills. Seeking a role in networking."))
        self.assertTrue(grounded(ctx,target,"Learning DNS skills. Seeking a role in networking."))

    def test_skips_list_shuffling_and_punctuation_in_one_request(self):
        from app import optimise
        from types import SimpleNamespace
        ctx = SimpleNamespace(terms={"DNS","Networking"}, generation=SimpleNamespace(job_description="Networking and DNS."))
        items = [("Experience",0,"Supported DNS, networking and servers.",[]),
                 ("Skills",0,"Networking: DNS and VPN.",[]),
                 ("Experience",1,"Provided support for DNS.",[])]
        with patch("app.optimise.request",return_value={"edits":[
                {"id":0,"text":"Supported servers, DNS and networking."},
                {"id":1,"text":"NETWORKING: VPN, DNS."},
                {"id":2,"text":"Supported DNS."}]}) as send:
            result = optimise.generate(ctx,items,SimpleNamespace(active=lambda:("dummy","test")))
        send.assert_called_once()
        self.assertEqual(list(result),[("Experience",1)])

    def test_confirmation_context_across_job_categories(self):
        from app import optimise
        from app.tailoring import _skill_additions
        from types import SimpleNamespace
        for heading,term,setting in [
            ("Service desk","Technical Support","work"), ("Networking","DNS","lab"),
            ("Systems","IT Infrastructure","work"), ("Systems","Data Centre Operations","lab")]:
            with self.subTest(term=term):
                jd = f"{term} required."
                original = heading + ": ticket documentation."
                terms = job_terms(jd, [term])
                groups = _skill_additions([dict(type="Bullet",text=original)],terms,{term:setting})[0]
                target = ("Skills",0,original,groups)
                ctx = SimpleNamespace(terms=terms,generation=SimpleNamespace(job_description=jd))
                with patch("app.optimise.request",return_value={"edits":[{"id":0,"text":"Led production deployments."}]}) as send:
                    result = optimise.generate(ctx,[target],SimpleNamespace(active=lambda:("dummy","test")))
                send.assert_called_once()
                text = result["Skills",0]
                self.assertTrue(text.startswith(original + " I have "))
                self.assertTrue(term.casefold() in text.casefold())
                self.assertEqual("in a lab" in text, setting=="lab")
                self.assertEqual("workplace experience" in text, setting=="work")
                self.assertTrue(optimise.valid(ctx,target,text))
                self.assertNotIn("deployments",text)

    def test_previous_accepted_confirmation_survives_reload_and_export(self):
        self.start("Skills","Networking: TCP/IP.")
        old = "Networking: TCP/IP. Lab practice in DNS."
        with patch("app.optimise.integrated",return_value=old):
            response = self.client.put("/api/jobs/1/draft/experience",json={"term":"DNS","context":"lab"})
            self.accept(response.json()["suggestions"][0])
        saved = self.client.get("/api/jobs/1/draft").json()
        self.assertEqual(len(saved["suggestions"]),1)
        self.assertTrue(saved["suggestions"][0]["current_text"]==old)
        self.assertEqual(saved["suggestions"][0]["action_state"],"accepted")
        self.assertEqual(self.client.get("/api/jobs/1/draft/download").status_code,200)

    def test_trainee_core_terms(self):
        text = ("Maintain servers and network equipment. Exposure to IT hardware or technical support. "
                "Coordinate with AWS teams. Visit https://example.aws. You will learn SQL and Azure.")
        self.assertEqual(job_terms(text, ["AWS", "SQL"]), {"Servers", "Networking", "Hardware", "Technical Support"})

    def test_specific_fault_finding_counts_once(self):
        self.assertEqual(job_terms("Troubleshooting and network troubleshooting using AWS.", []),
                         {"Network Troubleshooting", "AWS"})

    def test_sparse_posting_has_counts_without_percentage(self):
        result = alignment({"DNS"}, "DNS", "General information " * 40 + "DNS")
        self.assertEqual(result["matched"], 1)
        self.assertIsNone(result["score"])

    def test_skill_noise_and_repeated_terms(self):
        self.assertEqual(job_terms("SQL required. No AWS needed. DNS not required. SQL. Equal opportunity Python", []), {"SQL"})
        self.assertEqual(alignment({"SQL"}, "SQL SQL SQL")["score"], 100)
        self.assertEqual(alignment({"SQL"}, "No SQL experience")["score"], 0)

    def test_profile_priority_preserves_every_sentence(self):
        original = "I enjoy design. Skilled in DNS."
        self.assertEqual(focused_profile(original, {"DNS"})[0], "Skilled in DNS. I enjoy design.")
        self.assertIsNone(focused_profile(original, {"SQL"}))

    def test_literal_bullet_is_preserved(self):
        original = "Support M365"
        source = make_docx("• " + original)
        change = inspect_target(source, original, original + " users")
        self.assertEqual(change.state, "ready")
        output, _ = apply_targets(source, [change.target])
        self.assertEqual(inspect_target(output, "• Support M365 users", "Test").state, "ready")

    def test_professional_profile_uses_only_the_scoped_source(self):
        from app.studio_terms import profile_evidence
        from app.v1_compat import parse_sections
        for heading, expected in [("Experience", "Work experience"), ("Projects & Labs", "Project work")]:
            section = parse_sections(heading + "\nConfigured DNS records.")
            self.assertEqual(profile_evidence(section, {"DNS"})[0], expected)
        for line in ["Configured DNS in a lab.", "Studied DNS.", "Managed simulated DNS."]:
            self.assertIsNone(profile_evidence(parse_sections("Experience\n" + line), {"DNS"}))

    def test_filtered_requirements_ignore_equal_opportunity_statement(self):
        from app.job_analysis import _criteria
        result = _criteria("Requirements\n- Must administer DNS records.\n- Must read our equal employment opportunity statement.")
        self.assertTrue(result)
        self.assertFalse(any("opportunity" in str(row).lower() for row in result))

    def test_newly_confirmed_terms_cannot_be_replaced_with_arbitrary_claims(self):
        row = self.start("Profile", "I support M365 users.")["suggestions"][0]
        response = self.client.patch("/api/jobs/1/draft/suggestions/" + row["id"],
                                     json={"action_state":"accepted", "edited_text":"Unverified expertise"})
        self.assertEqual(response.status_code, 409)
        self.assertFalse(self.client.get("/api/jobs/1/draft").json()["download_available"])

    def test_no_cross_product_match(self):
        self.assertEqual(alignment({"Azure"}, "Azure Active Directory")["score"], 0)
        self.assertEqual(alignment({"Azure"}, "Azure AD")["score"], 0)
