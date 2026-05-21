import copy
import unittest
from unittest.mock import patch

import pytest

import tradingagents.default_config as dc
from tradingagents.dataflows.config import set_config
from tradingagents.dataflows import interface


@pytest.mark.unit
class KoreaVendorRoutingTests(unittest.TestCase):
    def setUp(self):
        cfg = copy.deepcopy(dc.DEFAULT_CONFIG)
        cfg["data_vendors"] = {
            "core_stock_apis": "korea", "technical_indicators": "korea",
            "fundamental_data": "korea", "news_data": "korea",
        }
        set_config(cfg)

    def test_korea_in_vendor_list(self):
        self.assertIn("korea", interface.VENDOR_LIST)

    def test_route_get_stock_data_to_korea(self):
        with patch.dict(interface.VENDOR_METHODS["get_stock_data"],
                        {"korea": lambda *a, **k: "KR-OK"}):
            result = interface.route_to_vendor(
                "get_stock_data", "005930", "2024-05-08", "2024-05-10")
        self.assertEqual(result, "KR-OK")

    def test_route_get_news_to_korea(self):
        with patch.dict(interface.VENDOR_METHODS["get_news"],
                        {"korea": lambda *a, **k: "KR-NEWS"}):
            result = interface.route_to_vendor(
                "get_news", "005930", "2024-05-08", "2024-05-10")
        self.assertEqual(result, "KR-NEWS")
