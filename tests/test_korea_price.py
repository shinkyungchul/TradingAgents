import unittest
from unittest.mock import patch

import pandas as pd
import pytest

from tradingagents.dataflows.korea.price import get_stock_data, get_indicators


def _fdr_df():
    idx = pd.to_datetime(["2024-05-08", "2024-05-09", "2024-05-10"])
    return pd.DataFrame(
        {"Open": [1, 2, 3], "High": [2, 3, 4], "Low": [1, 1, 2],
         "Close": [2, 3, 4], "Volume": [10, 20, 30]},
        index=idx,
    )


@pytest.mark.unit
class KoreaGetStockDataTests(unittest.TestCase):
    def test_returns_csv_with_header(self):
        with patch("tradingagents.dataflows.korea.price.fdr.DataReader",
                   return_value=_fdr_df()), \
             patch("tradingagents.dataflows.korea.price.normalize_kr_ticker",
                   return_value="005930"):
            out = get_stock_data("005930", "2024-05-08", "2024-05-10")
        self.assertIn("# Stock data for 005930", out)
        self.assertIn("Close", out)
        self.assertIn("2024-05-10", out)

    def test_empty_data_message(self):
        with patch("tradingagents.dataflows.korea.price.fdr.DataReader",
                   return_value=pd.DataFrame()), \
             patch("tradingagents.dataflows.korea.price.normalize_kr_ticker",
                   return_value="005930"):
            out = get_stock_data("005930", "2024-05-08", "2024-05-10")
        self.assertIn("No data found", out)


@pytest.mark.unit
class KoreaGetIndicatorsTests(unittest.TestCase):
    def _ohlcv(self):
        dates = pd.date_range("2024-01-01", periods=80, freq="D")
        return pd.DataFrame({
            "Date": dates, "Open": range(80), "High": range(1, 81),
            "Low": range(80), "Close": range(1, 81), "Volume": [1000] * 80,
        })

    def test_indicators_formatted(self):
        with patch("tradingagents.dataflows.korea.price.load_ohlcv_kr",
                   return_value=self._ohlcv()), \
             patch("tradingagents.dataflows.korea.price.normalize_kr_ticker",
                   return_value="005930"):
            out = get_indicators("005930", "rsi", "2024-03-15", 5)
        self.assertIn("## rsi values", out)
        self.assertIn("RSI", out)

    def test_unsupported_indicator_raises(self):
        with patch("tradingagents.dataflows.korea.price.normalize_kr_ticker",
                   return_value="005930"):
            with self.assertRaises(ValueError):
                get_indicators("005930", "bogus", "2024-03-15", 5)
