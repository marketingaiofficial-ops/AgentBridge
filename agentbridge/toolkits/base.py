"""Core building blocks: Toolkit, Tool, and a tiny HTTP helper."""
import json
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


def http(method, url, headers=None, params=None, body=None, form=None, timeout=20):
    """Make an HTTP request and return parsed JSON (or text). Raises ToolError on HTTP errors."""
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
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        raise ToolError(f"HTTP {e.code} from {urllib.parse.urlparse(url).netloc}: {detail}")
    except urllib.error.URLError as e:
        raise ToolError(f"Network error: {e.reason}")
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
