import unittest
from unittest.mock import patch

import pytest

from tradingagents.dataflows.korea.news import get_news, get_global_news

_SAMPLE_HTML = """
<table class="type5">
  <tr><td class="title"><a href="/item/news_read.naver?x=1">삼성전자 호실적 발표</a></td>
      <td class="info">한국경제</td><td class="date">2024.05.09 10:00</td></tr>
  <tr><td class="title"><a href="/item/news_read.naver?x=2">반도체 업황 회복</a></td>
      <td class="info">연합뉴스</td><td class="date">2024.05.10 09:00</td></tr>
</table>
"""


@pytest.mark.unit
class KoreaNewsTests(unittest.TestCase):
    def test_get_news_formats_and_filters(self):
        with patch("tradingagents.dataflows.korea.news._fetch_html",
                   return_value=_SAMPLE_HTML), \
             patch("tradingagents.dataflows.korea.news.normalize_kr_ticker",
                   return_value="005930"):
            out = get_news("005930", "2024-05-09", "2024-05-10")
        self.assertIn("삼성전자 호실적 발표", out)
        self.assertIn("한국경제", out)
        self.assertIn("## 005930", out)

    def test_get_news_no_results(self):
        with patch("tradingagents.dataflows.korea.news._fetch_html",
                   return_value="<table class='type5'></table>"), \
             patch("tradingagents.dataflows.korea.news.normalize_kr_ticker",
                   return_value="005930"):
            out = get_news("005930", "2024-05-09", "2024-05-10")
        self.assertIn("No news found", out)

    def test_get_global_news_uses_config_queries(self):
        with patch("tradingagents.dataflows.korea.news._search_news",
                   return_value=[("코스피 상승", "매일경제", "http://x", "2024-05-10")]):
            out = get_global_news("2024-05-10", 7, 10)
        self.assertIn("코스피 상승", out)
        self.assertIn("## Global Market News", out)

    def test_fetch_failure_is_informational(self):
        with patch("tradingagents.dataflows.korea.news._fetch_html",
                   side_effect=Exception("network down")), \
             patch("tradingagents.dataflows.korea.news.normalize_kr_ticker",
                   return_value="005930"):
            out = get_news("005930", "2024-05-09", "2024-05-10")
        self.assertIn("뉴스 일시 조회 불가", out)
