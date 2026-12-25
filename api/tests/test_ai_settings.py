from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from tests.test_api import build_database

URL = "/api/ai-settings"
DATA = {"key": "synthetic-credential-only", "model": "gpt-6.2-sol"}


@patch.dict("os.environ", {"OPENAI_API_KEY": "", "AIJA_V2_STUDIO_MODEL": ""})
class SettingsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.db"
        build_database(self.db)

    def client(self):
        return TestClient(create_app(Settings(self.db, self.db.parent / "excluded.db")),
                          base_url="http://127.0.0.1:8765", headers={"X-Studio-Settings": "1"})

    def test_windows_encryption_restart_model_change_and_removal(self):
        with self.client() as c:
            response = c.post(URL + "/save", json=DATA)
            self.assertEqual(response.status_code, 200)
            self.assertFalse(DATA["key"] in response.text)
            self.assertFalse(DATA["key"].encode() in self.db.with_name("studio.dpapi").read_bytes())
        with self.client() as c:
            state = c.get(URL)
            self.assertTrue(state.json()["enabled"])
            self.assertFalse(DATA["key"] in state.text)
            self.assertEqual(state.headers["cache-control"], "no-store")
            c.post(URL + "/save", json={"model": "gpt-6-luna"})
            self.assertTrue(c.app.state.tailoring.studio_settings.active() == (DATA["key"], "gpt-6-luna"))
            self.assertFalse(c.post(URL + "/remove", json={}).json()["has_key"])

    @patch("app.ai_settings.httpx.post")
    def test_test_only_checks_selected_model_without_saving(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"status":"completed","output":[{"content":[
            {"type":"output_text", "text":'{"ok":true}'}]}]}
        with self.client() as c:
            self.assertTrue(c.post(URL + "/test", json=DATA).json()["ok"])
            payload = post.call_args.kwargs["json"]
            self.assertEqual(payload["model"], DATA["model"])
            self.assertFalse(payload["store"])
            self.assertFalse(c.get(URL).json()["has_key"])

    @patch("app.ai_settings.httpx.post")
    def test_provider_failure_and_invalid_input_do_not_echo_secret(self, post):
        post.return_value.status_code = 401
        post.return_value.text = DATA["key"]
        with self.client() as c:
            for payload in (DATA, dict(DATA, model="unknown")):
                result = c.post(URL + "/test", json=payload)
                self.assertEqual(result.status_code, 400)
                self.assertFalse(DATA["key"] in result.text)

    def test_reject_cross_origin_and_rebound_host(self):
        with self.client() as c:
            for headers in ({"Origin":"https://example.invalid"}, {"Host":"example.invalid"}, {"X-Studio-Settings":""}):
                self.assertEqual(c.post(URL + "/save", headers=headers, json=DATA).status_code, 403)

    @patch("app.ai_settings.httpx.post")
    def test_zero_budget_survives_restart_and_blocks_probe(self, post):
        with self.client() as c:
            self.assertEqual(c.post(URL+"/budget",json={"cents":0}).status_code,200)
            for invalid in [-1, True, 1.2]:
                self.assertEqual(c.post(URL+"/budget", json={"cents":invalid}).status_code,400)
        with self.client() as c:
            self.assertEqual(c.post(URL+"/test",json=DATA).status_code,409)
            post.assert_not_called()

    @patch("app.ai_settings.httpx.post")
    def test_cached_usage_persists_and_month_rolls_over(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"status":"completed", "usage":{"input_tokens":1000,
            "input_tokens_details":{"cached_tokens":200}, "output_tokens":100},
            "output":[{"content":[{"type":"output_text","text":'{"ok":true}'}]}]}
        with patch("app.ai_usage.month",return_value="2026-01"), self.client() as c:
            self.assertEqual(c.post(URL+"/test",json=DATA).status_code,200)
        with self.client() as c:
            with patch("app.ai_usage.month",return_value="2026-01"):
                row = c.get(URL).json()["usage"]["rows"][0]
                self.assertAlmostEqual(row["cost"], 0.00262)
                self.assertEqual(row["held"], 0)
            with patch("app.ai_usage.month",return_value="2026-02"):
                self.assertEqual(c.get(URL).json()["usage"]["rows"], [])

    def test_model_routing_survives_restart(self):
        routes = {"analysis":"gpt-6-luna","field":"","research":"gpt-6.2-sol"}
        with self.client() as c:
            self.assertEqual(c.post(URL+"/save", json=dict(DATA,routes=routes)).json()["routes"],routes)
        with self.client() as c:
            store = c.app.state.studio_settings
            self.assertEqual(store.for_task("analysis")[1], "gpt-6-luna")
            self.assertEqual(store.for_task("research")[1], "gpt-6.2-sol")
            self.assertFalse(store.for_task("field")[1])
            self.assertEqual(store.active()[1], DATA["model"])

    @patch("app.ai_settings.httpx.post")
    def test_timeout_keeps_reservation_and_blocks_repeat(self,post):
        import httpx
        post.side_effect = httpx.ReadTimeout("timeout")
        with self.client() as c:
            c.post(URL+"/budget",json={"cents":1})
            self.assertEqual(c.post(URL+"/test",json=DATA).status_code,502)
            self.assertEqual(c.get(URL).json()["usage"]["rows"][0]["held"],1)
            self.assertEqual(c.post(URL+"/test",json=DATA).status_code,409)
            self.assertEqual(post.call_count,1)

    @patch("app.ai_settings.httpx.post")
    def test_inflight_reservation_prevents_concurrent_overspend(self, post):
        from app import ai_usage
        from unittest.mock import Mock
        with self.client() as c:
            store = c.app.state.studio_settings
            ai_usage.set_limit(store,1)
            token = ai_usage.current.set(store)
            self.addCleanup(ai_usage.current.reset, token)
            def send(*args, **kwargs):
                with self.assertRaises(ai_usage.BudgetError):
                    ai_usage.post("profile", "mock",json={"model":DATA["model"]})
                return Mock(status_code=401)
            post.side_effect = send
            ai_usage.post("profile","mock",json={"model":DATA["model"]})
            self.assertEqual(post.call_count,1)
            self.assertEqual(ai_usage.summary(store)["rows"][0]["cost"],0)

    def test_corrupt_settings_fail_closed_and_can_be_removed(self):
        self.db.with_name("studio.dpapi").write_bytes(b"invalid")
        with self.client() as c:
            self.assertEqual(c.get(URL).status_code, 503)
            self.assertFalse(any(c.app.state.studio_settings.active()))
            self.assertEqual(c.post(URL + "/remove", json={}).status_code, 200)
