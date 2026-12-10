"""Core building blocks: Toolkit, Tool, and a tiny HTTP helper."""
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


class ToolError(Exception):
    """Raised by a tool when the call fails in a way the agent should see."""


class Tool:
    def __init__(self, slug, name, description, parameters, handler):
        self.slug = slug
        self.name = name
        self.description = description
        self.parameters = parameters  # JSON Schema object
        self.handler = handler        # fn(args: dict, creds: dict | None) -> any
        self.toolkit = None

    def to_dict(self):
        return {"slug": self.slug, "name": self.name, "description": self.description,
                "toolkit": self.toolkit.slug, "parameters": self.parameters}


class Toolkit:
    """A group of tools for one app, plus how users authenticate to it.

    auth = {"type": "none"}
         | {"type": "api_key", "fields": [{"name", "label", "help"}]}
         | {"type": "oauth2", "authorize_url", "token_url", "scopes", "extra_params"}
    """

    def __init__(self, slug, name, description, color, auth, docs_url=""):
        self.slug = slug
        self.name = name
        self.description = description
        self.color = color
        self.auth = auth
        self.docs_url = docs_url
        self.tools = []

    def tool(self, slug, description, params=None, required=None, name=None):
        """Decorator that registers a function as a tool of this toolkit."""
        def deco(fn):
            schema = {"type": "object", "properties": params or {}, "required": required or []}
            t = Tool(slug, name or slug.replace("_", " ").title(), description, schema, fn)
            t.toolkit = self
            self.tools.append(t)
            return fn
        return deco

    def to_dict(self):
        auth = dict(self.auth)
        auth.pop("client_secret", None)
        return {"slug": self.slug, "name": self.name, "description": self.description,
                "color": self.color, "auth": auth, "docs_url": self.docs_url,
                "tools": [t.to_dict() for t in self.tools]}


# Automatic retries. A busy or briefly unavailable service gets two more tries before the
# error reaches the agent. 429 and 503 mean the request was not carried out, so any request
# is retried; 502, 504 and network errors may come after the work was done, so only requests
# that are safe to repeat (GET, HEAD, PUT, DELETE) are retried for those.
RETRY_DELAYS = (0.6, 1.8)       # seconds to wait before the 2nd and 3rd try
MAX_RETRY_AFTER = 8             # a service asking to wait longer than this is not waited for
RETRY_BUDGET = 25               # no new try starts after this many seconds
_RETRY_ANY = {429, 503}
_RETRY_SAFE = {502, 504}
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "PUT", "DELETE"}
_retries = threading.local()


def retries_used():
    """How many retries the last http() call on this thread needed."""
    return getattr(_retries, "n", 0)


def reset_retries():
    _retries.total = 0


def retries_total():
    """Retries made on this thread since reset_retries(): for one tool call's log entry."""
    return getattr(_retries, "total", 0)


def _retry_after(headers):
    try:
        return max(0, int(float((headers or {}).get("Retry-After") or "")))
    except ValueError:
        return None


def http(method, url, headers=None, params=None, body=None, form=None, timeout=20):
    """Make an HTTP request and return parsed JSON (or text). Raises ToolError on HTTP errors.
    Retries up to twice when the service is busy or briefly down (see RETRY_DELAYS)."""
    if params:
        clean = {k: v for k, v in params.items() if v is not None}
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(clean)
    hdrs = {"User-Agent": "AgentBridge/0.1", "Accept": "application/json"}
    hdrs.update(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    safe = method.upper() in _SAFE_METHODS
    host = urllib.parse.urlparse(url).netloc
    started, tries = time.time(), 0
    _retries.n = 0
    while True:
        tries += 1
        wait = None
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:500]
            error = f"HTTP {e.code} from {host}: {detail}"
            if e.code in _RETRY_ANY or (safe and e.code in _RETRY_SAFE):
                ra = _retry_after(e.headers)
                if ra is not None and ra > MAX_RETRY_AFTER:
                    raise ToolError(f"{error} ({host} asked to wait {ra} seconds before trying again)")
                wait = ra
            else:
                raise ToolError(error)
        except urllib.error.URLError as e:
            error = f"Network error: {e.reason}"
            if not safe:
                raise ToolError(error)
        except (TimeoutError, ConnectionError) as e:
            error = f"Network error: {e or type(e).__name__}"
            if not safe:
                raise ToolError(error)
        if tries > len(RETRY_DELAYS) or time.time() - started > RETRY_BUDGET:
            raise ToolError(f"{error} (tried {tries} times)" if tries > 1 else error)
        time.sleep(max(RETRY_DELAYS[tries - 1], wait or 0))
        _retries.n = tries
        _retries.total = getattr(_retries, "total", 0) + 1
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def s(desc, **extra):
    """Shorthand for a string parameter schema."""
    return dict({"type": "string", "description": desc}, **extra)


def i(desc, **extra):
    """Shorthand for an integer parameter schema."""
    return dict({"type": "integer", "description": desc}, **extra)
