import http.server, json, sys, tempfile, threading, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import agent1
from app.config import Settings, load_dotenv
from app.db import Database
from app.errors import *
from app.handlers import make_handlers
from app.jobs import JobQueue, Worker, backoff
from app.providers import GeminiProvider, MockProvider, NoProvider, OllamaProvider, get_provider
from app.scheduler import add_schedule, autopilot_tick, next_slots, scheduler_tick
from app.styles import StyleContext

DAY = 86400
T0 = 1_800_000_000.0     # fixed fake "now"


class Clock:
    def __init__(self, t=T0): self.t = t
    def __call__(self): return self.t


def fresh(tmp, clock=None):
    db = Database(Path(tmp) / "t.sqlite3"); db.init()
    return db, JobQueue(db, clock or Clock())


class DbTests(unittest.TestCase):
    def test_init_idempotent_and_settings(self):
        with tempfile.TemporaryDirectory() as d:
            db, _ = fresh(d); db.init()
            self.assertTrue(db.ping()); self.assertEqual(db.get_setting("schema_version"), "1")
            db.set_setting("k", "a"); db.set_setting("k", "b"); self.assertEqual(db.get_setting("k"), "b")

    def test_transaction_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            db, _ = fresh(d)
            with self.assertRaises(RuntimeError):
                with db.transaction():
                    db.execute("INSERT INTO settings VALUES('x','1')"); raise RuntimeError
            self.assertIsNone(db.get_setting("x"))


class QueueTests(unittest.TestCase):
    def test_claim_order_and_pause(self):
        with tempfile.TemporaryDirectory() as d:
            db, q = fresh(d)
            a, b = q.enqueue("t"), q.enqueue("t")
            q.set_paused(True); self.assertIsNone(q.claim_next())
            q.set_paused(False); self.assertEqual(q.claim_next()["id"], a); self.assertEqual(q.claim_next()["id"], b)
            self.assertIsNone(q.claim_next())

    def test_dedupe_blocks_duplicates_until_failed(self):
        with tempfile.TemporaryDirectory() as d:
            db, q = fresh(d)
            a = q.enqueue("publish", dedupe_key="k"); self.assertEqual(q.enqueue("publish", dedupe_key="k"), a)
            q.claim_next(); q.complete(a); self.assertEqual(q.enqueue("publish", dedupe_key="k"), a)   # succeeded still blocks
            b = q.enqueue("publish", dedupe_key="k2"); q.claim_next(); q.fail(b, "x", retryable=False)
            c = q.enqueue("publish", dedupe_key="k2"); self.assertNotEqual(b, c)                      # failed may be re-queued

    def test_retry_backoff_then_fail_no_infinite_loop(self):
        with tempfile.TemporaryDirectory() as d:
            clk = Clock(); db, q = fresh(d, clk); j = q.enqueue("t", max_attempts=3)
            for attempt in (1, 2):
                q.claim_next(); self.assertEqual(q.fail(j, "boom"), "queued")
                self.assertIsNone(q.claim_next())                       # waits for backoff
                clk.t += backoff(attempt) + 1
            q.claim_next(); self.assertEqual(q.fail(j, "boom"), "failed")
            self.assertEqual(q.get(j)["attempts"], 3); self.assertIsNone(q.claim_next())

    def test_cancel_queued_running_and_manual_retry(self):
        with tempfile.TemporaryDirectory() as d:
            db, q = fresh(d); a = q.enqueue("t"); self.assertEqual(q.cancel(a), "cancelled")
            b = q.enqueue("t"); q.claim_next(); self.assertEqual(q.cancel(b), "cancel_requested")
            self.assertEqual(q.fail(b, "x"), "cancelled")
            self.assertEqual(q.retry(a), "queued"); self.assertEqual(q.get(a)["attempts"], 0)
            with self.assertRaises(ValueError): q.retry(a)             # already queued
            with self.assertRaises(KeyError): q.cancel(999)

    def test_recover_stale(self):
        with tempfile.TemporaryDirectory() as d:
            db, q = fresh(d); q.enqueue("t"); q.claim_next()
            self.assertEqual(q.recover_stale(), 1); self.assertEqual(q.counts()["queued"], 1)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.clk = Clock()
        self.db, self.q = fresh(self.tmp.name, self.clk); self.s = Settings(data_dir=Path(self.tmp.name))
    def tearDown(self): self.tmp.cleanup()

    def worker(self, handlers): return Worker(self.db, self.q, self.s, handlers)

    def test_outcomes(self):
        def ok(job, ctx): return {"v": 1}
        def perm(job, ctx): raise PermanentError("nope")
        def temp(job, ctx): raise TemporaryError("later", retry_after=60)
        def bug(job, ctx): raise ZeroDivisionError("x")
        w = self.worker({"ok": ok, "perm": perm, "temp": temp, "bug": bug})
        ids = {k: self.q.enqueue(k) for k in ("ok", "perm", "temp", "bug", "nohandler")}
        while w.run_once(): pass
        st = {k: self.q.get(i) for k, i in ids.items()}
        self.assertEqual(st["ok"]["status"], "succeeded"); self.assertEqual(st["ok"]["result"], {"v": 1})
        self.assertEqual(st["perm"]["status"], "failed")
        self.assertEqual(st["temp"]["status"], "queued"); self.assertEqual(st["temp"]["run_after"], T0 + 60)
        self.assertEqual(st["bug"]["status"], "queued"); self.assertIn("ZeroDivisionError", st["bug"]["error"])
        self.assertEqual(st["nohandler"]["status"], "failed"); self.assertIn("no handler", st["nohandler"]["error"])
        self.assertGreaterEqual(len(self.db.query("SELECT * FROM logs")), 5)

    def test_cancel_during_run(self):
        def h(job, ctx):
            self.q.cancel(job["id"]); ctx.check_cancel(); return {}
        w = self.worker({"x": h}); j = self.q.enqueue("x"); w.run_once()
        self.assertEqual(self.q.get(j)["status"], "cancelled")

    def test_background_thread_processes(self):
        self.s.worker_poll_sec = 0.05
        w = self.worker({"x": lambda j, c: {"done": True}}); j = self.q.enqueue("x"); w.start()
        import time
        for _ in range(60):
            if self.q.get(j)["status"] == "succeeded": break
            time.sleep(0.05)
        w.stop(); self.assertEqual(self.q.get(j)["status"], "succeeded")


class FakeServer:
    """Local HTTP server standing in for Ollama / Gemini so adapter and error handling are really exercised."""
    def __init__(self, status, body):
        outer = self
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0)); outer.last = (self.path, dict(self.headers), json.loads(self.rfile.read(n)))
                self.send_response(status); self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(body).encode())
            def log_message(self, *a): pass
        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H); self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def close(self): self.srv.shutdown(); self.srv.server_close()


class ProviderTests(unittest.TestCase):
    def test_ollama_ok_and_request_shape(self):
        s = FakeServer(200, {"response": "hello"})
        try:
            self.assertEqual(OllamaProvider(s.url, "m").generate("p", system="s", json_mode=True), "hello")
            body = s.last[2]; self.assertEqual((body["model"], body["format"], body["stream"]), ("m", "json", False))
        finally: s.close()

    def test_ollama_missing_model_and_unreachable(self):
        s = FakeServer(404, {"error": "model not found"})
        try:
            with self.assertRaisesRegex(ProviderError, "ollama pull"): OllamaProvider(s.url, "zzz").generate("p")
        finally: s.close()
        with self.assertRaises(ProviderUnavailable): OllamaProvider("http://127.0.0.1:1", "m").generate("p", timeout=2)

    def test_gemini_ok_key_in_header_not_url(self):
        s = FakeServer(200, {"candidates": [{"content": {"parts": [{"text": "{\"a\":1}"}]}}]})
        try:
            g = GeminiProvider("SECRETKEY", "gm", base_url=s.url)
            self.assertEqual(g.generate("p", system="s", json_mode=True), '{"a":1}')
            path, headers, body = s.last; headers = {k.lower(): v for k, v in headers.items()}
            self.assertNotIn("SECRETKEY", path); self.assertEqual(headers.get("x-goog-api-key"), "SECRETKEY")
            self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
        finally: s.close()

    def test_gemini_error_mapping_without_leaking_key(self):
        for code, exc in [(429, QuotaError), (403, ProviderAuthError), (400, ProviderAuthError), (503, ProviderUnavailable)]:
            s = FakeServer(code, {"error": {"message": "x"}})
            try:
                with self.assertRaises(exc) as cm: GeminiProvider("SECRETKEY", "gm", base_url=s.url).generate("p")
                self.assertNotIn("SECRETKEY", str(cm.exception))
            finally: s.close()
        s = FakeServer(200, {"candidates": []})
        try:
            with self.assertRaises(ProviderError): GeminiProvider("k", "gm", base_url=s.url).generate("p")
        finally: s.close()

    def test_missing_config(self):
        with self.assertRaises(ProviderNotConfigured): GeminiProvider(None, "m")
        with self.assertRaises(ProviderNotConfigured): NoProvider().generate("x")
        with self.assertRaises(ProviderNotConfigured): get_provider(Settings(provider="bogus"))
        self.assertTrue(get_provider(Settings(provider="mock")).is_mock)


RSS = """<?xml version="1.0"?><rss xmlns:ht="https://trends.google.com/trending/rss" version="2.0"><channel>
<item><title>India vs Australia</title><ht:approx_traffic>200,000+</ht:approx_traffic><link>https://x/1</link></item>
<item><title>New Movie Trailer</title><ht:approx_traffic>5,000+</ht:approx_traffic></item>
<item><title></title></item></channel></rss>"""
YT = {"items": [{"id": "abc", "snippet": {"title": "Top Song 2026"}, "statistics": {"viewCount": "1500000"}}, {"id": "no"}]}


class Agent1Tests(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.db, self.q = fresh(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()

    def test_parse_feeds(self):
        t = agent1.parse_trends_rss(RSS, "IN")
        self.assertEqual([x["title"] for x in t], ["India vs Australia", "New Movie Trailer"])
        self.assertGreater(t[0]["score"], t[1]["score"]); self.assertEqual(t[0]["source"], "google_trends")
        y = agent1.parse_youtube_popular(YT, "IN"); self.assertEqual(len(y), 1); self.assertIn("abc", y[0]["url"])
        with self.assertRaises(TemporaryError): agent1.parse_trends_rss("<not xml", "IN")

    def test_duplicates_exact_and_fuzzy(self):
        items = [{"title": "India vs Australia live score today!", "source": "g", "score": 50}, {"title": "india  vs australia live score today", "source": "y", "score": 40},
                 {"title": "India vs Australia live score", "source": "y", "score": 40}, {"title": "Totally different topic", "source": "g", "score": 10}]
        ins, dup = agent1.store_trends(self.db, items, now=T0); self.assertEqual((ins, dup), (2, 2))
        self.assertEqual(agent1.store_trends(self.db, items, now=T0), (0, 4))
        r = self.db.one("SELECT * FROM trends WHERE source='g' ORDER BY id"); self.assertEqual(r["discovered_at"], T0)

    def style(self, sid="slideshow", **k): return StyleContext(sid, format_preset="youtube_shorts", **k)

    def test_script_generation_with_mock(self):
        sid = agent1.generate_script(self.db, MockProvider(), "Chandrayaan", self.style("cartoon_2d", duration_sec=45), now=T0)
        r = self.db.one("SELECT * FROM scripts WHERE id=?", (sid,)); b = json.loads(r["body"])
        self.assertEqual((r["is_mock"], r["style_id"]), (1, "cartoon_2d"))
        self.assertIn("MOCK", b["title"]); self.assertIn("MOCK", b["generated_by"]); self.assertEqual(len(b["scenes"]), 5)
        self.assertEqual(b["style"]["style_id"], "cartoon_2d")
        self.assertIn("Cartoon", b["scenes"][0]["visual"]["prompt"]); self.assertTrue(all(t.startswith("#") for t in b["hashtags"]))

    def test_bad_model_output_is_retryable(self):
        class Bad(MockProvider):
            def generate(self, *a, **k): return "sorry, here is text not json"
        with self.assertRaises(TemporaryError): agent1.generate_script(self.db, Bad(), "x", self.style())
        class Missing(MockProvider):
            def generate(self, *a, **k): return '```json\n{"title":"t"}\n```'
        with self.assertRaisesRegex(TemporaryError, "missing keys"): agent1.generate_script(self.db, Missing(), "x", self.style())
        self.assertEqual(self.db.one("SELECT COUNT(*) AS n FROM scripts")["n"], 0)

    def test_review_flags(self):
        f = agent1.review_flags({"narration": "Studies show 90% of people always win, according to Raj."})
        self.assertEqual(len(f), 3); self.assertEqual(agent1.review_flags({"narration": "A calm story."}), [])

    def test_select_topic_skips_used_and_old(self):
        agent1.store_trends(self.db, [{"title": "Alpha topic", "source": "g", "score": 90}], now=T0 - 5 * DAY)
        agent1.store_trends(self.db, [{"title": "Beta topic", "source": "g", "score": 10}, {"title": "Gamma subject", "source": "g", "score": 50}], now=T0)
        t = agent1.select_topic(self.db, T0); self.assertEqual(t["title"], "Gamma subject")
        agent1.generate_script(self.db, MockProvider(), t["title"], self.style(), trend_id=t["id"])
        self.assertEqual(agent1.select_topic(self.db, T0)["title"], "Beta topic")


class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.db, self.q = fresh(self.tmp.name)
        self.s = Settings(data_dir=Path(self.tmp.name), provider="mock", youtube_key=None)
    def tearDown(self): self.tmp.cleanup()
    def run_all(self, handlers):
        w = Worker(self.db, self.q, self.s, handlers)
        while w.run_once(): pass

    def test_trend_refresh_script_and_pipeline_end_to_end(self):
        h = make_handlers(self.s, fetcher=lambda url, t: RSS)
        tr = self.q.enqueue("trend_refresh", {"countries": ["IN"]})
        self.run_all(h); r = self.q.get(tr)
        self.assertEqual(r["status"], "succeeded"); self.assertEqual(r["result"]["inserted"], 2)
        self.assertTrue(any("no API key" in s for s in r["result"]["skipped"]))
        style = StyleContext("whiteboard", format_preset="youtube_shorts").to_dict()
        sg = self.q.enqueue("script_generate", {"trend_id": 1, "style": style}); self.run_all(h)
        self.assertEqual(self.q.get(sg)["status"], "succeeded")
        pl = self.q.enqueue("pipeline", {"style": style}); self.run_all(h); p = self.q.get(pl)
        self.assertEqual(p["status"], "failed"); self.assertIn("video_creation", p["error"]); self.assertIn("not implemented", p["error"])
        self.assertEqual(self.db.one("SELECT COUNT(*) AS n FROM scripts")["n"], 2)

    def test_feed_failure_retries_not_fake_success(self):
        def boom(url, t): raise TemporaryError("network down")
        j = self.q.enqueue("trend_refresh", {}); self.run_all(make_handlers(self.s, fetcher=boom))
        self.assertEqual(self.q.get(j)["status"], "queued"); self.assertIn("network down", self.q.get(j)["error"])

    def test_provider_failures_map_to_job_outcomes(self):
        style = StyleContext("slideshow", format_preset="youtube_shorts").to_dict()
        for exc, want in [(QuotaError("q"), "queued"), (ProviderAuthError("a"), "failed"), (ProviderNotConfigured("n"), "failed"), (ProviderUnavailable("u"), "queued")]:
            class P(MockProvider):
                def generate(self, *a, **k): raise exc
            h = make_handlers(self.s, provider_factory=lambda s: P())
            j = self.q.enqueue("script_generate", {"topic": "x", "style": style}); self.run_all(h)
            self.assertEqual(self.q.get(j)["status"], want, exc)
            self.db.execute("DELETE FROM jobs")

    def test_invalid_style_is_permanent(self):
        j = self.q.enqueue("script_generate", {"topic": "x", "style": {"style_id": "nope"}}); self.run_all(make_handlers(self.s))
        self.assertEqual(self.q.get(j)["status"], "failed")


class SchedulerTests(unittest.TestCase):
    TZ = 330

    def test_slots_respect_times_limit_and_existing(self):
        now = T0
        from collections import Counter
        day = lambda ts: int((ts + self.TZ * 60) // DAY)
        slots = next_slots(["18:00", "09:00"], 4, now, self.TZ, daily_limit=1)
        self.assertEqual(len(slots), 4); self.assertTrue(all(s > now for s in slots))
        self.assertLessEqual(max(Counter(map(day, slots)).values()), 1)
        two = next_slots(["09:00", "18:00"], 4, now, self.TZ, daily_limit=2)
        self.assertEqual(len(two), 4); self.assertLessEqual(max(Counter(map(day, two)).values()), 2)
        self.assertEqual(two, sorted(two))
        again = next_slots(["18:00", "09:00"], 4, now, self.TZ, 1, existing=slots[:2])
        self.assertFalse(set(again) & set(slots[:2]))
        self.assertEqual(next_slots([], 3, now, self.TZ, 1), [])

    def test_tick_enqueues_once_and_never_marks_published(self):
        with tempfile.TemporaryDirectory() as d:
            clk = Clock(); db, q = fresh(d, clk)
            add_schedule(db, "vid1", "youtube", T0 + 100, clock=clk)
            with self.assertRaises(ValueError): add_schedule(db, "vid1", "youtube", T0 + 200, clock=clk)
            with self.assertRaises(ValueError): add_schedule(db, "vid1", "tiktok", T0 + 200, clock=clk)
            with self.assertRaises(ValueError): add_schedule(db, "vid2", "youtube", T0 - 5, clock=clk)
            self.assertEqual(scheduler_tick(db, q, T0 + 50), 0)
            self.assertEqual(scheduler_tick(db, q, T0 + 150), 1); self.assertEqual(scheduler_tick(db, q, T0 + 160), 0)
            row = db.one("SELECT * FROM schedule"); self.assertEqual(row["status"], "queued")
            Worker(db, q, Settings(), {}).run_once()        # no publisher exists: must fail, not pretend
            self.assertEqual(q.get(row["job_id"])["status"], "failed")
            self.assertEqual(db.one("SELECT COUNT(*) AS n FROM schedule WHERE status='published'")["n"], 0)

    def test_autopilot_daily_limit_and_flow(self):
        with tempfile.TemporaryDirectory() as d:
            db, q = fresh(d); s = Settings(data_dir=Path(d), daily_video_limit=2)
            self.assertEqual(autopilot_tick(db, q, s, T0), "off")
            db.set_setting("autopilot", "1")
            self.assertEqual(autopilot_tick(db, q, s, T0), "refreshing_trends")
            self.assertEqual(autopilot_tick(db, q, s, T0 + 10), "refreshing_trends")           # same hour: deduped
            self.assertEqual(db.one("SELECT COUNT(*) AS n FROM jobs WHERE type='trend_refresh'")["n"], 1)
            agent1.store_trends(db, [{"title": f"Topic number {c}", "source": "g", "score": 10 + i} for i, c in enumerate(["one", "two", "three"])], now=T0)
            self.assertEqual(autopilot_tick(db, q, s, T0 + 20), "queued")
            j = db.one("SELECT * FROM jobs WHERE type='pipeline'")
            db.execute("INSERT INTO scripts(trend_id,topic,language,style_id,body,created_at,updated_at) VALUES(?,?,?,?,?,?,?)", (json.loads(j["payload"])["trend_id"], "t", "en", "slideshow", "{}", T0, T0))
            self.assertEqual(autopilot_tick(db, q, s, T0 + 30), "queued")
            self.assertEqual(autopilot_tick(db, q, s, T0 + 40), "daily_limit_reached")


class ConfigTests(unittest.TestCase):
    def test_env_and_dotenv(self):
        s = Settings.from_env({"AVF_PROVIDER": "OLLAMA", "AVF_DAILY_VIDEO_LIMIT": "5", "AVF_ALLOW_NO_AUTH": "1"})
        self.assertEqual((s.provider, s.daily_video_limit, s.allow_no_auth, s.api_key), ("ollama", 5, True, None))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".env"; p.write_text("# c\nAVF_API_KEY='abc'\nAVF_PROVIDER=mock\n"); env = {"AVF_PROVIDER": "gemini"}
            load_dotenv(p, env); self.assertEqual((env["AVF_API_KEY"], env["AVF_PROVIDER"]), ("abc", "gemini"))   # real env wins


if __name__ == "__main__":
    unittest.main(verbosity=1)
