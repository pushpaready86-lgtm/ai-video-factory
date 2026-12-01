"""HTTP layer tests. Need fastapi + httpx installed; skipped otherwise (they could NOT be run in the sandbox that wrote them)."""
import sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from fastapi.testclient import TestClient
    from app.main import create_app
    HAVE = True
except ImportError:
    HAVE = False
from app.config import Settings

H = {"Authorization": "Bearer testkey"}


@unittest.skipUnless(HAVE, "fastapi/httpx not installed")
class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(Settings(data_dir=Path(self.tmp.name), api_key="testkey", provider="mock"), start_background=False)
        self.c = TestClient(self.app)
    def tearDown(self): self.tmp.cleanup()
    def run_jobs(self):
        while self.app.state.worker.run_once(): pass

    def test_health_open_and_auth_required_elsewhere(self):
        r = self.c.get("/health"); self.assertEqual(r.status_code, 200); self.assertTrue(r.json()["provider_is_mock"])
        self.assertNotIn("testkey", r.text)
        self.assertEqual(self.c.get("/styles").status_code, 401)
        self.assertEqual(self.c.get("/styles", headers={"Authorization": "Bearer wrong"}).status_code, 401)
        self.assertEqual(self.c.get("/styles", headers={"Authorization": "testkey"}).status_code, 401)

    def test_refuses_to_start_without_key(self):
        with self.assertRaises(RuntimeError): create_app(Settings(data_dir=Path(self.tmp.name) / "x"), start_background=False)

    def test_styles_and_formats(self):
        s = self.c.get("/styles", headers=H).json(); self.assertEqual(len(s), 18)
        self.assertEqual(self.c.get("/styles/anime", headers=H).status_code, 200)
        self.assertEqual(self.c.get("/styles/nope", headers=H).status_code, 404)
        self.assertIn("youtube_shorts", self.c.get("/formats", headers=H).json())

    def test_script_flow_edit_and_validation(self):
        body = {"topic": "Moon landing", "style_id": "whiteboard", "format_preset": "youtube_shorts", "language": "en"}
        r = self.c.post("/scripts/generate", json=body, headers=H); self.assertEqual(r.status_code, 202)
        self.run_jobs(); job = self.c.get(f"/jobs/{r.json()['job_id']}", headers=H).json(); self.assertEqual(job["status"], "succeeded")
        sid = job["result"]["script_id"]; sc = self.c.get(f"/scripts/{sid}", headers=H).json()
        self.assertTrue(sc["is_mock"]); self.assertEqual(sc["style_id"], "whiteboard"); self.assertIn("MOCK", sc["body"]["title"])
        up = self.c.put(f"/scripts/{sid}", json={"title": "My title"}, headers=H).json(); self.assertTrue(up["edited"]); self.assertEqual(up["title"], "My title")
        self.assertEqual(len(self.c.get("/scripts", headers=H).json()), 1)
        self.assertEqual(self.c.post("/scripts/generate", json={**body, "style_id": "nope"}, headers=H).status_code, 422)
        self.assertEqual(self.c.post("/scripts/generate", json={"style_id": "anime"}, headers=H).status_code, 422)
        self.assertEqual(self.c.post("/scripts/generate", json={**body, "duration_sec": 9999}, headers=H).status_code, 422)

    def test_jobs_cancel_retry_pause_logs_stats(self):
        j = self.c.post("/trends/refresh", json={}, headers=H).json()["job_id"]
        self.assertEqual(self.c.post(f"/jobs/{j}/cancel", headers=H).json()["status"], "cancelled")
        self.assertEqual(self.c.post(f"/jobs/{j}/retry", headers=H).json()["status"], "queued")
        self.assertEqual(self.c.post(f"/jobs/{j}/retry", headers=H).status_code, 409)
        self.assertEqual(self.c.post("/jobs/999/cancel", headers=H).status_code, 404)
        self.c.post("/queue/pause", headers=H); self.assertFalse(self.app.state.worker.run_once()); self.c.post("/queue/resume", headers=H)
        st = self.c.get("/stats", headers=H).json(); self.assertFalse(st["agents"]["video_creator"]); self.assertIn("failed_jobs", st)
        self.assertIsInstance(self.c.get("/logs", headers=H).json(), list)

    def test_pipeline_reports_unimplemented_stages(self):
        r = self.c.post("/pipeline/run", json={"topic": "x", "style_id": "slideshow"}, headers=H).json()
        self.assertIn("video_creation", r["not_implemented_stages"]); self.run_jobs()
        self.assertEqual(self.c.get(f"/jobs/{r['job_id']}", headers=H).json()["status"], "failed")

    def test_schedule(self):
        ok = self.c.post("/schedule", json={"video_ref": "v1", "platform": "youtube", "publish_at": "2099-01-01T18:00:00+05:30"}, headers=H)
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(self.c.post("/schedule", json={"video_ref": "v1", "platform": "youtube", "publish_at": "2099-01-02T18:00:00+05:30"}, headers=H).status_code, 422)
        self.assertEqual(self.c.post("/schedule", json={"video_ref": "v2", "platform": "youtube", "publish_at": "2099-01-01T18:00:00"}, headers=H).status_code, 422)
        self.assertEqual(self.c.post("/schedule", json={"video_ref": "v3", "platform": "tiktok", "publish_at": "2099-01-01T18:00:00+00:00"}, headers=H).status_code, 422)
        self.assertEqual(len(self.c.get("/schedule/slots?platform=youtube&count=3&times=09:00,18:00", headers=H).json()["slots"]), 3)

    def test_characters(self):
        r = self.c.post("/characters", json={"name": "Raju", "description": "boy with glasses", "outfit": "red kurta", "seed": 7}, headers=H)
        self.assertEqual(r.status_code, 201); self.assertEqual(self.c.get("/characters", headers=H).json()[0]["id"], "raju")


if __name__ == "__main__":
    unittest.main(verbosity=2)
