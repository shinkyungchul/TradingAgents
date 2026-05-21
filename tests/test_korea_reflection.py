import unittest
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from tradingagents.graph.trading_graph import TradingAgentsGraph


def _series(prices):
    return pd.DataFrame({"Close": prices},
                        index=pd.date_range("2024-05-10", periods=len(prices)))


@pytest.mark.unit
class KoreaFetchReturnsTests(unittest.TestCase):
    def test_korean_ticker_uses_fdr_not_yfinance(self):
        g = MagicMock(spec=TradingAgentsGraph)
        with patch("tradingagents.graph.trading_graph._is_korean_ticker",
                   return_value=True), \
             patch("tradingagents.graph.trading_graph._fdr_returns",
                   side_effect=[_series([100, 101, 102, 103, 104, 105]),
                                _series([200, 201, 202, 203, 204, 205])]) as fdr_m, \
             patch("yfinance.Ticker") as yf_m:
            raw, alpha, days = TradingAgentsGraph._fetch_returns(
                g, "005930", "2024-05-10", 5, benchmark="KS11")
        self.assertIsNotNone(raw)
        self.assertIsNotNone(alpha)
        yf_m.assert_not_called()
        self.assertEqual(fdr_m.call_count, 2)

    def test_us_ticker_still_uses_yfinance(self):
        g = MagicMock(spec=TradingAgentsGraph)
        with patch("tradingagents.graph.trading_graph._is_korean_ticker",
                   return_value=False), \
             patch("yfinance.Ticker") as yf_m:
            yf_m.return_value.history.return_value = _series([10, 11, 12, 13, 14, 15])
            raw, alpha, days = TradingAgentsGraph._fetch_returns(
                g, "NVDA", "2024-05-10", 5, benchmark="SPY")
        yf_m.assert_called()
        self.assertIsNotNone(raw)
