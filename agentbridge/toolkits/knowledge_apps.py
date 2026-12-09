"""Apps that need no sign-in: Wikipedia, Currency, Crypto, Public holidays, Dictionary, arXiv and Web reader."""
import html
import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

from .base import Toolkit, ToolError, http, s, i


def _clamp(v, lo, hi, default):
    try:
        return max(lo, min(int(v), hi))
    except (TypeError, ValueError):
        return default


# ---------------- Wikipedia ----------------
wikipedia = Toolkit(
    "wikipedia", "Wikipedia", "Search Wikipedia and read article summaries.",
    "#636466", {"type": "none"}, "https://www.mediawiki.org/wiki/API:Main_page")


def _wiki_base(lang):
    lang = (lang or "en").lower()
    if not re.fullmatch(r"[a-z]{2,3}(-[a-z]+)?", lang):
        raise ToolError("Language must be a code like 'en', 'hi' or 'de'")
    return f"https://{lang}.wikipedia.org"


@wikipedia.tool("WIKIPEDIA_SEARCH", "Search Wikipedia articles by keyword.",
                {"query": s("Search text"), "limit": i("Max results (1-20)", default=5),
                 "lang": s("Language code", default="en")}, ["query"])
def wiki_search(args, creds):
    data = http("GET", _wiki_base(args.get("lang")) + "/w/api.php", params={
        "action": "query", "list": "search", "srsearch": args["query"], "format": "json",
        "srlimit": _clamp(args.get("limit"), 1, 20, 5)})
    return [{"title": r["title"], "snippet": html.unescape(re.sub(r"<[^>]+>", "", r.get("snippet", ""))),
             "words": r.get("wordcount")} for r in data.get("query", {}).get("search", [])]


@wikipedia.tool("WIKIPEDIA_GET_SUMMARY", "Get the summary of a Wikipedia article.",
                {"title": s("Exact article title, e.g. 'Ahmedabad'"), "lang": s("Language code", default="en")},
                ["title"])
def wiki_summary(args, creds):
    title = urllib.parse.quote(args["title"].strip().replace(" ", "_"), safe="")
    d = http("GET", _wiki_base(args.get("lang")) + f"/api/rest_v1/page/summary/{title}")
    return {"title": d.get("title"), "description": d.get("description"), "summary": d.get("extract"),
            "url": d.get("content_urls", {}).get("desktop", {}).get("page")}


# ---------------- Currency ----------------
currency = Toolkit(
    "currency", "Currency", "Live and historical exchange rates from the European Central Bank.",
    "#16a34a", {"type": "none"}, "https://frankfurter.dev/")

FX = "https://api.frankfurter.dev/v1"


@currency.tool("CURRENCY_CONVERT", "Convert an amount between currencies at today's rate.",
               {"amount": {"type": "number", "description": "Amount to convert", "default": 1},
                "from": s("Currency code, e.g. USD"), "to": s("One or more codes, comma separated, e.g. INR,EUR")},
               ["from", "to"])
def fx_convert(args, creds):
    d = http("GET", f"{FX}/latest", params={"amount": args.get("amount", 1),
                                            "base": args["from"].upper(), "symbols": args["to"].upper()})
    return {"amount": d["amount"], "from": d["base"], "date": d["date"], "result": d["rates"]}


@currency.tool("CURRENCY_HISTORICAL_RATE", "Exchange rates on a past date.",
               {"date": s("Date as YYYY-MM-DD"), "from": s("Base currency code"),
                "to": s("Codes, comma separated")}, ["date", "from"])
def fx_history(args, creds):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args["date"]):
        raise ToolError("Date must look like 2024-01-31")
    d = http("GET", f"{FX}/{args['date']}", params={"base": args["from"].upper(),
                                                     "symbols": (args.get("to") or "").upper() or None})
    return {"from": d["base"], "date": d["date"], "rates": d["rates"]}


@currency.tool("CURRENCY_LIST", "List supported currency codes and names.")
def fx_list(args, creds):
    return http("GET", f"{FX}/currencies")


# ---------------- Crypto ----------------
crypto = Toolkit(
    "crypto", "Crypto prices", "Cryptocurrency prices and market data (CoinGecko). Read-only.",
    "#8dc63f", {"type": "none"}, "https://docs.coingecko.com/")

CG = "https://api.coingecko.com/api/v3"


@crypto.tool("CRYPTO_GET_PRICE", "Current price and 24h change of one or more coins.",
             {"coins": s("CoinGecko ids, comma separated, e.g. bitcoin,ethereum"),
              "currency": s("Fiat currency, e.g. usd or inr", default="usd")}, ["coins"])
def cg_price(args, creds):
    vs = (args.get("currency") or "usd").lower()
    d = http("GET", f"{CG}/simple/price", params={"ids": args["coins"].lower().replace(" ", ""),
                                                  "vs_currencies": vs, "include_24hr_change": "true",
                                                  "include_market_cap": "true"})
    if not d:
        raise ToolError("No coins found. Use CRYPTO_SEARCH to find the right id.")
    return {coin: {"price": v.get(vs), "change_24h_pct": v.get(f"{vs}_24h_change"),
                   "market_cap": v.get(f"{vs}_market_cap")} for coin, v in d.items()}


@crypto.tool("CRYPTO_SEARCH", "Find a coin's id by name or symbol.", {"query": s("Name or symbol")}, ["query"])
def cg_search(args, creds):
    d = http("GET", f"{CG}/search", params={"query": args["query"]})
    return [{"id": c["id"], "name": c["name"], "symbol": c["symbol"], "rank": c.get("market_cap_rank")}
            for c in d.get("coins", [])[:10]]


@crypto.tool("CRYPTO_TOP_COINS", "Top coins by market cap.",
             {"limit": i("How many (1-50)", default=10), "currency": s("Fiat currency", default="usd")})
def cg_top(args, creds):
    d = http("GET", f"{CG}/coins/markets", params={"vs_currency": (args.get("currency") or "usd").lower(),
                                                   "order": "market_cap_desc",
                                                   "per_page": _clamp(args.get("limit"), 1, 50, 10), "page": 1})
    return [{"id": c["id"], "name": c["name"], "price": c["current_price"],
             "change_24h_pct": c.get("price_change_percentage_24h"), "market_cap": c.get("market_cap")} for c in d]


# ---------------- Public holidays ----------------
holidays = Toolkit(
    "holidays", "Public holidays", "Public holidays for 100+ countries (Nager.Date).",
    "#2563eb", {"type": "none"}, "https://date.nager.at/")

NAGER = "https://date.nager.at/api/v3"


def _code(c):
    c = (c or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", c):
        raise ToolError("Use a 2-letter country code, e.g. US, GB, DE. HOLIDAYS_LIST_COUNTRIES lists them all.")
    return c


def _hol(h):
    return {"date": h["date"], "name": h["name"], "local_name": h["localName"], "types": h.get("types")}


@holidays.tool("HOLIDAYS_GET", "Public holidays in a country for a year.",
               {"country": s("2-letter country code, e.g. US"), "year": i("Year, e.g. 2026")}, ["country"])
def hol_year(args, creds):
    from datetime import date
    year = _clamp(args.get("year"), 1975, 2075, date.today().year)
    d = http("GET", f"{NAGER}/PublicHolidays/{year}/{_code(args['country'])}")
    if not d:
        raise ToolError("No holiday data for that country. HOLIDAYS_LIST_COUNTRIES lists supported ones.")
    return [_hol(h) for h in d]


@holidays.tool("HOLIDAYS_NEXT", "The next public holidays in a country (coming 365 days).",
               {"country": s("2-letter country code")}, ["country"])
def hol_next(args, creds):
    d = http("GET", f"{NAGER}/NextPublicHolidays/{_code(args['country'])}")
    if not d:
        raise ToolError("No holiday data for that country. HOLIDAYS_LIST_COUNTRIES lists supported ones.")
    return [_hol(h) for h in d]


@holidays.tool("HOLIDAYS_LIST_COUNTRIES", "Countries with holiday data, and their codes.")
def hol_countries(args, creds):
    return http("GET", f"{NAGER}/AvailableCountries")


# ---------------- Dictionary ----------------
dictionary = Toolkit(
    "dictionary", "Dictionary", "English definitions, examples, synonyms and pronunciation.",
    "#a855f7", {"type": "none"}, "https://dictionaryapi.dev/")


@dictionary.tool("DICTIONARY_DEFINE", "Define an English word.", {"word": s("The word")}, ["word"])
def dict_define(args, creds):
    word = urllib.parse.quote(args["word"].strip().lower(), safe="")
    try:
        d = http("GET", f"https://api.dictionaryapi.dev/api/v2/entries/en/{word}")
    except ToolError as e:
        if "404" in str(e):
            raise ToolError(f"No definition found for '{args['word']}'")
        raise
    e = d[0]
    return {"word": e["word"], "phonetic": e.get("phonetic"),
            "meanings": [{"part_of_speech": m["partOfSpeech"],
                          "definitions": [{"definition": x["definition"], "example": x.get("example")}
                                          for x in m["definitions"][:3]],
                          "synonyms": m.get("synonyms", [])[:8]} for m in e["meanings"]]}


# ---------------- arXiv ----------------
arxiv = Toolkit(
    "arxiv", "arXiv", "Search scientific papers on arXiv.", "#b31b1b", {"type": "none"},
    "https://info.arxiv.org/help/api/")

ATOM = "{http://www.w3.org/2005/Atom}"


@arxiv.tool("ARXIV_SEARCH", "Search arXiv papers, newest first.",
            {"query": s("Search text, e.g. 'large language model agents'"), "limit": i("1-20", default=5)},
            ["query"])
def arxiv_search(args, creds):
    raw = http("GET", "https://export.arxiv.org/api/query", params={
        "search_query": "all:" + args["query"], "max_results": _clamp(args.get("limit"), 1, 20, 5),
        "sortBy": "submittedDate", "sortOrder": "descending"})
    root = ET.fromstring(raw if isinstance(raw, str) else "")
    out = []
    for e in root.findall(f"{ATOM}entry"):
        t = lambda tag: " ".join((e.findtext(f"{ATOM}{tag}") or "").split())  # noqa: E731
        out.append({"title": t("title"), "published": t("published")[:10],
                    "authors": [a.findtext(f"{ATOM}name") for a in e.findall(f"{ATOM}author")][:6],
                    "summary": t("summary")[:800], "url": t("id")})
    return out


# ---------------- Web reader ----------------
web = Toolkit(
    "web", "Web reader", "Read the text of any public web page.", "#0f172a", {"type": "none"})


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}

    def __init__(self):
        super().__init__()
        self.parts, self.title, self._skip, self._in_title, self.links = [], "", 0, False, []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        if tag == "title" and not self.title:
            self._in_title = True
        if tag == "a" and len(self.links) < 50:
            href = dict(attrs).get("href")
            if href and href.startswith("http"):
                self.links.append(href)
        if tag in ("p", "br", "li", "h1", "h2", "h3", "h4", "tr", "div"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def _public_url(url):
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ToolError("Only http(s) URLs are allowed")
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except socket.gaierror:
        raise ToolError(f"Can't resolve {p.hostname}")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ToolError("That address is not on the public internet")
    return url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


@web.tool("WEB_READ_PAGE", "Fetch a web page and return its title and readable text.",
          {"url": s("Full URL, e.g. https://example.com"), "max_chars": i("Max characters of text", default=8000)},
          ["url"])
def web_read(args, creds):
    url, opener = args["url"].strip(), urllib.request.build_opener(_NoRedirect)
    for _ in range(4):
        req = urllib.request.Request(_public_url(url), headers={"User-Agent": "Mozilla/5.0 AgentBridge/0.1"})
        try:
            with opener.open(req, timeout=15) as r:
                ctype = r.headers.get("Content-Type", "")
                body = r.read(2_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
                break
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                url = urllib.parse.urljoin(url, e.headers["Location"])
                continue
            raise ToolError(f"HTTP {e.code} from {urllib.parse.urlparse(url).netloc}")
        except urllib.error.URLError as e:
            raise ToolError(f"Network error: {e.reason}")
    else:
        raise ToolError("Too many redirects")
    limit = _clamp(args.get("max_chars"), 200, 50000, 8000)
    if "html" not in ctype:
        return {"url": url, "content_type": ctype, "text": body[:limit]}
    p = _Text()
    p.feed(body)
    text = re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t\r\f\v]+", " ", "".join(p.parts))).strip()
    return {"url": url, "title": " ".join(p.title.split()), "text": text[:limit],
            "truncated": len(text) > limit, "links": p.links[:20]}
