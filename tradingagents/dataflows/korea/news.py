"""한국 뉴스 (네이버 금융). 종목 뉴스 + 매크로 뉴스."""

import time
from datetime import datetime, timedelta

import requests
from parsel import Selector

from ._common import normalize_kr_ticker
from ..config import get_config

_HEADERS = {"User-Agent": "Mozilla/5.0 (TradingAgents Korea vendor)"}
# news_news.naver is an AJAX endpoint that returns an empty search-form shell
# unless called with Referer + XHR headers AND the page/clusterId query params
# that the iframe in news.naver supplies.
_NEWS_URL = (
    "https://finance.naver.com/item/news_news.naver"
    "?code={code}&page=1&clusterId="
)
_NEWS_REFERER = "https://finance.naver.com/item/news.naver?code={code}"
_SEARCH_URL = "https://finance.naver.com/news/news_search.naver?q={query}"


def _fetch_html(url: str) -> str:
    resp = requests.get(url, headers=_HEADERS, timeout=10)
    resp.encoding = "euc-kr"
    resp.raise_for_status()
    return resp.text


def _fetch_item_news(code: str) -> str:
    """Item news listing via Naver's AJAX endpoint. Requires Referer + XHR."""
    headers = dict(_HEADERS)
    headers["Referer"] = _NEWS_REFERER.format(code=code)
    headers["X-Requested-With"] = "XMLHttpRequest"
    resp = requests.get(_NEWS_URL.format(code=code), headers=headers, timeout=10)
    resp.encoding = "euc-kr"
    resp.raise_for_status()
    return resp.text


def _parse_rows(html: str):
    sel = Selector(text=html)
    rows = []
    for tr in sel.css("table.type5 tr"):
        title = tr.css("td.title a::text").get()
        info = tr.css("td.info::text").get()
        date = tr.css("td.date::text").get()
        href = tr.css("td.title a::attr(href)").get()
        if not (title and date):
            continue
        rows.append((title.strip(),
                      (info or "Unknown").strip(),
                      ("https://finance.naver.com" + href) if href else "",
                      date.strip()))
    return rows


def get_news(ticker: str, start_date: str, end_date: str) -> str:
    code = normalize_kr_ticker(ticker)
    try:
        html = _fetch_item_news(code)
        rows = _parse_rows(html)
    except Exception as e:
        return f"뉴스 일시 조회 불가 ({code}): {e}"

    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)

    body = ""
    count = 0
    for title, source, link, date_str in rows:
        try:
            pub = datetime.strptime(date_str.split()[0], "%Y.%m.%d")
        except ValueError:
            pub = None
        if pub and not (start_dt <= pub <= end_dt):
            continue
        body += f"### {title} (source: {source})\n"
        if link:
            body += f"Link: {link}\n"
        body += "\n"
        count += 1

    if count == 0:
        return f"No news found for {code} between {start_date} and {end_date}"
    return f"## {code} News, from {start_date} to {end_date}:\n\n{body}"


def _search_news(query: str, limit: int):
    html = _fetch_html(_SEARCH_URL.format(query=requests.utils.quote(query)))
    return [(t, s, l, d) for (t, s, l, d) in _parse_rows(html)][:limit]


def get_global_news(curr_date: str, look_back_days=None, limit=None) -> str:
    cfg = get_config()
    look_back_days = look_back_days or cfg.get("global_news_lookback_days", 7)
    limit = limit or cfg.get("global_news_article_limit", 10)
    queries = cfg.get("global_news_queries", [])

    curr_dt = datetime.strptime(curr_date, "%Y-%m-%d")
    start_str = (curr_dt - timedelta(days=look_back_days)).strftime("%Y-%m-%d")

    seen, body, n = set(), "", 0
    for q in queries:
        try:
            for title, source, link, _date in _search_news(q, limit):
                if title in seen:
                    continue
                seen.add(title)
                body += f"### {title} (source: {source})\n"
                if link:
                    body += f"Link: {link}\n"
                body += "\n"
                n += 1
                if n >= limit:
                    break
        except Exception:
            continue
        time.sleep(0.5)  # 요청 간격 준수
        if n >= limit:
            break

    if n == 0:
        return f"No global news found for {curr_date}"
    return f"## Global Market News, from {start_str} to {curr_date}:\n\n{body}"
