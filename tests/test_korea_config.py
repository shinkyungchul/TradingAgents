import unittest

import pytest

import tradingagents.default_config as dc


@pytest.mark.unit
class KoreaDefaultConfigTests(unittest.TestCase):
    def test_data_vendors_default_korea(self):
        for k in ("core_stock_apis", "technical_indicators",
                  "fundamental_data", "news_data"):
            self.assertEqual(dc.DEFAULT_CONFIG["data_vendors"][k], "korea")

    def test_output_language_korean(self):
        self.assertEqual(dc.DEFAULT_CONFIG["output_language"], "Korean")

    def test_benchmark_map_has_korea(self):
        bm = dc.DEFAULT_CONFIG["benchmark_map"]
        self.assertEqual(bm[".KS"], "KS11")
        self.assertEqual(bm[".KQ"], "KQ11")
        self.assertEqual(bm[""], "KS11")

    def test_global_news_queries_korean(self):
        q = dc.DEFAULT_CONFIG["global_news_queries"]
        self.assertTrue(any("코스피" in s for s in q))
