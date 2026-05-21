import copy
import unittest

import pytest

import tradingagents.default_config as dc
from tradingagents.dataflows import config as cfg_mod
from tradingagents.dataflows.config import set_config
from tradingagents.agents.utils.agent_utils import get_language_instruction


@pytest.mark.smoke
class KoreaSmokeTests(unittest.TestCase):
    def setUp(self):
        cfg_mod._config = None
        cfg_mod.initialize_config()
        set_config(copy.deepcopy(dc.DEFAULT_CONFIG))

    def test_korean_language_directive_active(self):
        directive = get_language_instruction()
        self.assertIn("Korean", directive)
