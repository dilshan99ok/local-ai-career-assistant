from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import gc
from unittest.mock import Mock, patch
from app import checklist_provider
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.job_analysis import analyse_job_description
from app.job_intake import JobIntakeRepository, clean_company, clean_location, extract_job_details
from app.job_details import detect_field
from app.migrations import ensure_v2_schema
from app.main import create_app


class StructuredChecklistTests(unittest.TestCase):
    def test_synthetic_header_shape_extracts_title_location_and_at_company(self):
        text = "Senior Widget Engineer , Platform Team, Sydney\nSydney, NSW, AUS\nFull time\nPosted Mar 3, 2026\nID: 12345\nDescription\nAt Northwind, career progression is part of our culture. Northwind supports growth."
        result = extract_job_details(text)
        self.assertEqual((result["title"], result["location"], result["company"], result["company_source"]), ("Senior Widget Engineer", "Sydney, NSW", "Northwind", "at"))

    def test_synthetic_labelled_company_wins_over_at_evidence(self):
        result = extract_job_details("Widget Engineer\nCompany: Acme\nAt Other, build useful tools. Other supports teams.")
        self.assertEqual((result["company"], result["company_source"]), ("Acme", "label"))

    def test_synthetic_about_company_requires_repeated_whole_word(self):
        result = extract_job_details("Widget Engineer\nAbout Acme Pty Ltd\nAcme Pty Ltd builds products. Acme Pty Ltd supports users.")
        self.assertEqual((result["company"], result["company_source"]), ("Acme Pty Ltd", "about"))

    def test_synthetic_single_company_mention_is_rejected(self):
        self.assertEqual(extract_job_details("Widget Engineer\nAt Acme, build useful tools.")["company"], "")

    def test_synthetic_stop_word_and_city_company_candidates_are_rejected(self):
        self.assertEqual(extract_job_details("Widget Engineer\nAt Team, build useful tools. Team supports teams.")["company"], "")
        self.assertEqual(extract_job_details("Widget Engineer\nAt Sydney, build useful tools. Sydney supports teams.")["company"], "")

    def test_synthetic_missing_company_evidence_stays_empty(self):
        self.assertEqual(extract_job_details("Widget Engineer\nBuild useful tools for customers.")["company_source"], "none")

    def test_synthetic_title_ending_in_full_stop_is_not_used(self):
        self.assertEqual(extract_job_details("Widget Engineer.\nBuild useful tools for customers.")["title"], "")

    def test_synthetic_long_title_with_commas_and_brackets_is_accepted(self):
        title = "Senior Widget Engineer, Platform (Core Services)"
        self.assertEqual(extract_job_details(title + "\nBuild useful tools for customers.")["title"], title)

    def test_synthetic_trailing_location_is_removed_from_title(self):
        self.assertEqual(extract_job_details("Senior Widget Engineer, Sydney, NSW, AUS\nBuild useful tools.")["title"], "Senior Widget Engineer")

    def test_synthetic_metadata_lines_are_ignored_for_title_and_arrangement(self):
        result = extract_job_details("Widget Engineer\nFull time\nPosted Mar 3, 2026\nID: 12345\nBuild useful tools.")
        self.assertEqual(result["title"], "Widget Engineer")
        self.assertEqual(result["work_mode"], "")

    def test_import_keeps_raw_location_separate_from_clean_location(self):
        result = extract_job_details('<script type="application/ld+json">{"@type":"JobPosting","title":"Application Support Engineer","hiringOrganization":{"name":"Example employer"},"jobLocation":{"address":{"addressLocality":"Melbourne, Victoria, Australia 99 applicants"}},"description":"Support systems and users."}</script>')
        self.assertEqual(result["raw_location"], "Melbourne, Victoria, Australia 99 applicants")
        self.assertEqual(result["location"], "Melbourne, Victoria, Australia")

    def test_import_placeholder_company_is_empty_for_review_hint(self):
        for company in ("Our Client", "Confidential", "A leading company"):
            result = extract_job_details(f"Support Engineer\nCompany: {company}\nLocation: Melbourne")
            self.assertEqual(result["company"], "")

    def test_hiring_sentence_metadata_without_model_call(self):
        with patch("httpx.post") as post:
            result = extract_job_details("About Northwind\nWe’re looking for an IT Support Engineer. Northwind supports our team and Northwind values clear service.")
        self.assertEqual(result["title"], "IT Support Engineer")
        self.assertEqual(result["company"], "Northwind")
        self.assertEqual(result["location"], "")
        self.assertFalse(result["diagnostics"]["model_request"])
        post.assert_not_called()
        unknown = extract_job_details("About Us\nRequirements:\nExperience with restoration.")
        self.assertEqual(unknown["title"], "")
        self.assertEqual(unknown["company"], "")

    def test_state_changes_and_prior_analysis_survive_reload(self):
        from app.job_analysis import JobAnalysisRepository
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / "fixture.db"
            database(db, "Qualifications:\nExposure to ceramics highly regarded")
            ensure_v2_schema(db)
            repo = JobAnalysisRepository(db)
            first = repo.analyse(1)
            repo.update_details(1, {"state_territory": "Victoria"})
            self.assertEqual(repo.details_overrides(1)["state_territory"], "VIC")
            repo.update_details(1, {"state_territory": "Legacy region"})
            repo.update_details(1, {"company": "Updated example"})
            self.assertEqual(JobAnalysisRepository(db).details_overrides(1)["state_territory"], "Legacy region")
            repo.analyse(1)
            with sqlite3.connect(db) as connection:
                archived = connection.execute("SELECT analysis_json FROM v2_job_analysis_history WHERE job_id=1").fetchone()
                self.assertEqual(json.loads(archived[0])["checklist_version"], first.checklist_version)
            connection.close()
            gc.collect()

    def test_local_grouping_and_section_priority(self):
        result = analyse_job_description("Preferred qualifications:\nExperience with conservation\nConservation experience\nMandatory qualifications:\nAround 2 years of studio work or equivalent\nBenefits:\nExperience monthly team lunches")
        preferred, required = result.criteria
        self.assertEqual(preferred.strength, "preferred")
        self.assertEqual(len(preferred.passages), 2)
        self.assertEqual(required.strength, "required")
        self.assertIn("or equivalent", required.summary)
        self.assertIn("Around 2 years", required.summary)

    def test_linkedin_top_card_and_unscoped_recommendations(self):
        url = "https://www.linkedin.com/jobs/view/987"
        result = extract_job_details('<h1 class="top-card-layout__title">Glazier</h1><a class="topcard__org-name-link">Example Guild</a><span class="topcard__flavor--bullet">Perth, WA</span><div class="description__text">Requirements:<br>Experience with conservation and restoration.</div><aside>Jobs for you</aside>', url)
        self.assertEqual((result["title"], result["company"], result["location"]), ("Glazier", "Example Guild", "Perth, WA"))
        self.assertEqual(result["description_quality"], "clean")
        self.assertEqual(extract_job_details("<p>Requirements for many jobs at our partners</p><h2>Jobs for you</h2>", url)["description_quality"], "needs_review")

    def test_synthetic_clean_location_removes_linkedin_noise(self):
        self.assertEqual(clean_location("Melbourne, Victoria, Australia 99 applicants"), "Melbourne, Victoria, Australia")
        self.assertEqual(clean_location("Sydney NSW · 2 days ago · 45 applicants"), "Sydney NSW")
        self.assertEqual(clean_location("Bangholme, Australia, Oceania"), "Bangholme, Australia")

    def test_synthetic_clean_location_preserves_clean_and_empty_values(self):
        self.assertEqual(clean_location("Richmond, Victoria"), "Richmond, Victoria")
        self.assertEqual(clean_location(""), "")
        self.assertEqual(clean_location("Reposted"), "Reposted")

    def test_synthetic_placeholder_companies_are_empty(self):
        for value in ("Our Client", "Client", "Confidential", "Leading company", "A leading employer", "Hiring company", "Employer"):
            self.assertEqual(clean_company(value), "")
        self.assertEqual(clean_company("Example Health"), "Example Health")

    def test_synthetic_pasted_title_and_location_guesses_are_bounded(self):
        result = extract_job_details("Service Desk Analyst\nLocation: Brisbane, QLD\nSupport users and resolve incidents.")
        self.assertEqual(result["title"], "Service Desk Analyst")
        self.assertEqual(result["location"], "Brisbane, QLD")
        too_long = extract_job_details("This is a sentence that is deliberately longer than twelve words and should not become a title because it exceeds the safe limit.\nSupport users and resolve incidents.")
        self.assertEqual(too_long["title"], "")

    def test_synthetic_html_blocks_and_lists_keep_boundaries(self):
        result = extract_job_details("<h1>Example role</h1><div>First block</div><div>Second block</div><ul><li>One</li><li>Two</li></ul><p>Enough requirements for a synthetic posting.</p>")
        self.assertIn("First block\nSecond block", result["raw_description"])
        self.assertIn("- One", result["raw_description"])
        self.assertIn("- Two", result["raw_description"])

    def test_synthetic_workplace_type_tag_is_arrangement_evidence(self):
        result = extract_job_details("<h1>Example role</h1><div>Workplace type: Hybrid</div><p>Support users and resolve incidents for the business.</p>")
        self.assertEqual(result["work_mode"], "Hybrid")
        self.assertEqual(result["work_mode_source"], "auto")
        self.assertEqual(result["work_mode_evidence"], "workplace type tag")

    def response(self, criteria):
        response = Mock()
        response.json.return_value = {"status": "completed", "model": "fixture-model", "id": "fixture",
            "output": [{"content": [{"type": "output_text", "text": json.dumps({"criteria": criteria})}]}]}
        return response

    @patch.dict("os.environ", {"OPENAI_API_KEY": "fixture", "AIJA_V2_CHECKLIST_MODEL":"gpt-6-luna"})
    @patch("app.checklist_provider.httpx.post")
    def test_grouped_sources_and_invalid_references(self, post):
        from app import ai_usage
        from app.ai_settings import StudioSettings
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        token = ai_usage.current.set(StudioSettings(Path(tmp.name) / "studio.dpapi"))
        self.addCleanup(ai_usage.current.reset, token)
        jd = "Around 2 years glazing or equivalent.\nRepair one of lead or copper joints."
        group = {"title": "Glazing and joint repair", "details": jd.splitlines(), "priority": "expected",
                 "basis": "Stated experience", "lines": [1, 2]}
        post.return_value = self.response([group])
        criteria, provenance = checklist_provider.extract(jd, "gpt-6-luna")
        self.assertEqual(criteria[0].passages, jd.splitlines())
        self.assertEqual(provenance["model"], "fixture-model")
        for invalid in ([dict(group, lines=[3])], [{}], [group, group]):
            post.return_value = self.response(invalid)
            with self.assertRaises(ValueError):
                checklist_provider.extract(jd, "gpt-6-luna")


def database(path: Path, description: str) -> None:
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT,
            created_at TEXT, analyzed_at TEXT, raw_description TEXT, source_url TEXT, work_mode TEXT
        );
        CREATE TABLE applications (id INTEGER PRIMARY KEY, job_id INTEGER, current_status TEXT);
    """)
    connection.execute(
        "INSERT INTO jobs VALUES (1, 'Role', 'Employer', 'Original location', '2026-01-01', '2026-01-01', ?, 'https://example.test/job', 'Hybrid')",
        (description,),
    )
    connection.commit()
    connection.close()


class JobAnalysisTests(unittest.TestCase):
    def test_company_label_rule_reports_source(self):
        result = extract_job_details("Widget Engineer\nCompany: Northwind\nBuild useful tools for customers.")
        self.assertEqual((result["company"], result["company_source"]), ("Northwind", "label"))

    def test_company_about_rule_requires_repeated_name(self):
        result = extract_job_details("Widget Engineer\nAbout Northwind\nNorthwind supports teams. Northwind builds tools.")
        self.assertEqual((result["company"], result["company_source"]), ("Northwind", "about"))

    def test_company_at_and_join_rules_reject_location_and_generic_words(self):
        self.assertEqual(extract_job_details("Widget Engineer\nAt Northwind, build useful tools. Northwind supports teams.")["company_source"], "at")
        self.assertEqual(extract_job_details("Widget Engineer\nJoin Northwind, build useful tools. Northwind supports teams.")["company_source"], "at")
        self.assertEqual(extract_job_details("Widget Engineer\nAt Melbourne, build useful tools. Melbourne supports teams.")["company"], "")

    def test_header_sources_are_returned_for_title_and_location(self):
        result = extract_job_details("Platform Technician\nMelbourne, VIC, AUS\nBuild useful tools for customers.")
        self.assertEqual((result["title_source"], result["location_source"]), ("header", "header"))

    def test_infrastructure_title_keywords_are_general(self):
        self.assertEqual(detect_field("Data Center Operations Technician", "", model_requester=lambda *_: None).value, "Infrastructure and Systems")
        self.assertEqual(detect_field("Network Operations Technician", "", model_requester=lambda *_: None).value, "Networking")

    def test_infrastructure_description_needs_distinct_keywords_and_beats_networking(self):
        result = detect_field("Operations Technician", "server virtualization hypervisor storage backup rack network", model_requester=lambda *_: None)
        self.assertEqual(result.value, "Infrastructure and Systems")
        self.assertIsNone(detect_field("Operations Technician", "server network", model_requester=lambda *_: None).value)
    def test_html_extraction_stops_before_recommended_jobs_and_skips_page_chrome(self) -> None:
        html = """
        <html><header>Home | Sign in</header><nav>Jobs for you</nav>
        <main><h1>Network Engineer</h1><p>Acme Health</p>
        <section class='job-description'><h2>About the role</h2>
        <p>Support secure network services across hospitals and remote sites.</p>
        <h2>Requirements</h2><p>Experience with routing and incident response.</p></section>
        <section><h2>Jobs for you</h2><p>Unrelated Retail Assistant vacancy</p></section>
        <footer>Cookie settings Privacy policy</footer></main></html>
        """
        result = extract_job_details(html, "https://jobs.example.test/network")
        self.assertEqual(result["description_quality"], "clean")
        self.assertIn("Support secure network services", result["raw_description"])
        self.assertNotIn("Retail Assistant", result["raw_description"])
        self.assertNotIn("Cookie settings", result["raw_description"])

    def test_structured_description_keeps_about_us_and_multiple_locations(self) -> None:
        html = """
        <script type='application/ld+json'>{"@type":"JobPosting","title":"Archivist",
        "hiringOrganization":{"name":"Museum"},
        "jobLocation":[{"address":{"addressLocality":"Sydney","addressRegion":"NSW","addressCountry":"AU"}},
        {"address":{"addressLocality":"Canberra","addressRegion":"ACT","addressCountry":"AU"}}],
        "description":"<h2>About Us</h2><p>We preserve public history.</p><h2>Requirements</h2><p>Careful cataloguing is required.</p>"}</script>
        """
        result = extract_job_details(html)
        self.assertIn("Sydney, NSW, AU; Canberra, ACT, AU", result["location"])
        self.assertIn("We preserve public history.", result["raw_description"])
        self.assertEqual(result["description_quality"], "clean")

    def test_ambiguous_posting_boundary_is_flagged_and_raw_text_is_preserved(self) -> None:
        html = """
        <main><h1>Service Analyst</h1><p>About the role</p>
        <p>Support business systems and resolve incidents for internal users.</p>
        <p>Explore more opportunities across our network and partner listings.</p>
        <p>Network Specialist - another vacancy</p></main>
        """
        result = extract_job_details(html)
        self.assertEqual(result["description_quality"], "needs_review")
        self.assertIn("Network Specialist", result["raw_description"])

    def test_legacy_description_is_unchanged_until_explicit_correction_acceptance(self) -> None:
        description = "Network Engineer\nAbout the role\nSupport network services.\nJobs for you\nUnrelated vacancy"
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / "development.db"
            database(db, description)
            ensure_v2_schema(db)
            repository = JobIntakeRepository(db)
            correction = repository.description_correction(1)
            self.assertIsNotNone(correction)
            connection = sqlite3.connect(db)
            try:
                self.assertEqual(connection.execute("SELECT raw_description FROM jobs WHERE id=1").fetchone()[0], description)
            finally:
                connection.close()
            accepted = repository.accept_description_correction(1)
            self.assertTrue(accepted.accepted)
            connection = sqlite3.connect(db)
            try:
                self.assertNotEqual(connection.execute("SELECT raw_description FROM jobs WHERE id=1").fetchone()[0], description)
            finally:
                connection.close()
            del repository
            gc.collect()
    def test_role_independent_analysis_distinguishes_strength_location_and_rights(self) -> None:
        result = analyse_job_description(
            "Cloud platform engineer\n"
            "Locations: Sydney, NSW or Melbourne, VIC, Australia\n"
            "Hybrid\n"
            "Requirements:\n"
            "- Must operate cloud infrastructure\n"
            "- Experience with observability tools\n"
            "- Terraform preferred\n"
            "Applicants must be Australian citizens or permanent residents and have full work rights."
        )
        self.assertEqual([item.strength for item in result.criteria], ["required", "expected", "preferred"])
        self.assertEqual([item.state_territory for item in result.locations], ["NSW", "VIC"])
        regression = analyse_job_description("Requirements:\nStrong hands-on experience with glazing\nExposure to stained glass highly regarded\nWhat you’ll be doing\nRestoring windows")
        self.assertEqual([c.strength for c in regression.criteria], ["expected", "preferred"])
        self.assertEqual(regression.criteria[1].summary, "Exposure to stained glass.")
        self.assertTrue(all(c.summary for c in regression.criteria))
        self.assertEqual(result.work_arrangement, "Hybrid")
        categories = {item.category for item in result.work_rights}
        self.assertIn("citizenship_or_permanent_residency", categories)
        self.assertIn("general_work_rights", categories)
        required = next(item for item in result.criteria if item.strength == "required")
        self.assertIsNotNone(required.summary)
        self.assertNotEqual(required.summary, required.source_quote)

    def test_absent_and_ambiguous_rights_are_not_guessed(self) -> None:
        self.assertEqual(analyse_job_description("Museum collections officer\nLocation: Hobart, TAS").work_rights[0].category, "no_requirement_stated")
        result = analyse_job_description("Systems analyst\nCandidates should ideally have Australian work rights.")
        self.assertEqual(result.work_rights[0].status, "preferred")
        self.assertEqual(result.work_rights[0].category, "general_work_rights")

    def test_common_requirement_lead_ins_get_concise_role_independent_summaries(self) -> None:
        result = analyse_job_description(
            "Systems administrator\nRequirements:\n"
            "- Experience supporting cloud infrastructure and production services\n"
            "- Knowledge of identity, endpoint and access management practices\n"
            "- Familiarity with incident response workflows"
        )
        self.assertEqual([item.summary_state for item in result.criteria], ["ready", "ready", "ready"])
        for item in result.criteria:
            self.assertIsNotNone(item.summary)
            self.assertLess(len(item.summary or ""), len(item.source_quote))

    def test_analysis_and_detail_corrections_persist_after_reload(self) -> None:
        description = "Support analyst\nLocation: Brisbane, QLD\nRequirements:\n- Must support users"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            db = root / "development.db"
            live = root / "live.db"
            live.touch()
            database(db, description)
            settings = Settings(db, live, ("http://localhost:5173",))
            with TestClient(create_app(settings)) as client:
                self.assertEqual(client.get("/api/jobs/1/analysis").json()["state"], "not_assessed")
                analysed = client.post("/api/jobs/1/analysis")
                self.assertEqual(analysed.status_code, 200)
                self.assertEqual(analysed.json()["criteria"][0]["strength"], "required")
                corrected = client.patch("/api/jobs/1", json={"location": "Adelaide, SA"})
                self.assertEqual(corrected.json()["location"], "Adelaide, SA")
                changed = analysed.json()["criteria"][0]
                changed["strength"] = "preferred"
                saved = client.patch("/api/jobs/1/analysis", json={"criteria": [changed]})
                self.assertTrue(saved.json()["user_confirmed"])
                reloaded = client.get("/api/jobs/1/analysis").json()
                self.assertEqual(reloaded["criteria"][0]["strength"], "preferred")
                self.assertEqual(client.get("/api/jobs/1").json()["location"], "Adelaide, SA")
                refreshed = client.post("/api/jobs/1/analysis")
                self.assertEqual(refreshed.json()["criteria"][0]["strength"], "preferred")
                self.assertEqual(refreshed.json()["criteria"][0]["summary_state"], "ready")

    def test_legacy_analysis_get_is_non_mutating_and_reanalysis_refreshes_summary(self) -> None:
        description = "Analyst\nRequirements:\n- Must coordinate incident response and service restoration across multiple teams."
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / "development.db"
            live = Path(temporary) / "live.db"
            live.touch()
            database(db, description)
            ensure_v2_schema(db)
            old = {
                "job_id": 1, "state": "ready", "source_hash": "old", "criteria": [{
                    "id": "jd-1", "text": "Must coordinate incident response and service restoration across multiple teams.",
                    "strength": "required", "source_quote": "Must coordinate incident response and service restoration across multiple teams.",
                }], "locations": [], "work_arrangement": "Unclear", "work_rights": [],
                "user_confirmed": True, "analysed_at": "2026-01-01T00:00:00+00:00",
            }
            connection = sqlite3.connect(db)
            connection.execute(
                "INSERT INTO v2_job_analysis(job_id, source_hash, analysis_json, detail_overrides_json, analysis_overrides_json, created_at, updated_at) VALUES (1, 'old', ?, '{}', ?, '2026-01-01', '2026-01-01')",
                (json.dumps(old), json.dumps({"criteria": old["criteria"]})),
            )
            connection.commit()
            connection.close()
            settings = Settings(db, live, ("http://localhost:5173",))
            with TestClient(create_app(settings)) as client:
                legacy = client.get("/api/jobs/1/analysis").json()
                self.assertTrue(legacy["summary_refresh_required"])
                self.assertEqual(legacy["criteria"][0]["summary_state"], "review")
                self.assertEqual(legacy["criteria"][0]["source_match"], "matched")
                check = sqlite3.connect(db)
                try:
                    self.assertEqual(check.execute("SELECT analysis_json FROM v2_job_analysis WHERE job_id=1").fetchone()[0], json.dumps(old))
                finally:
                    check.close()
                refreshed = client.post("/api/jobs/1/analysis").json()
                self.assertFalse(refreshed["summary_refresh_required"])
                self.assertLess(len(refreshed["criteria"][0]["summary"]), len(refreshed["criteria"][0]["source_quote"]))

    def test_source_mismatch_is_marked_for_review(self) -> None:
        description = "Analyst\nRequirements:\n- Experience with records management."
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / "development.db"
            database(db, description)
            ensure_v2_schema(db)
            record = analyse_job_description(description, 1).model_dump()
            record["criteria"][0]["source_quote"] = "Experience with an unrelated system."
            connection = sqlite3.connect(db)
            connection.execute(
                "INSERT INTO v2_job_analysis(job_id, source_hash, analysis_json, detail_overrides_json, analysis_overrides_json, created_at, updated_at) VALUES (1, 'old', ?, '{}', '{}', '2026-01-01', '2026-01-01')",
                (json.dumps(record),),
            )
            connection.commit()
            connection.close()
            live = Path(temporary) / "live.db"
            live.touch()
            settings = Settings(db, live, ("http://localhost:5173",))
            with TestClient(create_app(settings)) as client:
                result = client.get("/api/jobs/1/analysis").json()
                self.assertEqual(result["criteria"][0]["source_match"], "review")
                self.assertTrue(result["summary_refresh_required"])


if __name__ == "__main__":
    unittest.main()
