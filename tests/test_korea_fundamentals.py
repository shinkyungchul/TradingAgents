import unittest
from unittest.mock import patch

import pytest

from tradingagents.dataflows.korea.fundamentals import (
    get_fundamentals, get_balance_sheet, get_cashflow,
    get_income_statement, get_insider_transactions,
)


@pytest.mark.unit
class KoreaFundamentalsNoKeyTests(unittest.TestCase):
    def setUp(self):
        self._p = patch("tradingagents.dataflows.korea.dart.dart_api_key",
                         return_value=None)
        self._p.start()
        self._n = patch(
            "tradingagents.dataflows.korea.fundamentals.normalize_kr_ticker",
            return_value="005930")
        self._n.start()

    def tearDown(self):
        self._p.stop()
        self._n.stop()

    def test_fundamentals_fallback_uses_fdr(self):
        with patch("tradingagents.dataflows.korea.fundamentals._fdr_snapshot",
                   return_value={"PER": 12.3, "PBR": 1.4, "시가총액": 4e14}):
            out = get_fundamentals("005930", "2024-05-10")
        self.assertIn("# Company Fundamentals for 005930", out)
        self.assertIn("PER", out)

    def test_statements_degrade_informational(self):
        for fn in (get_balance_sheet, get_cashflow, get_income_statement):
            out = fn("005930", "quarterly", "2024-05-10")
            self.assertIn("DART", out)
            self.assertIn("키 미설정", out)

    def test_insider_degrades_informational(self):
        out = get_insider_transactions("005930")
        self.assertIn("DART", out)
        self.assertIn("미제공", out)


@pytest.mark.unit
class KoreaFundamentalsWithKeyTests(unittest.TestCase):
    def test_balance_sheet_uses_dart_when_key_present(self):
        with patch("tradingagents.dataflows.korea.dart.dart_api_key",
                   return_value="KEY"), \
             patch("tradingagents.dataflows.korea.fundamentals.normalize_kr_ticker",
                   return_value="005930"), \
             patch("tradingagents.dataflows.korea.dart.fetch_financial_statement",
                   return_value="재무상태표 CSV"):
            out = get_balance_sheet("005930", "annual", "2024-05-10")
        self.assertIn("재무상태표 CSV", out)
