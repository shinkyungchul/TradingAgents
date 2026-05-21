import unittest
from unittest.mock import patch

import pytest

from tradingagents.dataflows.korea._common import (
    normalize_kr_ticker,
    classify_market,
)


@pytest.mark.unit
class KoreaCommonTests(unittest.TestCase):
    def test_normalize_strips_and_drops_suffix(self):
        self.assertEqual(normalize_kr_ticker(" 005930.KS "), "005930")
        self.assertEqual(normalize_kr_ticker("005930.KQ"), "005930")
        self.assertEqual(normalize_kr_ticker("005930"), "005930")

    def test_normalize_resolves_company_name(self):
        with patch(
            "tradingagents.dataflows.korea._common._name_to_code",
            return_value="005930",
        ):
            self.assertEqual(normalize_kr_ticker("삼성전자"), "005930")

    def test_normalize_rejects_unknown(self):
        with patch(
            "tradingagents.dataflows.korea._common._name_to_code",
            return_value=None,
        ):
            with self.assertRaises(ValueError):
                normalize_kr_ticker("없는종목명")

    def test_classify_market_kospi(self):
        with patch(
            "tradingagents.dataflows.korea._common._market_of",
            return_value="KOSPI",
        ):
            self.assertEqual(classify_market("005930"), "KOSPI")

    def test_classify_market_unknown_defaults_kospi(self):
        with patch(
            "tradingagents.dataflows.korea._common._market_of",
            return_value=None,
        ):
            self.assertEqual(classify_market("999999"), "KOSPI")
