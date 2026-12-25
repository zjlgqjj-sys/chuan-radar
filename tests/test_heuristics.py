import unittest

from chuanradar.heuristics import LABELS, THRESHOLDS, HeuristicEngine


class HeuristicEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = HeuristicEngine()

    def test_sarcastic_praise_is_chuan(self):
        text = (
            "不会真有人觉得这五分钟就能学会吧？建议直接申遗，"
            "毕竟已经是人类科技天花板了，遥遥领先，赢麻了。"
        )
        result = self.engine.analyze(text)
        self.assertEqual(result["label"], "chuan")
        self.assertGreaterEqual(result["score"], 75)
        self.assertEqual(result["label_name"], LABELS["chuan"])
        self.assertTrue(result["reason"])
        self.assertIn("遥遥领先", result["hits"])

    def test_ai_template_is_flagged(self):
        text = (
            "总的来说，该方案在城市出行与公共服务方面具有重要意义。"
            "首先，它能够有效缩短候车时间；其次，新增的夜班车进一步提升了出行的便利性；"
            "此外，该策略为公交线路的优化提供了新的思路。希望以上内容对你有所帮助。"
        )
        result = self.engine.analyze(text)
        self.assertEqual(result["label"], "ai")
        self.assertGreaterEqual(result["score"], 65)
        self.assertIn("总的来说", result["hits"])

    def test_hard_ad_is_flagged(self):
        text = "学生党看过来！免费领取内部考研资料，私信我秒发，仅限前50名，手慢无～主页置顶还有更多福利"
        result = self.engine.analyze(text)
        self.assertEqual(result["label"], "ad")
        self.assertGreaterEqual(result["score"], 80)
        self.assertIn("私信", result["hits"])

    def test_sincere_thanks_is_not_flagged(self):
        result = self.engine.analyze("讲得真清楚，三连了，谢谢up主，辛苦了！")
        self.assertEqual(result["label"], "sincere")
        self.assertGreaterEqual(result["score"], 80)
        self.assertLess(result["scores"]["chuan"], THRESHOLDS["chuan"])
        self.assertLess(result["scores"]["ai"], THRESHOLDS["ai"])
        self.assertLess(result["scores"]["ad"], THRESHOLDS["ad"])

    def test_asking_for_a_link_is_not_an_ad(self):
        result = self.engine.analyze("求个链接，淘宝同款可以吗")
        self.assertEqual(result["label"], "sincere")
        self.assertLess(result["scores"]["ad"], THRESHOLDS["ad"])

    def test_comment_keyword_lead_funnel_is_ad(self):
        # Synthetic example of a pinned promotion.
        text = "想领示例壁纸？评论区发送123，免费分享给大家，认准本UP！"
        result = self.engine.analyze(text)
        self.assertEqual(result["label"], "ad")
        self.assertGreaterEqual(result["score"], 60)
        self.assertIn("评论区扣数字领福利", result["reason"])
        self.assertTrue(any("评论区发送123" in h or "分享给大家" in h for h in result["hits"]))

    def test_short_private_reply_alone_is_not_ad(self):
        # "私你了" replies are part of a funnel only when combined with other cues.
        result = self.engine.analyze("私你了")
        self.assertEqual(result["label"], "sincere")
        self.assertLess(result["scores"]["ad"], THRESHOLDS["ad"])

    def test_friendly_criticism_is_not_chuan(self):
        text = "我觉得这个观点有道理，不过出门拍照时重量才是关键吧，样片好看不代表方便携带。"
        result = self.engine.analyze(text)
        self.assertEqual(result["label"], "sincere")

    def test_positive_human_slang_is_not_ai(self):
        text = "哈哈哈哈这也太离谱了吧，笑死我了，up主你赔我键盘！"
        result = self.engine.analyze(text)
        self.assertEqual(result["label"], "sincere")

    def test_result_shape_and_ranges(self):
        for text in ("", "短", "啊" * 500, "典孝急赢麻" * 20, "https://example.com 私信我"):
            result = self.engine.analyze(text)
            self.assertIn(result["label"], LABELS)
            for key in ("chuan", "ai", "ad", "sincere"):
                self.assertIn(key, result["scores"])
                self.assertIsInstance(result["scores"][key], int)
                self.assertGreaterEqual(result["scores"][key], 0)
                self.assertLessEqual(result["scores"][key], 100)
            self.assertGreaterEqual(result["score"], 0)
            self.assertLessEqual(result["score"], 100)
            self.assertTrue(result["reason"])


if __name__ == "__main__":
    unittest.main()
