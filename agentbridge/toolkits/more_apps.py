"""More apps.

No sign-in: Utilities (computed locally), Open Library, NASA, QR codes, IP lookup, World time.
Token apps: HubSpot, Asana, SendGrid, Twilio, Shopify, Zendesk, Mailchimp.
"""
import ast
import base64
import hashlib
import math
import operator
import re
import secrets
import string
import urllib.parse
import uuid

from .base import Toolkit, ToolError, http, s, i


def _clamp(v, lo, hi, default):
    try:
        return max(lo, min(int(v), hi))
    except (TypeError, ValueError):
        return default


def _field(name, label, help_text):
    return {"name": name, "label": label, "help": help_text}


def _basic(user, pw):
    return "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()


# ============================ Utilities (no network) ============================
utilities = Toolkit("utilities", "Utilities", "Math, hashing, encoding, IDs, passwords, units and text stats. Runs on the server, no network.",
                    "#475569", {"type": "none"})

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"sqrt": math.sqrt, "log": math.log, "log10": math.log10, "sin": math.sin, "cos": math.cos,
          "tan": math.tan, "abs": abs, "round": round, "min": min, "max": max, "floor": math.floor, "ceil": math.ceil}
_CONSTS = {"pi": math.pi, "e": math.e}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ToolError("Exponent too large")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ToolError("Only numbers, + - * / // % **, parentheses, pi, e and sqrt/log/sin/cos/tan/abs/round/min/max/floor/ceil are allowed")


@utilities.tool("UTILS_CALCULATE", "Evaluate a math expression exactly, e.g. '(1250*1.18)/12' or 'sqrt(2)*pi'.",
                {"expression": s("The expression")}, ["expression"])
def u_calc(args, creds):
    expr = args["expression"].replace("^", "**")
    if len(expr) > 300:
        raise ToolError("Expression too long")
    try:
        value = _eval(ast.parse(expr, mode="eval"))
    except (SyntaxError, ZeroDivisionError, ValueError, OverflowError) as e:
        raise ToolError(f"Can't evaluate that: {e}")
    return {"expression": args["expression"], "result": value}


@utilities.tool("UTILS_HASH", "Hash text with md5, sha1, sha256 or sha512.",
                {"text": s("Text to hash"), "algorithm": s("md5, sha1, sha256 or sha512", default="sha256")}, ["text"])
def u_hash(args, creds):
    algo = (args.get("algorithm") or "sha256").lower()
    if algo not in ("md5", "sha1", "sha256", "sha512"):
        raise ToolError("algorithm must be md5, sha1, sha256 or sha512")
    return {"algorithm": algo, "hex": hashlib.new(algo, args["text"].encode()).hexdigest()}


@utilities.tool("UTILS_BASE64", "Base64-encode or decode text.",
                {"text": s("Input"), "mode": s("encode or decode", default="encode")}, ["text"])
def u_b64(args, creds):
    if (args.get("mode") or "encode") == "decode":
        try:
            return {"result": base64.b64decode(args["text"] + "=" * (-len(args["text"]) % 4)).decode("utf-8", "replace")}
        except ValueError:
            raise ToolError("That isn't valid base64")
    return {"result": base64.b64encode(args["text"].encode()).decode()}


@utilities.tool("UTILS_GENERATE_ID", "Generate UUIDs.", {"count": i("1-50", default=1)})
def u_uuid(args, creds):
    return {"ids": [str(uuid.uuid4()) for _ in range(_clamp(args.get("count"), 1, 50, 1))]}


@utilities.tool("UTILS_GENERATE_PASSWORD", "Generate a strong random password.",
                {"length": i("8-128", default=20), "symbols": {"type": "boolean", "description": "Include symbols", "default": True}})
def u_password(args, creds):
    n = _clamp(args.get("length"), 8, 128, 20)
    alphabet = string.ascii_letters + string.digits + ("!@#$%^&*-_=+?" if args.get("symbols", True) else "")
    return {"password": "".join(secrets.choice(alphabet) for _ in range(n)), "length": n}


_UNITS = {  # factor to the base unit of the group
    "length": {"mm": .001, "cm": .01, "m": 1, "km": 1000, "in": .0254, "ft": .3048, "yd": .9144, "mi": 1609.344},
    "mass": {"mg": 1e-6, "g": .001, "kg": 1, "t": 1000, "oz": .028349523125, "lb": .45359237},
    "volume": {"ml": .001, "l": 1, "gal": 3.785411784, "qt": .946352946, "cup": .2365882365, "floz": .0295735295625},
    "data": {"b": 1, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12, "kib": 1024, "mib": 1024 ** 2, "gib": 1024 ** 3},
    "time": {"s": 1, "min": 60, "h": 3600, "day": 86400, "week": 604800},
}


@utilities.tool("UTILS_CONVERT_UNITS", "Convert between units: length (mm cm m km in ft yd mi), mass (mg g kg t oz lb), "
                "volume (ml l gal qt cup floz), data (b kb mb gb tb kib mib gib), time (s min h day week), "
                "temperature (c f k).",
                {"value": {"type": "number", "description": "Amount"}, "from_unit": s("e.g. km"), "to_unit": s("e.g. mi")},
                ["value", "from_unit", "to_unit"])
def u_units(args, creds):
    try:
        v = float(args["value"])
    except (TypeError, ValueError):
        raise ToolError("value must be a number")
    a, b = args["from_unit"].lower().strip(), args["to_unit"].lower().strip()
    temps = {"c", "f", "k"}
    if a in temps and b in temps:
        c = v if a == "c" else (v - 32) * 5 / 9 if a == "f" else v - 273.15
        out = c if b == "c" else c * 9 / 5 + 32 if b == "f" else c + 273.15
        return {"value": v, "from": a, "to": b, "result": round(out, 6)}
    for group, table in _UNITS.items():
        if a in table and b in table:
            return {"value": v, "from": a, "to": b, "group": group, "result": round(v * table[a] / table[b], 10)}
    raise ToolError("Those units can't be converted into each other")


@utilities.tool("UTILS_TEXT_STATS", "Count words, characters, sentences and estimate reading time.",
                {"text": s("Text")}, ["text"])
def u_text(args, creds):
    t = args["text"]
    words = re.findall(r"\b\w+\b", t)
    return {"characters": len(t), "characters_no_spaces": len(re.sub(r"\s", "", t)), "words": len(words),
            "sentences": len([x for x in re.split(r"[.!?]+", t) if x.strip()]),
            "paragraphs": len([p for p in t.split("\n\n") if p.strip()]),
            "reading_time_minutes": round(len(words) / 230, 1)}


# ============================ Open Library ============================
openlibrary = Toolkit("openlibrary", "Open Library", "Search millions of books and look up editions by ISBN.", "#7c5c3b",
                      {"type": "none"}, "https://openlibrary.org/developers/api")


@openlibrary.tool("OPENLIBRARY_SEARCH", "Search books by title, author or subject.",
                  {"query": s("e.g. 'atomic habits' or 'author:tolkien'"), "limit": i("1-20", default=8)}, ["query"])
def ol_search(args, creds):
    d = http("GET", "https://openlibrary.org/search.json",
             params={"q": args["query"], "limit": _clamp(args.get("limit"), 1, 20, 8),
                     "fields": "key,title,author_name,first_publish_year,isbn,number_of_pages_median,subject"})
    return [{"title": x.get("title"), "authors": x.get("author_name", [])[:3],
             "first_published": x.get("first_publish_year"), "pages": x.get("number_of_pages_median"),
             "isbn": (x.get("isbn") or [None])[0], "subjects": (x.get("subject") or [])[:5],
             "url": "https://openlibrary.org" + x["key"]} for x in d.get("docs", [])]


@openlibrary.tool("OPENLIBRARY_GET_BY_ISBN", "Get a book edition by ISBN-10 or ISBN-13.",
                  {"isbn": s("ISBN")}, ["isbn"])
def ol_isbn(args, creds):
    isbn = re.sub(r"[^0-9Xx]", "", args["isbn"])
    if len(isbn) not in (10, 13):
        raise ToolError("ISBN must have 10 or 13 digits")
    d = http("GET", "https://openlibrary.org/api/books", params={"bibkeys": f"ISBN:{isbn}", "format": "json", "jscmd": "data"})
    b = (d or {}).get(f"ISBN:{isbn}")
    if not b:
        raise ToolError("No book found for that ISBN")
    return {"title": b.get("title"), "subtitle": b.get("subtitle"), "authors": [a["name"] for a in b.get("authors", [])],
            "publishers": [p["name"] for p in b.get("publishers", [])], "publish_date": b.get("publish_date"),
            "pages": b.get("number_of_pages"), "cover": (b.get("cover") or {}).get("medium"), "url": b.get("url")}


# ============================ NASA ============================
nasa = Toolkit("nasa", "NASA", "Astronomy Picture of the Day and near-Earth asteroids from NASA's open APIs.", "#0b3d91",
               {"type": "none"}, "https://api.nasa.gov/")


def _nasa_key():
    import os
    return os.environ.get("NASA_API_KEY", "DEMO_KEY")


def _nasa(path, params):
    try:
        return http("GET", "https://api.nasa.gov/" + path, params=dict(params, api_key=_nasa_key()))
    except ToolError as e:
        if "HTTP 429" in str(e):
            raise ToolError("NASA's shared demo key hit its hourly limit. Add a free NASA_API_KEY from api.nasa.gov.")
        if "HTTP 5" in str(e):
            raise ToolError("NASA's service is having trouble right now. Try again in a few minutes.")
        raise


@nasa.tool("NASA_PICTURE_OF_THE_DAY", "NASA's Astronomy Picture of the Day, with its explanation.",
           {"date": s("YYYY-MM-DD, default today")})
def nasa_apod(args, creds):
    d = _nasa("planetary/apod", {"date": args.get("date") or None})
    return {k: d.get(k) for k in ("date", "title", "explanation", "url", "hdurl", "media_type", "copyright")}


@nasa.tool("NASA_NEAR_EARTH_ASTEROIDS", "Asteroids passing close to Earth on a given day.",
           {"date": s("YYYY-MM-DD")}, ["date"])
def nasa_neo(args, creds):
    d = _nasa("neo/rest/v1/feed", {"start_date": args["date"], "end_date": args["date"]})
    out = []
    for day in d.get("near_earth_objects", {}).values():
        for a in day:
            ca = (a.get("close_approach_data") or [{}])[0]
            out.append({"name": a["name"], "hazardous": a["is_potentially_hazardous_asteroid"],
                        "diameter_m": round(a["estimated_diameter"]["meters"]["estimated_diameter_max"]),
                        "miss_distance_km": round(float(ca.get("miss_distance", {}).get("kilometers", 0))),
                        "speed_kmh": round(float(ca.get("relative_velocity", {}).get("kilometers_per_hour", 0)))})
    return sorted(out, key=lambda x: x["miss_distance_km"])


# ============================ QR codes ============================
qrcode = Toolkit("qrcode", "QR codes", "Turn any text or link into a QR code image.", "#111827", {"type": "none"},
                 "https://goqr.me/api/")


@qrcode.tool("QRCODE_CREATE", "Create a QR code image URL for text or a link.",
             {"data": s("Text or URL to encode"), "size": i("Pixels, 100-1000", default=300)}, ["data"])
def qr_create(args, creds):
    if len(args["data"]) > 900:
        raise ToolError("Text is too long for a QR code (max 900 characters)")
    n = _clamp(args.get("size"), 100, 1000, 300)
    url = "https://api.qrserver.com/v1/create-qr-code/?" + urllib.parse.urlencode({"data": args["data"], "size": f"{n}x{n}"})
    return {"image_url": url, "size": n, "markdown": f"![QR code]({url})"}


# ============================ IP lookup ============================
iplookup = Toolkit("iplookup", "IP lookup", "Find the country, city, network and time zone of an IP address.", "#0e7490",
                   {"type": "none"}, "https://ipinfo.io/developers")


@iplookup.tool("IPLOOKUP_GET", "Look up where an IP address is located.", {"ip": s("IPv4 or IPv6 address")}, ["ip"])
def ip_get(args, creds):
    import ipaddress
    try:
        ip = ipaddress.ip_address(args["ip"].strip())
    except ValueError:
        raise ToolError("That isn't a valid IP address")
    if not ip.is_global:
        raise ToolError("That is a private or reserved address")
    d = http("GET", f"https://ipinfo.io/{ip}/json")
    if not isinstance(d, dict) or d.get("bogon") or "error" in d:
        raise ToolError("Lookup failed for that address")
    lat, _, lon = (d.get("loc") or ",").partition(",")
    return {"ip": d.get("ip"), "hostname": d.get("hostname"), "country": d.get("country"), "region": d.get("region"),
            "city": d.get("city"), "postal": d.get("postal"), "latitude": float(lat) if lat else None,
            "longitude": float(lon) if lon else None, "network": d.get("org"), "timezone": d.get("timezone")}


# ============================ World time ============================
worldtime = Toolkit("worldtime", "World time", "Current time in any time zone, and time-zone conversion.", "#9333ea",
                    {"type": "none"}, "https://timeapi.io/")


def _zone(name):
    """A ZoneInfo, or None when this machine has no time-zone database (then we ask timeapi.io)."""
    try:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    except ImportError:
        return None
    try:
        return ZoneInfo(name.strip())
    except ZoneInfoNotFoundError:
        try:
            ZoneInfo("UTC")
        except ZoneInfoNotFoundError:
            return None  # no tz database at all
        raise ToolError(f"Unknown time zone: {name}. Use an IANA name like Asia/Kolkata.")
    except ValueError:
        raise ToolError(f"Unknown time zone: {name}")


@worldtime.tool("WORLDTIME_NOW", "Current date and time in an IANA time zone.",
                {"timezone": s("e.g. Asia/Kolkata, America/New_York, Europe/London")}, ["timezone"])
def wt_now(args, creds):
    import datetime as _dt
    z = _zone(args["timezone"])
    if z:
        now = _dt.datetime.now(z)
        return {"timezone": args["timezone"].strip(), "datetime": now.strftime("%Y-%m-%d %H:%M:%S"),
                "day_of_week": now.strftime("%A"), "utc_offset": now.strftime("%z"), "dst_active": bool(now.dst())}
    d = http("GET", "https://timeapi.io/api/time/current/zone", params={"timeZone": args["timezone"].strip()})
    if not isinstance(d, dict) or "dateTime" not in d:
        raise ToolError(f"Unknown time zone: {args['timezone']}")
    return {"timezone": d.get("timeZone"), "datetime": d["dateTime"][:19].replace("T", " "),
            "day_of_week": d.get("dayOfWeek"), "dst_active": d.get("dstActive")}


@worldtime.tool("WORLDTIME_CONVERT", "Convert a date and time from one time zone to another.",
                {"datetime": s("YYYY-MM-DD HH:MM[:SS]"), "from_timezone": s("e.g. Asia/Kolkata"),
                 "to_timezone": s("e.g. America/New_York")}, ["datetime", "from_timezone", "to_timezone"])
def wt_convert(args, creds):
    import datetime as _dt
    dt = args["datetime"].strip().replace("T", " ")
    if len(dt) == 16:
        dt += ":00"
    try:
        naive = _dt.datetime.strptime(dt, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        raise ToolError("datetime must look like 2026-12-07 09:30")
    zf, zt = _zone(args["from_timezone"]), _zone(args["to_timezone"])
    if zf and zt:
        out = naive.replace(tzinfo=zf).astimezone(zt)
        return {"from": f"{dt} {args['from_timezone']}", "to": f"{out:%Y-%m-%d %H:%M:%S} {args['to_timezone']}",
                "day_of_week": out.strftime("%A")}
    d = http("POST", "https://timeapi.io/api/conversion/converttimezone",
             body={"fromTimeZone": args["from_timezone"], "dateTime": dt, "toTimeZone": args["to_timezone"],
                   "dstAmbiguity": ""})
    r = (d or {}).get("conversionResult") or {}
    if not r:
        raise ToolError("Conversion failed. Check the time zone names.")
    return {"from": f"{dt} {args['from_timezone']}", "to": f"{r.get('dateTime', '')[:19].replace('T', ' ')} {args['to_timezone']}",
            "day_of_week": r.get("dayOfWeek")}


# ============================ HubSpot ============================
hubspot = Toolkit("hubspot", "HubSpot", "CRM contacts, companies and deals.", "#ff7a59",
                  {"type": "api_key", "fields": [_field("token", "Private app access token (pat-...)",
                                                        "HubSpot → Settings → Integrations → Private apps → Create, with CRM scopes.")]},
                  "https://developers.hubspot.com/docs/api/crm/contacts")


def _hs(creds, method, path, params=None, body=None):
    return http(method, "https://api.hubapi.com/" + path, {"Authorization": f"Bearer {creds['token']}"}, params, body)


@hubspot.tool("HUBSPOT_SEARCH_CONTACTS", "Search contacts by name, email or company.",
              {"query": s("Search text"), "limit": i("1-50", default=10)}, ["query"])
def hs_search(args, creds):
    d = _hs(creds, "POST", "crm/v3/objects/contacts/search", body={
        "query": args["query"], "limit": _clamp(args.get("limit"), 1, 50, 10),
        "properties": ["firstname", "lastname", "email", "company", "phone", "lifecyclestage"]})
    return [dict(id=x["id"], **x["properties"]) for x in d.get("results", [])]


@hubspot.tool("HUBSPOT_CREATE_CONTACT", "Create a contact.",
              {"email": s("Email"), "firstname": s("First name"), "lastname": s("Last name"), "company": s("Company"),
               "phone": s("Phone")}, ["email"])
def hs_create(args, creds):
    props = {k: v for k, v in args.items() if v}
    d = _hs(creds, "POST", "crm/v3/objects/contacts", body={"properties": props})
    return {"id": d["id"], "properties": d.get("properties")}


@hubspot.tool("HUBSPOT_LIST_DEALS", "List recent deals with stage and amount.", {"limit": i("1-50", default=20)})
def hs_deals(args, creds):
    d = _hs(creds, "GET", "crm/v3/objects/deals",
            {"limit": _clamp(args.get("limit"), 1, 50, 20), "properties": "dealname,amount,dealstage,closedate"})
    return [dict(id=x["id"], **x["properties"]) for x in d.get("results", [])]


# ============================ Asana ============================
asana = Toolkit("asana", "Asana", "Tasks and projects in Asana.", "#f06a6a",
                {"type": "api_key", "fields": [_field("token", "Personal access token",
                                                      "Asana → Profile → Settings → Apps → Developer apps → Create new token.")]},
                "https://developers.asana.com/reference/rest-api-reference")


def _asana(creds, method, path, params=None, body=None):
    d = http(method, "https://app.asana.com/api/1.0/" + path, {"Authorization": f"Bearer {creds['token']}"}, params, body)
    return d.get("data") if isinstance(d, dict) else d


@asana.tool("ASANA_LIST_WORKSPACES", "List workspaces (you need a workspace id for other tools).")
def as_ws(args, creds):
    return _asana(creds, "GET", "workspaces")


@asana.tool("ASANA_LIST_MY_TASKS", "List incomplete tasks assigned to me in a workspace.",
            {"workspace_id": s("From ASANA_LIST_WORKSPACES"), "limit": i("1-100", default=25)}, ["workspace_id"])
def as_tasks(args, creds):
    return _asana(creds, "GET", "tasks", {"assignee": "me", "workspace": args["workspace_id"], "completed_since": "now",
                                          "limit": _clamp(args.get("limit"), 1, 100, 25),
                                          "opt_fields": "name,due_on,permalink_url,projects.name"})


@asana.tool("ASANA_CREATE_TASK", "Create a task assigned to me.",
            {"workspace_id": s("Workspace id"), "name": s("Task name"), "notes": s("Description"),
             "due_on": s("YYYY-MM-DD")}, ["workspace_id", "name"])
def as_create(args, creds):
    data = {"workspace": args["workspace_id"], "name": args["name"], "assignee": "me"}
    if args.get("notes"):
        data["notes"] = args["notes"]
    if args.get("due_on"):
        data["due_on"] = args["due_on"]
    t = _asana(creds, "POST", "tasks", body={"data": data})
    return {"id": t["gid"], "url": t.get("permalink_url")}


# ============================ SendGrid ============================
sendgrid = Toolkit("sendgrid", "SendGrid", "Send transactional email through SendGrid.", "#1a82e2",
                   {"type": "api_key", "fields": [
                       _field("token", "API key (SG....)", "SendGrid → Settings → API Keys → Create (Mail Send permission)."),
                       _field("from_email", "Verified sender email", "A sender you verified in SendGrid → Sender Authentication.")]},
                   "https://www.twilio.com/docs/sendgrid/api-reference/mail-send/mail-send")


@sendgrid.tool("SENDGRID_SEND_EMAIL", "Send an email.",
               {"to": s("Recipient email"), "subject": s("Subject"), "text": s("Plain-text body"),
                "html": s("Optional HTML body")}, ["to", "subject", "text"])
def sg_send(args, creds):
    content = [{"type": "text/plain", "value": args["text"]}]
    if args.get("html"):
        content.append({"type": "text/html", "value": args["html"]})
    http("POST", "https://api.sendgrid.com/v3/mail/send", {"Authorization": f"Bearer {creds['token']}"},
         body={"personalizations": [{"to": [{"email": args["to"]}]}], "from": {"email": creds["from_email"]},
               "subject": args["subject"], "content": content})
    return {"sent": True, "to": args["to"]}


# ============================ Twilio ============================
twilio = Toolkit("twilio", "Twilio", "Send SMS and list recent messages.", "#f22f46",
                 {"type": "api_key", "fields": [
                     _field("account_sid", "Account SID (AC...)", "Twilio Console → Account info."),
                     _field("token", "Auth token", "Twilio Console → Account info."),
                     _field("from_number", "Twilio phone number", "The number SMS are sent from, e.g. +15551234567.")]},
                 "https://www.twilio.com/docs/sms/api")


def _tw(creds, method, path, params=None, form=None):
    sid = creds["account_sid"].strip()
    if not re.fullmatch(r"AC[0-9a-fA-F]{32}", sid):
        raise ToolError("Account SID must look like AC followed by 32 hex characters")
    return http(method, f"https://api.twilio.com/2010-04-01/Accounts/{sid}/{path}",
                {"Authorization": _basic(sid, creds["token"])}, params, form=form)


@twilio.tool("TWILIO_SEND_SMS", "Send an SMS.", {"to": s("Phone number in E.164, e.g. +919876543210"),
                                                  "body": s("Message text")}, ["to", "body"])
def tw_send(args, creds):
    d = _tw(creds, "POST", "Messages.json", form={"To": args["to"], "From": creds["from_number"], "Body": args["body"]})
    return {"sid": d["sid"], "status": d["status"], "to": d["to"]}


@twilio.tool("TWILIO_LIST_MESSAGES", "List recent SMS messages.", {"limit": i("1-50", default=20)})
def tw_list(args, creds):
    d = _tw(creds, "GET", "Messages.json", {"PageSize": _clamp(args.get("limit"), 1, 50, 20)})
    return [{"from": m["from"], "to": m["to"], "body": m["body"], "status": m["status"], "date": m["date_sent"],
             "direction": m["direction"]} for m in d.get("messages", [])]


# ============================ Shopify ============================
shopify = Toolkit("shopify", "Shopify", "Orders, products and customers in a Shopify store.", "#5e8e3e",
                  {"type": "api_key", "fields": [
                      _field("shop", "Store domain", "yourstore.myshopify.com"),
                      _field("token", "Admin API access token (shpat_...)",
                             "Shopify admin → Settings → Apps → Develop apps → create an app with read_orders and read_products.")]},
                  "https://shopify.dev/docs/api/admin-rest")


def _shop(creds, path, params=None):
    shop = re.sub(r"^https?://", "", creds["shop"].strip()).rstrip("/")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.myshopify\.com", shop):
        raise ToolError("Store domain must look like yourstore.myshopify.com")
    return http("GET", f"https://{shop}/admin/api/2025-01/{path}", {"X-Shopify-Access-Token": creds["token"]}, params)


@shopify.tool("SHOPIFY_LIST_ORDERS", "List recent orders.",
              {"status": s("open, closed, cancelled or any", default="any"), "limit": i("1-50", default=20)})
def sh_orders(args, creds):
    d = _shop(creds, "orders.json", {"status": args.get("status") or "any", "limit": _clamp(args.get("limit"), 1, 50, 20)})
    return [{"id": o["id"], "name": o["name"], "total": o["total_price"], "currency": o["currency"],
             "financial_status": o.get("financial_status"), "fulfillment_status": o.get("fulfillment_status"),
             "created_at": o["created_at"], "items": len(o.get("line_items", []))} for o in d.get("orders", [])]


@shopify.tool("SHOPIFY_LIST_PRODUCTS", "List products with price and stock.", {"limit": i("1-50", default=20)})
def sh_products(args, creds):
    d = _shop(creds, "products.json", {"limit": _clamp(args.get("limit"), 1, 50, 20)})
    return [{"id": p["id"], "title": p["title"], "status": p.get("status"),
             "price": (p.get("variants") or [{}])[0].get("price"),
             "inventory": sum(v.get("inventory_quantity") or 0 for v in p.get("variants", []))} for p in d.get("products", [])]


# ============================ Zendesk ============================
zendesk = Toolkit("zendesk", "Zendesk", "Customer support tickets in Zendesk.", "#03363d",
                  {"type": "api_key", "fields": [
                      _field("subdomain", "Subdomain", "The 'yourcompany' in yourcompany.zendesk.com"),
                      _field("email", "Agent email", "The email you sign in to Zendesk with."),
                      _field("token", "API token", "Admin Center → Apps and integrations → Zendesk API → Add API token.")]},
                  "https://developer.zendesk.com/api-reference/")


def _zd(creds, method, path, params=None, body=None):
    sub = creds["subdomain"].strip().lower().replace(".zendesk.com", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", sub):
        raise ToolError("Subdomain should be just the name, e.g. yourcompany")
    return http(method, f"https://{sub}.zendesk.com/api/v2/{path}",
                {"Authorization": _basic(f"{creds['email']}/token", creds["token"])}, params, body)


@zendesk.tool("ZENDESK_SEARCH_TICKETS", "Search tickets, e.g. 'status:open priority:high'.",
              {"query": s("Zendesk search query", default="status:open"), "limit": i("1-50", default=20)})
def zd_search(args, creds):
    d = _zd(creds, "GET", "search.json", {"query": "type:ticket " + (args.get("query") or "status:open"),
                                          "per_page": _clamp(args.get("limit"), 1, 50, 20)})
    return [{"id": t["id"], "subject": t.get("subject"), "status": t.get("status"), "priority": t.get("priority"),
             "updated_at": t.get("updated_at")} for t in d.get("results", [])]


@zendesk.tool("ZENDESK_CREATE_TICKET", "Create a ticket.",
              {"subject": s("Subject"), "comment": s("First comment"), "requester_email": s("Customer email"),
               "priority": s("low, normal, high or urgent")}, ["subject", "comment"])
def zd_create(args, creds):
    t = {"subject": args["subject"], "comment": {"body": args["comment"]}}
    if args.get("requester_email"):
        t["requester"] = {"email": args["requester_email"]}
    if args.get("priority"):
        t["priority"] = args["priority"]
    d = _zd(creds, "POST", "tickets.json", body={"ticket": t})
    return {"id": d["ticket"]["id"], "status": d["ticket"]["status"]}


@zendesk.tool("ZENDESK_ADD_COMMENT", "Reply to a ticket (public) or add an internal note.",
              {"ticket_id": i("Ticket id"), "text": s("Comment"),
               "public": {"type": "boolean", "description": "Visible to the customer", "default": True}},
              ["ticket_id", "text"])
def zd_comment(args, creds):
    _zd(creds, "PUT", f"tickets/{int(args['ticket_id'])}.json",
        body={"ticket": {"comment": {"body": args["text"], "public": bool(args.get("public", True))}}})
    return {"ok": True}


# ============================ Mailchimp ============================
mailchimp = Toolkit("mailchimp", "Mailchimp", "Audiences and subscribers in Mailchimp.", "#ffe01b",
                    {"type": "api_key", "fields": [_field("token", "API key (ends in -us21 or similar)",
                                                          "Mailchimp → Profile → Extras → API keys → Create a key.")]},
                    "https://mailchimp.com/developer/marketing/api/")


def _mc(creds, method, path, params=None, body=None):
    key = creds["token"].strip()
    m = re.search(r"-(us\d{1,2})$", key)
    if not m:
        raise ToolError("Mailchimp API keys end with your data center, e.g. -us21")
    return http(method, f"https://{m.group(1)}.api.mailchimp.com/3.0/{path}", {"Authorization": _basic("ab", key)},
                params, body)


@mailchimp.tool("MAILCHIMP_LIST_AUDIENCES", "List audiences with subscriber counts.")
def mc_lists(args, creds):
    d = _mc(creds, "GET", "lists", {"count": 50, "fields": "lists.id,lists.name,lists.stats.member_count"})
    return [{"id": x["id"], "name": x["name"], "members": x["stats"]["member_count"]} for x in d.get("lists", [])]


@mailchimp.tool("MAILCHIMP_ADD_SUBSCRIBER", "Add or update a subscriber in an audience.",
                {"audience_id": s("From MAILCHIMP_LIST_AUDIENCES"), "email": s("Email"), "first_name": s("First name"),
                 "last_name": s("Last name")}, ["audience_id", "email"])
def mc_add(args, creds):
    h = hashlib.md5(args["email"].lower().encode()).hexdigest()
    d = _mc(creds, "PUT", f"lists/{urllib.parse.quote(args['audience_id'])}/members/{h}", body={
        "email_address": args["email"], "status_if_new": "subscribed",
        "merge_fields": {"FNAME": args.get("first_name") or "", "LNAME": args.get("last_name") or ""}})
    return {"email": d.get("email_address"), "status": d.get("status")}
