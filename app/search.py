"""Web searches: DuckDuckGo, and Serper, Brave or Tavily with your own key."""
import json
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from lxml import html as lx

from .netguard import FetchError, fetch


def _duck(q, n, recent, key, region="wt-wt"):
    """DuckDuckGo's simple results page. If it asks for a human check, we stop; we never try to get around it."""
    raw = fetch("https://html.duckduckgo.com/html/?" + urlencode(
        {"q": q, "kl": region, **({"df": "w"} if recent else {})}))[0]
    if b"anomaly" in raw or b"captcha" in raw.lower():
        raise FetchError("wants a human check", 429)
    return parse_duck(raw)


def parse_duck(raw):
    out = []
    for box in lx.fromstring(raw).xpath('//div[contains(concat(" ",@class," ")," result ")]'):
        a = box.xpath('.//a[contains(@class,"result__a")]')
        if not a or "result--ad" in box.get("class", ""):
            continue
        u = urljoin("https://duckduckgo.com/", a[0].get("href", ""))
        p = urlsplit(u)
        if p.hostname == "duckduckgo.com":
            u = parse_qs(p.query).get("uddg", [""])[0] if p.path == "/l/" else ""
        note = box.xpath('.//*[contains(@class,"result__snippet")]')
        out.append((u, a[0].text_content(), note[0].text_content() if note else ""))
    return out


def _json(url, headers, body=None):
    h = {"Accept": "application/json", **headers}
    if body is None:
        return json.loads(fetch(url, headers=h)[0])
    return json.loads(fetch(url, headers={**h, "Content-Type": "application/json"}, body=json.dumps(body).encode())[0])


def _rows(items, url, title, text):
    return [(r.get(url), r.get(title), r.get(text)) for r in items or [] if isinstance(r, dict)]


def _brave(q, n, recent, key):
    d = _json("https://api.search.brave.com/res/v1/web/search?" + urlencode(
        {"q": q, "count": n, "text_decorations": "false", **({"freshness": "pw"} if recent else {})}),
        {"X-Subscription-Token": key})
    return _rows(d.get("web", {}).get("results"), "url", "title", "description")


def _serper(q, n, recent, key):
    d = _json("https://google.serper.dev/search", {"X-API-KEY": key},
              {"q": q, "num": n, **({"tbs": "qdr:w"} if recent else {})})
    return _rows(d.get("organic"), "link", "title", "snippet")


def _tavily(q, n, recent, key):
    d = _json("https://api.tavily.com/search", {},
              {"api_key": key, "query": q, "max_results": n, "search_depth": "basic",
               **({"topic": "news", "days": 7} if recent else {})})
    return _rows(d.get("results"), "url", "title", "content")


CALLS = {"duckduckgo": _duck, "brave": _brave, "serper": _serper, "tavily": _tavily}
