import unittest
from unittest.mock import patch

import pytest

from tradingagents.dataflows.korea import dart


@pytest.mark.unit
class DownloadCorpCodeMapTests(unittest.TestCase):
    def _make_zip_bytes(self, xml: bytes) -> bytes:
        import io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("CORPCODE.xml", xml)
        return buf.getvalue()

    def test_parses_listed_companies_and_skips_unlisted(self):
        xml = ("""<?xml version="1.0" encoding="utf-8"?>
<result>
  <list><corp_code>00126380</corp_code><corp_name>삼성전자</corp_name><stock_code>005930</stock_code></list>
  <list><corp_code>00164779</corp_code><corp_name>SK하이닉스</corp_name><stock_code>000660</stock_code></list>
  <list><corp_code>00999999</corp_code><corp_name>비상장스타트업</corp_name><stock_code>     </stock_code></list>
  <list><corp_code>00888888</corp_code><corp_name>잘못된코드</corp_name><stock_code>ABCDEF</stock_code></list>
</result>""").encode("utf-8")
        from unittest.mock import MagicMock
        fake = MagicMock(content=self._make_zip_bytes(xml))
        fake.raise_for_status = MagicMock()
        with patch.dict("os.environ", {"DART_API_KEY": "k"}, clear=False), \
             patch("tradingagents.dataflows.korea.dart.requests.get", return_value=fake):
            mapping = dart._download_corp_code_map()
        self.assertEqual(mapping["005930"], "00126380")
        self.assertEqual(mapping["000660"], "00164779")
        self.assertEqual(len(mapping), 2)  # 비상장·비숫자 제외

    def test_raises_when_key_missing(self):
        with patch("tradingagents.dataflows.korea.dart.dart_api_key", return_value=None):
            with self.assertRaises(RuntimeError):
                dart._download_corp_code_map()


@pytest.mark.unit
class LoadCorpCodeMapTests(unittest.TestCase):
    def setUp(self):
        # _load_corp_code_map uses lru_cache; clear between tests.
        dart._load_corp_code_map.cache_clear()

    def test_uses_cached_json_when_present(self):
        cached = {"005930": "00126380"}
        with patch("tradingagents.dataflows.korea.dart._cache_path",
                   return_value="C:\\nonexistent\\dart_corp_codes.json"), \
             patch("os.path.exists", return_value=True), \
             patch("builtins.open"), \
             patch("json.load", return_value=cached):
            result = dart._load_corp_code_map()
        self.assertEqual(result, cached)

    def test_downloads_and_caches_when_missing(self):
        downloaded = {"005930": "00126380", "000660": "00164779"}
        with patch("tradingagents.dataflows.korea.dart._cache_path",
                   return_value="C:\\nonexistent\\dart_corp_codes.json"), \
             patch("os.path.exists", return_value=False), \
             patch("tradingagents.dataflows.korea.dart._download_corp_code_map",
                   return_value=downloaded) as dl, \
             patch("tradingagents.dataflows.korea.dart._save_cache") as sv:
            result = dart._load_corp_code_map()
        self.assertEqual(result, downloaded)
        dl.assert_called_once()
        sv.assert_called_once_with(downloaded)


@pytest.mark.unit
class FetchUsesCorpCodeMappingTests(unittest.TestCase):
    """dart.fetch_* 들이 KRX 6자리를 받으면 내부에서 DART corp_code로 변환해 요청해야 한다."""

    def _ok_resp(self, payload):
        from unittest.mock import MagicMock
        m = MagicMock()
        m.raise_for_status = MagicMock()
        m.json = lambda: payload
        return m

    def test_company_overview_translates_krx_to_dart(self):
        with patch("tradingagents.dataflows.korea.dart.dart_api_key", return_value="K"), \
             patch("tradingagents.dataflows.korea.dart.to_dart_corp_code",
                   return_value="00126380") as conv, \
             patch("tradingagents.dataflows.korea.dart.requests.get",
                   return_value=self._ok_resp({"status": "000", "corp_name": "삼성전자"})) as g:
            out = dart.fetch_company_overview("005930")
        conv.assert_called_once_with("005930")
        params = g.call_args.kwargs.get("params", {})
        self.assertEqual(params.get("corp_code"), "00126380")
        self.assertIn("삼성전자", out)

    def test_company_overview_returns_none_when_no_mapping(self):
        with patch("tradingagents.dataflows.korea.dart.dart_api_key", return_value="K"), \
             patch("tradingagents.dataflows.korea.dart.to_dart_corp_code",
                   return_value=None), \
             patch("tradingagents.dataflows.korea.dart.requests.get") as g:
            self.assertIsNone(dart.fetch_company_overview("999999"))
        g.assert_not_called()  # 매핑 없으면 네트워크 호출도 안 함

    def test_financial_statement_translates_code(self):
        with patch("tradingagents.dataflows.korea.dart.dart_api_key", return_value="K"), \
             patch("tradingagents.dataflows.korea.dart.to_dart_corp_code",
                   return_value="00126380"), \
             patch("tradingagents.dataflows.korea.dart.requests.get",
                   return_value=self._ok_resp({
                       "status": "000",
                       "list": [{"account_nm": "자산총계", "thstrm_amount": "100"}],
                   })) as g:
            out = dart.fetch_financial_statement("005930", "annual", "2024-05-10")
        params = g.call_args.kwargs.get("params", {})
        self.assertEqual(params.get("corp_code"), "00126380")
        self.assertIn("자산총계", out)


@pytest.mark.unit
class ToDartCorpCodeTests(unittest.TestCase):
    def test_returns_dart_corp_code_for_known_krx_code(self):
        with patch("tradingagents.dataflows.korea.dart._load_corp_code_map",
                   return_value={"005930": "00126380", "000660": "00164779"}):
            self.assertEqual(dart.to_dart_corp_code("005930"), "00126380")
            self.assertEqual(dart.to_dart_corp_code("000660"), "00164779")

    def test_returns_none_for_unmapped_code(self):
        with patch("tradingagents.dataflows.korea.dart._load_corp_code_map",
                   return_value={"005930": "00126380"}):
            self.assertIsNone(dart.to_dart_corp_code("999999"))

    def test_returns_none_when_map_load_fails(self):
        with patch("tradingagents.dataflows.korea.dart._load_corp_code_map",
                   side_effect=Exception("network/key error")):
            self.assertIsNone(dart.to_dart_corp_code("005930"))
