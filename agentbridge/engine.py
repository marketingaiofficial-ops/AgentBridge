"""Tool listing (in each LLM provider's format), execution, and OAuth."""
import secrets
import time
import traceback
import urllib.parse

from toolkits import TOOLKITS, TOOLS, ToolError
from toolkits.base import http, reset_retries, retries_total

FORMATS = ("raw", "openai", "anthropic", "mcp")


class EngineError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ---------------- listing ----------------
def format_tool(tool, fmt):
    if fmt == "openai":
        return {"type": "function", "function": {
            "name": tool.slug, "description": tool.description, "parameters": tool.parameters}}
    if fmt == "anthropic":
        return {"name": tool.slug, "description": tool.description, "input_schema": tool.parameters}
    if fmt == "mcp":
        return {"name": tool.slug, "description": tool.description, "inputSchema": tool.parameters}
    return tool.to_dict()


def list_tools(toolkits=None, fmt="raw", search=None, tools=None):
    if fmt not in FORMATS:
        raise EngineError(f"format must be one of {', '.join(FORMATS)}")
    selected = []
    for t in TOOLS.values():
        if toolkits and t.toolkit.slug not in toolkits:
            continue
        if tools and t.slug not in tools:
            continue
        if search and search.lower() not in (t.slug + " " + t.description).lower():
            continue
        selected.append(format_tool(t, fmt))
    return selected


# ---------------- execution ----------------
def _check_args(tool, args):
    if not isinstance(args, dict):
        raise EngineError("arguments must be a JSON object")
    props = tool.parameters.get("properties", {})
    missing = [r for r in tool.parameters.get("required", []) if args.get(r) in (None, "")]
    if missing:
        raise EngineError(f"Missing required argument(s): {', '.join(missing)}")
    out = {}
    for k, v in args.items():
        if k not in props:
            continue  # ignore unknown args rather than failing the agent
        if props[k].get("type") == "integer":
            try:
                v = int(v)
            except (TypeError, ValueError):
                raise EngineError(f"Argument '{k}' must be an integer")
        out[k] = v
    for k, spec in props.items():
        if k not in out and "default" in spec:
            out[k] = spec["default"]
    return out


def _credentials(store, toolkit, user_id):
    if toolkit.auth["type"] == "none":
        return None
    conn_id, creds = store.find_connection(toolkit.slug, user_id)
    if not creds:
        raise EngineError(
            f"User '{user_id}' has no connected {toolkit.name} account. "
            f"Connect it first (dashboard or POST /api/v1/connect_links).", 403)
    if toolkit.auth["type"] == "oauth2" and creds.get("expires_at", 0) < time.time() + 60:
        creds = _refresh(store, toolkit, conn_id, creds)
    return creds


def execute(store, tool_slug, user_id, args, source="api"):
    started = time.time()
    tool = TOOLS.get(tool_slug)
    entry = {"tool": tool_slug, "user_id": user_id, "source": source}
    reset_retries()
    try:
        if not tool:
            raise EngineError(f"Unknown tool: {tool_slug}", 404)
        if not user_id:
            raise EngineError("user_id is required")
        clean = _check_args(tool, args or {})
        creds = _credentials(store, tool.toolkit, user_id)
        data = tool.handler(clean, creds)
        result = {"successful": True, "data": data, "error": None}
    except (EngineError, ToolError) as e:
        result = {"successful": False, "data": None, "error": str(e)}
    except Exception as e:  # a bug in a tool: report it, don't crash the server
        traceback.print_exc()
        result = {"successful": False, "data": None, "error": f"Internal tool error: {e}"}
    entry.update(successful=result["successful"], error=result["error"],
                 duration_ms=int((time.time() - started) * 1000), arguments=args)
    if retries_total():  # the service was busy and AgentBridge tried again
        entry["retries"] = retries_total()
    store.add_log(entry)
    return result


# ---------------- OAuth2 ----------------
def _client(store, toolkit):
    cfg = store.get_auth_config(toolkit.slug)
    if not cfg or not cfg.get("client_id") or not cfg.get("client_secret"):
        raise EngineError(f"{toolkit.name} OAuth app is not configured. Add the client id and secret "
                          f"in the dashboard (Toolkits → {toolkit.name} → Configure).", 409)
    return cfg


def oauth_start(store, toolkit, user_id, redirect_uri, return_to=None):
    cfg = _client(store, toolkit)
    state = secrets.token_urlsafe(24)
    store.put_oauth_state(state, {"kind": "oauth", "toolkit": toolkit.slug, "user_id": user_id,
                                  "redirect_uri": redirect_uri, "return_to": return_to})
    params = {"client_id": cfg["client_id"], "redirect_uri": redirect_uri, "response_type": "code",
              "scope": " ".join(toolkit.auth.get("scopes", [])), "state": state}
    params.update(toolkit.auth.get("extra_params", {}))
    return toolkit.auth["authorize_url"] + "?" + urllib.parse.urlencode(params)


def oauth_finish(store, state, code):
    data = store.pop_oauth_state(state)
    if not data or data.get("kind") != "oauth":
        raise EngineError("This sign-in link expired or is invalid. Start again.")
    toolkit = TOOLKITS[data["toolkit"]]
    cfg = _client(store, toolkit)
    tok = http("POST", toolkit.auth["token_url"], form={
        "grant_type": "authorization_code", "code": code, "redirect_uri": data["redirect_uri"],
        "client_id": cfg["client_id"], "client_secret": cfg["client_secret"]})
    if not isinstance(tok, dict) or "access_token" not in tok:
        raise EngineError(f"Token exchange failed: {tok}")
    creds = {"access_token": tok["access_token"], "refresh_token": tok.get("refresh_token"),
             "expires_at": time.time() + int(tok.get("expires_in", 3600))}
    conn = store.add_connection(toolkit.slug, data["user_id"], creds)
    return conn, data.get("return_to")


def _refresh(store, toolkit, conn_id, creds):
    if not creds.get("refresh_token"):
        raise EngineError(f"{toolkit.name} token expired and cannot be refreshed. Reconnect the account.", 401)
    cfg = _client(store, toolkit)
    tok = http("POST", toolkit.auth["token_url"], form={
        "grant_type": "refresh_token", "refresh_token": creds["refresh_token"],
        "client_id": cfg["client_id"], "client_secret": cfg["client_secret"]})
    creds = dict(creds, access_token=tok["access_token"],
                 expires_at=time.time() + int(tok.get("expires_in", 3600)))
    if tok.get("refresh_token"):
        creds["refresh_token"] = tok["refresh_token"]
    store.update_credentials(conn_id, creds)
    return creds


# ---------------- connect links (hosted sign-in page for end users) ----------------
def create_connect_link(store, toolkit_slug, user_id, base_url, return_to=None):
    toolkit = TOOLKITS.get(toolkit_slug)
    if not toolkit:
        raise EngineError(f"Unknown toolkit: {toolkit_slug}", 404)
    if toolkit.auth["type"] == "none":
        raise EngineError(f"{toolkit.name} needs no connection; its tools work for every user.")
    if not user_id:
        raise EngineError("user_id is required")
    if toolkit.auth["type"] == "oauth2":
        _client(store, toolkit)  # fail now if the OAuth app isn't configured
    link_id = secrets.token_urlsafe(18)
    store.put_oauth_state(link_id, {"kind": "link", "toolkit": toolkit_slug, "user_id": user_id,
                                    "return_to": return_to})
    return {"link_id": link_id, "url": f"{base_url}/connect/{link_id}", "expires_in": 900}


def validate_api_key_connection(toolkit, creds):
    """Quick live check that a pasted token works, so users get feedback right away."""
    try:
        if toolkit.slug == "github":
            http("GET", "https://api.github.com/user", {"Authorization": f"Bearer {creds['token']}"})
        elif toolkit.slug == "slack":
            r = http("POST", "https://slack.com/api/auth.test", {"Authorization": f"Bearer {creds['token']}"},
                     body={})
            if not r.get("ok"):
                raise ToolError(r.get("error"))
        elif toolkit.slug == "notion":
            http("GET", "https://api.notion.com/v1/users/me",
                 {"Authorization": f"Bearer {creds['token']}", "Notion-Version": "2022-06-28"})
    except ToolError as e:
        raise EngineError(f"{toolkit.name} rejected that token: {e}")
