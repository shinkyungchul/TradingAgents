import unittest

import pandas as pd
import pytest

from tradingagents.dataflows.indicator_engine import (
    BEST_IND_PARAMS,
    compute_indicator_window,
)


@pytest.mark.unit
class IndicatorEngineTests(unittest.TestCase):
    def _ohlcv(self):
        dates = pd.date_range("2024-01-01", periods=60, freq="D")
        return pd.DataFrame(
            {
                "Date": dates,
                "Open": range(60),
                "High": range(1, 61),
                "Low": range(60),
                "Close": range(1, 61),
                "Volume": [1000] * 60,
            }
        )

    def test_best_ind_params_contains_known_indicators(self):
        self.assertIn("close_50_sma", BEST_IND_PARAMS)
        self.assertIn("rsi", BEST_IND_PARAMS)

    def test_compute_indicator_window_returns_formatted_string(self):
        out = compute_indicator_window(
            self._ohlcv(), "close_50_sma", "2024-02-20", 5
        )
        self.assertIn("## close_50_sma values", out)
        self.assertIn("2024-02-20:", out)
        self.assertIn("50 SMA", out)  # description appended

    def test_unsupported_indicator_raises(self):
        with self.assertRaises(ValueError):
            compute_indicator_window(self._ohlcv(), "not_an_indicator", "2024-02-20", 5)
