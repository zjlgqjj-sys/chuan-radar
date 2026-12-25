import unittest
from unittest.mock import Mock, patch

from chuanradar.config import Config
from chuanradar.engine import RadarEngine
from chuanradar.llm import LLMEngine, normalize_llm_result, parse_llm_content


class LLMParsingTests(unittest.TestCase):
    def test_parse_plain_and_fenced_json(self):
        raw = '{"label":"ai","scores":{"chuan":0,"ai":88,"ad":0,"sincere":20},"reason":"模板味重"}'
        self.assertEqual(parse_llm_content(raw)["label"], "ai")
        fenced = "```json\n" + raw + "\n```"
        self.assertEqual(parse_llm_content(fenced)["scores"]["ai"], 88)
        self.assertIsNone(parse_llm_content("not json at all"))
        self.assertIsNone(parse_llm_content(None))

    def test_normalize_aliases_and_bad_label(self):
        obj = {
            "label": "反串",
            "scores": {"串味": 91, "AI 水军": 3, "硬广": 0, "真情实感": 8},
            "reason": "建议申遗都出来了。",
        }
        result = normalize_llm_result(obj)
        self.assertEqual(result["label"], "chuan")
        self.assertEqual(result["label_name"], "串味")
        self.assertEqual(result["score"], 91)
        self.assertEqual(result["scores"]["sincere"], 8)

        weird = normalize_llm_result(
            {"label": "nonsense", "scores": {"chuan": 1, "ai": 2, "ad": 77, "sincere": 3}}
        )
        self.assertEqual(weird["label"], "ad")
        self.assertEqual(weird["score"], 77)

        self.assertIsNone(normalize_llm_result({"label": "ai"}))
        no_reason = normalize_llm_result({"label": "sincere", "scores": {"sincere": 90}})
        self.assertTrue(no_reason["reason"])

    def test_score_is_clamped(self):
        result = normalize_llm_result(
            {"label": "ai", "scores": {"ai": 999, "chuan": -5, "ad": "x", "sincere": 12}, "reason": "ok"}
        )
        self.assertEqual(result["scores"]["ai"], 100)
        self.assertEqual(result["scores"]["chuan"], 0)
        self.assertEqual(result["scores"]["ad"], 0)


class LLMEngineTests(unittest.TestCase):
    def test_analyze_builds_request_and_parses(self):
        engine = LLMEngine("http://example.test/v1", "key", "fake-model")
        captured = {}

        def fake_post(payload):
            captured["payload"] = payload
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"label":"ad","scores":{"chuan":0,"ai":0,"ad":95,"sincere":5},"reason":"私信领取，硬广。"}'
                        }
                    }
                ]
            }

        engine._post = fake_post
        result = engine.analyze("私信我领取资料")
        self.assertEqual(result["label"], "ad")
        self.assertEqual(result["score"], 95)
        self.assertEqual(result["engine"], "llm:fake-model")
        self.assertEqual(captured["payload"]["model"], "fake-model")
        self.assertEqual(captured["payload"]["messages"][1]["role"], "user")
        self.assertIn("私信我领取资料", captured["payload"]["messages"][1]["content"])


class EngineFallbackTests(unittest.TestCase):
    def test_no_key_falls_back_to_heuristic(self):
        cfg = Config(mode="llm", llm_key="", llm_model="deepseek-chat")
        engine = RadarEngine(cfg)
        self.assertIsNone(engine.llm)
        self.assertEqual(engine.fallback_reason, "missing_api_key")
        result = engine.analyze("谢谢up主，三连了！")
        self.assertEqual(result["engine"], "heuristic")
        self.assertEqual(result["label"], "sincere")

    def test_llm_runtime_error_falls_back(self):
        cfg = Config(mode="llm", llm_key="dummy-key", llm_model="deepseek-chat")
        engine = RadarEngine(cfg)
        self.assertIsNotNone(engine.llm)

        class Broken:
            def analyze(self, text):
                raise RuntimeError("provider exploded")

        engine.llm = Broken()
        result = engine.analyze("不会真有人觉得这五分钟就能学会吧？建议直接申遗，遥遥领先，赢麻了。")
        self.assertEqual(result["engine"], "heuristic(fallback)")
        self.assertEqual(result["fallback"], "RuntimeError")
        self.assertEqual(result["label"], "chuan")

    def test_provider_error_is_private(self):
        cfg = Config(mode="llm", llm_key="fixture-value", llm_base="https://example.invalid/v1")
        engine = RadarEngine(cfg)
        response = Mock(status_code=403, text="private-response")
        with patch("requests.post", return_value=response) as post, self.assertLogs("chuanradar.engine") as logs:
            result = engine.analyze("sample")
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        self.assertNotIn("private-response", str(logs.output))
        self.assertNotIn(cfg.llm_key, str(logs.output) + str(result))
        self.assertEqual(result["engine"], "heuristic(fallback)")

    def test_config_from_env(self):
        env = {
            "CHUANRADAR_MODE": "llm",
            "CHUANRADAR_LLM_KEY": "fixture-value",
            "CHUANRADAR_LLM_BASE": "http://127.0.0.1:11434/v1/",
            "CHUANRADAR_LLM_MODEL": "qwen2.5:7b",
            "CHUANRADAR_PORT": "9999",
            "CHUANRADAR_MAX_BATCH": "12",
        }
        cfg = Config.from_env(env)
        self.assertEqual(cfg.mode, "llm")
        self.assertEqual(cfg.llm_key, "fixture-value")
        self.assertEqual(cfg.llm_base, "http://127.0.0.1:11434/v1")
        self.assertEqual(cfg.llm_model, "qwen2.5:7b")
        self.assertEqual(cfg.port, 9999)
        self.assertEqual(cfg.max_batch, 12)

        with patch("chuanradar.config.load_dotenv", return_value={}):
            ambient = Config.from_env({
                "DEEPSEEK_API_KEY": "fixture-one",
                "OPENAI_API_KEY": "fixture-two",
                "OPENAI_BASE_URL": "https://example.invalid/v1",
            })
        self.assertEqual(ambient.llm_key, "")
        self.assertEqual(ambient.llm_base, Config.llm_base)
        self.assertIsNone(RadarEngine(ambient).llm)
        self.assertNotIn(cfg.llm_key, repr(cfg))
        self.assertNotIn("base_url", RadarEngine(cfg).describe())

        bad = Config.from_env({"CHUANRADAR_MODE": "nonsense", "CHUANRADAR_PORT": "abc"})
        self.assertEqual(bad.mode, "auto")
        self.assertEqual(bad.port, 8765)


if __name__ == "__main__":
    unittest.main()

