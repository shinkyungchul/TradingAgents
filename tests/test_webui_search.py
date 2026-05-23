"""views/search: 종목 정보 조회·차트 헬퍼 테스트.

FDR / DART / pykrx 호출은 모킹.
"""
import unittest
from unittest.mock import patch, MagicMock
import pandas as pd

from webui.views import search


class TickerNormalizationTests(unittest.TestCase):
    def test_pure_numeric_passthrough(self):
        # normalize_kr_ticker는 이미 _common 에 존재하므로 그대로 검증
        self.assertEqual(search._normalize("178320"), "178320")

    def test_pad_5digit(self):
        self.assertEqual(search._normalize("5930"), "005930")

    def test_invalid_raises(self):
        with self.assertRaises(ValueError):
            search._normalize("존재하지않는종목명123")


class TickerInfoTests(unittest.TestCase):
    def test_load_ticker_info_combines_price_and_overview(self):
        df = pd.DataFrame(
            {"Open": [100], "High": [110], "Low": [95], "Close": [105], "Volume": [1000]},
            index=pd.to_datetime(["2026-05-21"]),
        )
        with patch.object(search, "_load_price_df", return_value=df), \
             patch.object(search, "_load_overview", return_value={"name": "삼성전자", "market": "KOSPI", "marketcap": 500e12}):
            info = search.load_ticker_info("005930")
        self.assertEqual(info["name"], "삼성전자")
        self.assertEqual(info["last_close"], 105)
        self.assertEqual(len(info["price_df"]), 1)

    def test_load_ticker_info_handles_empty_price(self):
        with patch.object(search, "_load_price_df", return_value=pd.DataFrame()), \
             patch.object(search, "_load_overview", return_value={"name": "Unknown"}):
            info = search.load_ticker_info("000000")
        self.assertIsNone(info["last_close"])


class CandlestickTests(unittest.TestCase):
    def test_make_candlestick_returns_figure(self):
        df = pd.DataFrame(
            {"Open": [1, 2], "High": [3, 4], "Low": [0, 1], "Close": [2, 3], "Volume": [10, 20]},
            index=pd.to_datetime(["2026-05-20", "2026-05-21"]),
        )
        fig = search._make_candlestick(df, ticker="005930")
        self.assertIsNotNone(fig)
        self.assertEqual(fig.data[0].type, "candlestick")


if __name__ == "__main__":
    unittest.main()
