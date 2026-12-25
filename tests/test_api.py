import os
import shutil
import unittest
import uuid
from pathlib import Path

from chuanradar.app import create_app
from chuanradar.config import Config


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        # Keep test databases inside the project tree instead of %TEMP%:
        # SQLite needs to create db/wal/shm files next to each other, and
        # Windows sandboxes often restrict that under the user temp folder.
        tmp_root = Path(__file__).resolve().parent.parent / "_test_tmp"
        self.tmp_dir = tmp_root / ("api-" + uuid.uuid4().hex[:12])
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self.cfg = Config(
            db_path=str(self.tmp_dir / "radar.db"),
            mode="heuristic",
            max_batch=3,
            max_text_chars=300,
        )
        self.app = create_app(self.cfg)
        self.client = self.app.test_client()
        self.store = self.app.extensions["radar"]["store"]

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_health(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["name"], "chuan-radar")
        self.assertEqual(data["engine"]["active"], "heuristic")
        self.assertIn("chuan", data["labels"])

    def test_cors_is_restricted_to_extension_origins(self):
        evil = self.client.get("/health", headers={"Origin": "https://evil.example"})
        self.assertIsNone(evil.headers.get("Access-Control-Allow-Origin"))
        # Cross-site JSON POST preflight must not be approved for a random site.
        preflight = self.client.options(
            "/analyze",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertNotEqual(preflight.headers.get("Access-Control-Allow-Origin"), "*")
        self.assertIsNone(preflight.headers.get("Access-Control-Allow-Origin"))

        ext = self.client.get("/health", headers={"Origin": "chrome-extension://abcdefghijklmnop"})
        self.assertEqual(ext.headers.get("Access-Control-Allow-Origin"), "chrome-extension://abcdefghijklmnop")
        ext_pre = self.client.options(
            "/analyze",
            headers={
                "Origin": "chrome-extension://abcdefghijklmnop",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(ext_pre.headers.get("Access-Control-Allow-Origin"), "chrome-extension://abcdefghijklmnop")
        self.assertIn("Content-Type", ext_pre.headers.get("Access-Control-Allow-Headers", ""))

    def test_analyze_batch_and_cache(self):
        items = [
            {"id": "a", "text": "不会真有人觉得这五分钟就能学会吧？建议直接申遗，遥遥领先，赢麻了。"},
            {"id": "b", "text": "讲得真清楚，三连了，谢谢up主，辛苦了！"},
        ]
        first = self.client.post("/analyze", json={"items": items})
        self.assertEqual(first.status_code, 200)
        data = first.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["cached"], 0)
        self.assertEqual([r["id"] for r in data["results"]], ["a", "b"])
        self.assertEqual(data["results"][0]["label"], "chuan")
        self.assertEqual(data["results"][1]["label"], "sincere")
        for res in data["results"]:
            self.assertEqual(len(res["text_hash"]), 16)
            self.assertIn("scores", res)
            self.assertIn("reason", res)

        second = self.client.post("/analyze", json={"items": items})
        self.assertEqual(second.status_code, 200)
        data2 = second.get_json()
        self.assertEqual(data2["cached"], 2)
        self.assertEqual(data2["results"][0]["scores"], data["results"][0]["scores"])

        stats = self.client.get("/stats").get_json()
        self.assertEqual(stats["cache_entries"], 2)
        self.assertGreaterEqual(stats["cache_hits"], 2)

    def test_analyze_validation(self):
        self.assertEqual(self.client.post("/analyze", data="nojson", content_type="text/plain").status_code, 400)
        self.assertEqual(self.client.post("/analyze", json={}).status_code, 400)
        self.assertEqual(self.client.post("/analyze", json={"items": []}).status_code, 400)
        self.assertEqual(self.client.post("/analyze", json={"items": [{"id": 1}]}).status_code, 400)
        self.assertEqual(self.client.post("/analyze", json={"items": [{"id": 1, "text": "   "}]}).status_code, 400)
        self.assertEqual(self.client.post("/analyze", json={"items": ["x"]}).status_code, 400)
        too_many = [{"id": str(i), "text": "正常评论"} for i in range(4)]
        self.assertEqual(self.client.post("/analyze", json={"items": too_many}).status_code, 413)

    def test_long_text_is_truncated_not_rejected(self):
        resp = self.client.post("/analyze", json={"items": [{"id": "long", "text": "啊" * 1000}]})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["count"], 1)

    def test_llm_fallback_is_not_cached(self):
        cfg = Config(
            db_path=str(self.tmp_dir / "llm-fallback.db"),
            mode="llm",
            llm_key="dummy-key",
            llm_model="fake-model",
        )
        app = create_app(cfg)
        try:
            engine = app.extensions["radar"]["engine"]

            class Broken:
                model = "fake-model"
                base_url = "http://example.invalid/v1"
                signature = "llm:fake-model:v1"

                def analyze(self, text):
                    raise RuntimeError("provider down")

            engine.llm = Broken()
            client = app.test_client()
            resp = client.post("/analyze", json={"items": [{"id": "x", "text": "谢谢up主，三连了！"}]})
            self.assertEqual(resp.status_code, 200)
            result = resp.get_json()["results"][0]
            self.assertEqual(result["engine"], "heuristic(fallback)")
            self.assertEqual(result["label"], "sincere")
            stats = client.get("/stats").get_json()
            self.assertEqual(stats["cache_entries"], 0, "fallback must not poison the LLM cache")
        finally:
            app.extensions["radar"]["store"].close()

    def test_feedback_and_export(self):
        analysis = self.client.post(
            "/analyze",
            json={"items": [{"id": "a", "text": "学生党看过来！免费领取内部资料，私信我秒发，仅限前50名"}]},
        ).get_json()["results"][0]
        payload = {
            "comment_hash": analysis["text_hash"],
            "label": analysis["label"],
            "score": analysis["score"],
            "verdict": "up",
            "engine": analysis["engine"],
        }
        resp = self.client.post("/feedback", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["stats"]["feedback_total"], 1)
        self.assertEqual(data["stats"]["feedback_up"], 1)
        self.assertEqual(data["stats"]["feedback_by_label"], {analysis["label"]: 1})

        export = self.client.get("/export/feedback").get_json()
        self.assertEqual(len(export["items"]), 1)
        self.assertEqual(export["items"][0]["verdict"], "up")
        self.assertNotIn("text", export["items"][0])

    def test_feedback_validation(self):
        base = {"comment_hash": "abc123", "label": "ad", "score": 88, "verdict": "up"}
        self.assertEqual(self.client.post("/feedback", json=base).status_code, 200)
        bad_verdict = dict(base, verdict="meh")
        self.assertEqual(self.client.post("/feedback", json=bad_verdict).status_code, 400)
        bad_label = dict(base, label="hater")
        self.assertEqual(self.client.post("/feedback", json=bad_label).status_code, 400)
        bad_hash = dict(base, comment_hash="")
        self.assertEqual(self.client.post("/feedback", json=bad_hash).status_code, 400)
        bad_score = dict(base, score="not-a-number")
        self.assertEqual(self.client.post("/feedback", json=bad_score).status_code, 400)

    def test_demo_and_index(self):
        demo = self.client.get("/demo")
        self.assertEqual(demo.status_code, 200)
        html = demo.get_data(as_text=True)
        self.assertIn("串子雷达", html)
        self.assertIn("老实人模式", html)
        index = self.client.get("/")
        self.assertEqual(index.status_code, 302)

    def test_stats_initial(self):
        stats = self.client.get("/stats").get_json()
        self.assertTrue(stats["ok"])
        self.assertEqual(stats["cache_entries"], 0)
        self.assertEqual(stats["feedback_total"], 0)


if __name__ == "__main__":
    unittest.main()
