"""Supabase storage for AgentBridge: a small client for the Supabase REST API (PostgREST).

Standard library only. The tables and functions it talks to are created by supabase/schema.sql.

Settings (environment variables, or the .env file next to start.py):
    SUPABASE_URL                https://<project>.supabase.co
    SUPABASE_SERVICE_ROLE_KEY   the secret key (also read from SUPABASE_SECRET_KEY)

Use the secret key, never the public "anon"/"publishable" one: the tables are locked to it.
"""
import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request

TABLE_PREFIX = "agentbridge_"
MISSING_TABLES = ("Supabase is connected, but the AgentBridge tables aren't there yet. "
                  "Open the Supabase SQL Editor, paste supabase/schema.sql and press Run.")


class SupabaseError(RuntimeError):
    """A problem talking to Supabase, with a message a person can act on."""

    def __init__(self, message, kind="error"):
        super().__init__(message)
        self.kind = kind  # "missing_tables" | "bad_key" | "unreachable" | "error"


def load_env_file(path=None):
    """Read KEY=value lines from the .env file beside start.py into the environment.
    Values already set in the real environment win. Returns the path that was read, or None."""
    if os.environ.get("AGENTBRIDGE_NO_ENV_FILE"):  # tests set this so they never touch real settings
        return None
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in ([path] if path else [os.path.join(os.path.dirname(here), ".env"), os.path.join(here, ".env")]):
        if not candidate or not os.path.isfile(candidate):
            continue
        with open(candidate, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key, value = key.strip(), value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                if key and value:
                    os.environ.setdefault(key, value)
        return candidate
    return None


def env_file_path():
    """The .env file beside start.py."""
    return os.environ.get("AGENTBRIDGE_ENV_FILE") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def write_env_values(values, path=None):
    """Set KEY=value lines in the .env file, keeping every other line as it is."""
    path = path or env_file_path()
    lines = []
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    left = dict(values)
    for i, line in enumerate(lines):
        name = line.split("=", 1)[0].strip()
        if "=" in line and not line.lstrip().startswith("#") and name in left:
            lines[i] = f"{name}={left.pop(name)}"
    if left:
        if not lines:
            lines.append("# AgentBridge settings for this computer. Keep this file private: never share or upload it.")
        lines += [f"{k}={v}" for k, v in left.items()]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


def project_ref(url):
    """"abcd1234" from https://abcd1234.supabase.co, else None."""
    host = urllib.parse.urlparse(url or "").hostname or ""
    return host[:-len(".supabase.co")] if host.endswith(".supabase.co") and "." not in host[:-len(".supabase.co")] else None


def key_role(key):
    """"secret", "public" or "unknown", judged from the shape of a Supabase key (no network call)."""
    key = (key or "").strip()
    if key.startswith("sb_secret_"):
        return "secret"
    if key.startswith("sb_publishable_"):
        return "public"
    parts = key.split(".")
    if len(parts) == 3:  # older keys are JWTs with a "role" claim
        try:
            payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
            return {"service_role": "secret", "anon": "public"}.get(payload.get("role"), "unknown")
        except Exception:
            return "unknown"
    return "unknown"


def settings_from_env():
    """(url, key) when Supabase is configured, else (None, None)."""
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    key = (os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_SECRET_KEY") or "").strip()
    return (url, key) if url and key else (None, None)


def from_env():
    url, key = settings_from_env()
    return Supabase(url, key) if url else None


class Supabase:
    def __init__(self, url, key, timeout=15):
        self.base = url.rstrip("/") + "/rest/v1/"
        self.key, self.timeout = key, timeout

    def _call(self, method, path, body=None, prefer=None):
        headers = {"apikey": self.key, "Authorization": f"Bearer {self.key}",
                   "Content-Type": "application/json", "Accept": "application/json",
                   "User-Agent": "AgentBridge/0.2"}
        if prefer:
            headers["Prefer"] = prefer
        data = None if body is None else json.dumps(body, default=str).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:400]
            if e.code == 404 or any(code in detail for code in ("PGRST202", "PGRST205", "42P01", "42883")):
                raise SupabaseError(MISSING_TABLES, "missing_tables") from None
            if e.code in (401, 403):
                raise SupabaseError("Supabase didn't accept the key. Use the secret (service_role) key from "
                                    "Project Settings > API keys, not the public one.", "bad_key") from None
            raise SupabaseError(f"Supabase answered with an error ({e.code}): {detail}") from None
        except (urllib.error.URLError, OSError) as e:
            raise SupabaseError(f"Couldn't reach Supabase at {self.base.split('/rest/')[0]} "
                                f"({getattr(e, 'reason', e)}). Check SUPABASE_URL and your internet connection.",
                                "unreachable") from None
        return json.loads(raw) if raw.strip() else None

    # ---- the five database functions ----
    def rpc(self, name, **args):
        return self._call("POST", f"rpc/{TABLE_PREFIX}{name}", args)

    def load(self):
        return self.rpc("load") or {}

    def sync(self, table, rows):
        self.rpc("sync", p_table=table, p_rows=rows)

    def push(self, table, row, keep):
        self.rpc("push", p_table=table, p_row=row, p_max=keep)

    def touch_key(self, key_id, now):
        self.rpc("touch_key", p_key_id=key_id, p_now=now)

    def rate_hit(self, key_id, window):
        return int(self.rpc("rate_hit", p_key_id=key_id, p_win=window) or 0)

    # ---- plain table access ----
    def select(self, table, **query):
        return self._call("GET", f"{TABLE_PREFIX}{table}?{urllib.parse.urlencode(query)}") or []

    def upsert(self, table, rows, on_conflict):
        if rows:
            self._call("POST", f"{TABLE_PREFIX}{table}?on_conflict={on_conflict}", rows,
                       prefer="resolution=merge-duplicates,return=minimal")

    def insert(self, table, rows):
        if rows:
            self._call("POST", f"{TABLE_PREFIX}{table}", rows, prefer="return=minimal")

    def delete_all(self, table, column):
        self._call("DELETE", f"{TABLE_PREFIX}{table}?{column}=not.is.null", prefer="return=minimal")

    def newest(self, table, limit):
        """The newest `limit` JSON records of a log-style table, newest first."""
        return [r["data"] for r in self.select(table, select="data", order="seq.desc", limit=max(1, limit))]

    def save_state(self, section, data, now_iso):
        self.upsert("state", [{"section": section, "data": data, "updated_at": now_iso}], "section")
