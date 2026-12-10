"""Persistence for AgentBridge: team members and sessions, API keys, connected accounts,
auth configs, settings and webhooks, logs and webhook deliveries, saved agent chats,
the audit log, team invites and password-reset links.

Three backends, same interface. The first one that is configured is used:
  * Supabase (Postgres) when SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are set.
    Tables and functions come from supabase/schema.sql; the client is supabase_client.py.
  * Redis (Upstash REST API) when KV_REST_API_URL / KV_REST_API_TOKEN (or the
    UPSTASH_REDIS_REST_* names) are set.
  * A JSON file in AGENTBRIDGE_DATA_DIR (default ./data) otherwise, for local runs.
On Vercel use Supabase or Redis: disks there don't persist.

Secrets (tokens, client secrets, webhook signing secrets) are encrypted with Fernet. The key
comes from AGENTBRIDGE_SECRET_KEY, or a key file in the data dir for local runs.
Passwords are hashed with PBKDF2-SHA256; session tokens are stored only as SHA-256 hashes.
"""
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.request

import supabase_client
import totp

supabase_client.load_env_file()  # .env beside start.py; real environment variables win

DATA_DIR = os.environ.get("AGENTBRIDGE_DATA_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "db.json")
KEY_PATH = os.path.join(DATA_DIR, "secret.key")
MAX_LOGS = 300
MAX_DELIVERIES = 100
PBKDF2_ITERATIONS = 210_000
MAX_CHATS = 50            # saved agent chats kept per member
MAX_AUDIT = 500           # audit log entries kept
ROLES = ("owner", "admin", "developer", "viewer")
RANK = {"viewer": 0, "developer": 1, "admin": 2, "owner": 3}
MAX_CHAT_BYTES = 400_000  # size of one saved chat
SECTIONS = ("api_keys", "connections", "auth_configs", "oauth_states", "settings", "members", "sessions", "chats",
            "audit", "invites", "resets", "portals")
DEFAULTS = {"api_keys": list, "connections": list, "auth_configs": dict, "oauth_states": dict,
            "settings": dict, "members": list, "sessions": dict, "chats": list,
            "audit": list, "invites": list, "resets": dict, "portals": dict}
PREFIX = "agentbridge:"
ROW_TABLES = ("members", "sessions", "api_keys", "connections")  # Supabase: one row per record

try:
    from cryptography.fernet import Fernet
except ImportError:  # pragma: no cover
    Fernet = None


def _now():
    return int(time.time())


def _sha(token):
    return hashlib.sha256(token.encode()).hexdigest()


def role_of(member):
    """A member's role. Accounts made before roles existed ("member") count as developers."""
    r = (member or {}).get("role")
    return r if r in ROLES else "developer"


class _Redis:
    """Minimal Upstash Redis REST client (standard library only)."""

    def __init__(self, url, token):
        self.url, self.token = url.rstrip("/"), token

    def _post(self, path, payload):
        req = urllib.request.Request(
            self.url + path, data=json.dumps(payload).encode(), method="POST",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def cmd(self, *args):
        out = self._post("", [str(a) for a in args])
        if "error" in out:
            raise RuntimeError(f"Redis error: {out['error']}")
        return out["result"]

    def pipeline(self, *cmds):
        """Several commands in one round trip."""
        out = self._post("/pipeline", [[str(a) for a in c] for c in cmds])
        return [o.get("result") for o in out]


def _redis_from_env():
    url = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
    token = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
    return _Redis(url, token) if url and token else None


class ChatTooLarge(ValueError):
    """A chat that is too big to save."""


class Store:
    def __init__(self):
        self._lock = threading.RLock()
        self._supa = supabase_client.from_env()
        self._redis = None if self._supa else _redis_from_env()
        self._rate = {}  # file backend: in-memory rate-limit counters
        if not self._redis:
            os.makedirs(DATA_DIR, exist_ok=True)
        self._fernet = self._load_cipher()
        self.db = {}
        self.reload()
        if self._supa:
            self._import_local()
        if not self.db["api_keys"]:
            self.create_api_key("Default key")

    @property
    def backend(self):
        return "supabase" if self._supa else "redis" if self._redis else "file"

    @property
    def encrypted(self):
        return self._fernet is not None

    # ---------- loading / saving ----------
    def reload(self):
        """Re-read everything from storage. Called at the start of each request on Vercel,
        where several server instances share one database."""
        with self._lock:
            if self._supa:
                got = self._supa.load()
                state = got.get("state") or {}
                self.db = {s: (got.get(s) if s in ROW_TABLES else state.get(s)) or DEFAULTS[s]() for s in SECTIONS}
            elif self._redis:
                vals = self._redis.cmd("MGET", *[PREFIX + s for s in SECTIONS])
                self.db = {s: (json.loads(v) if v else DEFAULTS[s]()) for s, v in zip(SECTIONS, vals)}
            else:
                data = {}
                if os.path.exists(DB_PATH):
                    with open(DB_PATH, "r", encoding="utf-8") as f:
                        data = json.load(f)
                self.db = {s: data.get(s, DEFAULTS[s]()) for s in SECTIONS}
                self.db["logs"] = data.get("logs", [])
                self.db["deliveries"] = data.get("deliveries", [])
                self.db["key_usage"] = data.get("key_usage", {})

    def _save(self, section):
        if self._supa:
            value = self.db[section]
            if section in ROW_TABLES:
                pairs = value.items() if isinstance(value, dict) else ((x["id"], x) for x in value)
                self._supa.sync(section, [{"id": i, "data": x} for i, x in pairs])
            else:
                self._supa.save_state(section, value, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            return
        if self._redis:
            self._redis.cmd("SET", PREFIX + section, json.dumps(self.db[section]))
            return
        tmp = DB_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.db, f, indent=2)
        os.replace(tmp, DB_PATH)

    def _import_local(self):
        """First start on an empty Supabase database: copy what this computer already has in
        data/db.json (accounts, keys, connected apps, settings, logs), so nothing is lost."""
        if self.db["members"] or self.db["api_keys"] or self.db["connections"] or not os.path.exists(DB_PATH):
            return None
        try:
            with open(DB_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return None
        if not data.get("members"):
            return None
        for s in SECTIONS:
            self.db[s] = data.get(s, DEFAULTS[s]())
            self._save(s)
        self._supa.insert("logs", [{"data": e} for e in reversed(data.get("logs", [])[:MAX_LOGS])])
        self._supa.insert("deliveries", [{"data": e} for e in reversed(data.get("deliveries", [])[:MAX_DELIVERIES])])
        self._supa.upsert("key_usage", [{"key_id": k, "calls": u.get("count", 0), "last_used": u.get("last_used")}
                                        for k, u in data.get("key_usage", {}).items()], "key_id")
        print(f"[supabase] Copied this computer's data to Supabase: {len(self.db['members'])} account(s), "
              f"{len(self.db['connections'])} connected app(s), {len(data.get('logs', []))} log(s).", flush=True)
        return {"accounts": len(self.db["members"]), "api_keys": len(self.db["api_keys"]),
                "connected_apps": len(self.db["connections"]), "logs": len(data.get("logs", [])[:MAX_LOGS])}

    def connect_supabase(self, url, key, member_email=None):
        """Move a running local server from the file to Supabase, copying its data across.
        Raises supabase_client.SupabaseError when the database can't be used, ValueError when it
        already belongs to another workspace. Returns what was copied (None if nothing was)."""
        client = supabase_client.Supabase(url, key)
        remote = client.load().get("members") or []   # also proves the tables and the key work
        client.rate_hit("connect-check", 0)             # ...and that writing works
        if remote and member_email and not any(m.get("email") == member_email for m in remote):
            raise ValueError("That Supabase database already holds a different AgentBridge workspace. "
                             "Use an empty project, or sign in with an account that exists there.")
        with self._lock:
            if self.backend == "file":
                self._save("settings")  # make sure db.json is complete before it is copied
            self._supa, self._redis = client, None
            self.reload()
            copied = self._import_local()
            if not self.db["api_keys"]:
                self.create_api_key("Default key")
        return copied

    def secret_key_text(self):
        """The encryption key as text, so it can be written to .env next to the database keys."""
        if os.environ.get("AGENTBRIDGE_SECRET_KEY"):
            return os.environ["AGENTBRIDGE_SECRET_KEY"]
        if os.path.exists(KEY_PATH):
            with open(KEY_PATH, "r", encoding="utf-8") as f:
                return f.read().strip()
        return None

    def database_info(self):
        """Where data is saved and how much of it there is. No secrets."""
        url = self._supa.base.split("/rest/")[0] if self._supa else None
        ref = supabase_client.project_ref(url)
        return {"storage": self.backend, "url": url, "project_ref": ref,
                "tables_url": f"https://supabase.com/dashboard/project/{ref}/editor" if ref else None,
                "counts": {"accounts": len(self.db["members"]), "api_keys": len(self.db["api_keys"]),
                           "connected_apps": len(self.db["connections"]),
                           "end_users": len({c["user_id"] for c in self.db["connections"]}),
                           "logs": len(self.list_logs(MAX_LOGS))}}

    # ---------- encryption ----------
    def _load_cipher(self):
        if Fernet is None:
            print("[warn] 'cryptography' not installed: secrets are stored unencrypted")
            return None
        env_key = os.environ.get("AGENTBRIDGE_SECRET_KEY")
        if env_key:
            return Fernet(env_key.encode())
        if self._redis or (self._supa and os.environ.get("VERCEL")):
            raise RuntimeError("Set AGENTBRIDGE_SECRET_KEY when using Redis or Supabase storage")
        if not os.path.exists(KEY_PATH):
            with open(KEY_PATH, "wb") as f:
                f.write(Fernet.generate_key())
        with open(KEY_PATH, "rb") as f:
            return Fernet(f.read())

    def _enc(self, obj):
        raw = json.dumps(obj)
        if self._fernet is None:
            return {"plain": raw}
        return {"enc": self._fernet.encrypt(raw.encode()).decode()}

    def _dec(self, blob):
        if "plain" in blob:
            return json.loads(blob["plain"])
        return json.loads(self._fernet.decrypt(blob["enc"].encode()).decode())

    # ---------- workspace settings ----------
    def get_setting(self, key, default=None):
        return self.db["settings"].get(key, default)

    def update_settings(self, values):
        with self._lock:
            self.db["settings"].update(values)
            self._save("settings")

    def set_secret(self, name, value):
        """Store a workspace secret (encrypted). An empty value removes it."""
        with self._lock:
            secrets = self.db["settings"].setdefault("secrets", {})
            if value:
                secrets[name] = self._enc(value)
            else:
                secrets.pop(name, None)
            self._save("settings")

    def get_secret(self, name):
        blob = (self.db["settings"].get("secrets") or {}).get(name)
        if not blob:
            return None
        try:
            return self._dec(blob)
        except Exception:
            return None

    # ---------- team members ----------
    @staticmethod
    def _hash_pw(password, salt=None):
        salt = salt or secrets.token_hex(16)
        h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS).hex()
        return {"salt": salt, "hash": h, "iter": PBKDF2_ITERATIONS}

    @staticmethod
    def _public_member(m):
        out = {k: v for k, v in m.items() if k not in ("pw", "totp")}
        out["two_step"] = bool((m.get("totp") or {}).get("enabled"))
        out["role"] = role_of(m)
        return out

    def has_members(self):
        return bool(self.db["members"])

    def create_member(self, email, name, password, role="developer"):
        email = email.strip().lower()
        with self._lock:
            if self.member_by_email(email):
                raise ValueError("An account with that email already exists. Sign in instead.")
            m = {"id": "mem_" + secrets.token_hex(6), "email": email, "name": name.strip()[:80] or email.split("@")[0],
                 "role": role, "created_at": _now(), "last_login": None, "pw": self._hash_pw(password)}
            self.db["members"].append(m)
            self._save("members")
            return self._public_member(m)

    def member_by_email(self, email):
        email = (email or "").strip().lower()
        return next((m for m in self.db["members"] if m["email"] == email), None)

    def check_password(self, email, password):
        """Returns the public member on success, else None. Always does the hashing work."""
        m = self.member_by_email(email)
        pw = m["pw"] if m else {"salt": "00" * 16, "hash": "", "iter": PBKDF2_ITERATIONS}
        h = hashlib.pbkdf2_hmac("sha256", (password or "").encode(), bytes.fromhex(pw["salt"]), pw["iter"]).hex()
        if m and secrets.compare_digest(h, pw["hash"]):
            return self._public_member(m)
        return None

    def set_password(self, member_id, password):
        with self._lock:
            for m in self.db["members"]:
                if m["id"] == member_id:
                    m["pw"] = self._hash_pw(password)
            self._save("members")

    def list_members(self):
        return [self._public_member(m) for m in self.db["members"]]

    def delete_member(self, member_id):
        with self._lock:
            before = len(self.db["members"])
            self.db["members"] = [m for m in self.db["members"] if m["id"] != member_id]
            self.db["sessions"] = {k: v for k, v in self.db["sessions"].items() if v["member_id"] != member_id}
            self._save("members")
            self._save("sessions")
            if any(c["member_id"] == member_id for c in self.db["chats"]):
                self.db["chats"] = [c for c in self.db["chats"] if c["member_id"] != member_id]
                self._save("chats")
            return len(self.db["members"]) != before

    # ---------- roles ----------
    def set_role(self, member_id, role):
        with self._lock:
            m = self._member_rec(member_id)
            if not m:
                return None
            m["role"] = role
            self._save("members")
            return self._public_member(m)

    def delete_sessions_for(self, member_id):
        with self._lock:
            before = len(self.db["sessions"])
            self.db["sessions"] = {k: v for k, v in self.db["sessions"].items() if v["member_id"] != member_id}
            if len(self.db["sessions"]) != before:
                self._save("sessions")

    # ---------- audit log: who changed what, and when ----------
    def add_audit(self, entry):
        with self._lock:
            e = {"id": "aud_" + secrets.token_hex(6), "at": _now(), "actor": "", "action": "", "target": "",
                 "detail": "", "ip": ""}
            e.update({k: v for k, v in entry.items() if v is not None})
            self.db["audit"].insert(0, e)
            del self.db["audit"][MAX_AUDIT:]
            self._save("audit")

    def list_audit(self, limit=200, action=None):
        """Newest first. `action` matches one action ("member.removed") or a group ("member")."""
        items = [e for e in self.db["audit"] if not action or e["action"] == action or e["action"].startswith(action + ".")]
        return items[:max(1, min(int(limit), MAX_AUDIT))]

    # ---------- team invites (a personal link that works once and expires) ----------
    @staticmethod
    def _public_invite(i):
        return {k: v for k, v in i.items() if k != "sha"}

    def create_invite(self, email, role, invited_by, days=7):
        """Returns (invite, token). Inviting the same email again replaces the old link."""
        token = "inv_" + secrets.token_urlsafe(24)
        with self._lock:
            now = _now()
            self.db["invites"] = [i for i in self.db["invites"] if i["email"] != email and i["expires_at"] > now]
            inv = {"id": "ivt_" + secrets.token_hex(6), "sha": _sha(token), "email": email, "role": role,
                   "invited_by": invited_by, "created_at": now, "expires_at": now + days * 86400}
            self.db["invites"].append(inv)
            self._save("invites")
        return self._public_invite(inv), token

    def list_invites(self):
        now = _now()
        return [self._public_invite(i) for i in self.db["invites"] if i["expires_at"] > now]

    def find_invite(self, token):
        if not token:
            return None
        h, now = _sha(str(token)), _now()
        i = next((i for i in self.db["invites"] if i["sha"] == h and i["expires_at"] > now), None)
        return self._public_invite(i) if i else None

    def use_invite(self, token):
        with self._lock:
            h = _sha(str(token))
            self.db["invites"] = [i for i in self.db["invites"] if i["sha"] != h]
            self._save("invites")

    def revoke_invite(self, invite_id):
        with self._lock:
            before = len(self.db["invites"])
            self.db["invites"] = [i for i in self.db["invites"] if i["id"] != invite_id]
            if len(self.db["invites"]) == before:
                return False
            self._save("invites")
            return True

    # ---------- password-reset links ----------
    def create_reset(self, member_id, seconds, kind):
        """A one-time link to choose a new password. Only the token's hash is kept. Returns (token, expires_at)."""
        token = "rst_" + secrets.token_urlsafe(32)
        with self._lock:
            now = _now()
            self.db["resets"] = {k: v for k, v in self.db["resets"].items() if v["exp"] > now}
            self.db["resets"][_sha(token)] = {"member_id": member_id, "exp": now + seconds, "kind": kind, "created_at": now}
            self._save("resets")
        return token, now + seconds

    def reset_member(self, token):
        r = self.db["resets"].get(_sha(str(token or "")))
        if not r or r["exp"] < _now():
            return None
        m = self._member_rec(r["member_id"])
        return self._public_member(m) if m else None

    def use_reset(self, token, password):
        """Set a new password with a reset link. Ends the member's sessions and their other reset links.
        Returns the member, or None if the link is wrong, used or expired."""
        with self._lock:
            r = self.db["resets"].get(_sha(str(token or "")))
            m = self._member_rec(r["member_id"]) if r and r["exp"] >= _now() else None
            if not m:
                return None
            m["pw"] = self._hash_pw(password)
            self.db["resets"] = {k: v for k, v in self.db["resets"].items() if v["member_id"] != m["id"]}
            self.db["sessions"] = {k: v for k, v in self.db["sessions"].items() if v["member_id"] != m["id"]}
            for s in ("members", "resets", "sessions"):
                self._save(s)
            return self._public_member(m)

    # ---------- client portal links ----------
    def create_portal(self, user_id, days=30, created_by=""):
        """A private link where one end user (a client) sees their connected apps and can disconnect them.
        One link per client: a new link replaces the old one. Only the token's hash is kept.
        Returns (token, expires_at)."""
        token = "ptl_" + secrets.token_urlsafe(32)
        with self._lock:
            now = _now()
            self.db["portals"] = {k: v for k, v in self.db["portals"].items() if v["exp"] > now and v["user_id"] != user_id}
            self.db["portals"][_sha(token)] = {"user_id": user_id, "exp": now + days * 86400, "created_at": now,
                                               "created_by": created_by}
            self._save("portals")
        return token, now + days * 86400

    def portal_user(self, token):
        p = self.db["portals"].get(_sha(str(token or "")))
        return p["user_id"] if p and p["exp"] >= _now() else None

    def revoke_portals(self, user_id):
        with self._lock:
            before = len(self.db["portals"])
            self.db["portals"] = {k: v for k, v in self.db["portals"].items() if v["user_id"] != user_id}
            gone = before - len(self.db["portals"])
            if gone:
                self._save("portals")
        return gone

    # ---------- two-step sign-in (authenticator app codes) ----------
    def _member_rec(self, member_id):
        return next((m for m in self.db["members"] if m["id"] == member_id), None)

    def _totp_secret(self, t):
        try:
            return self._dec(t["secret"])
        except Exception:
            return None

    def two_step_status(self, member_id):
        t = (self._member_rec(member_id) or {}).get("totp") or {}
        on = bool(t.get("enabled"))
        return {"enabled": on, "recovery_codes_left": len(t.get("recovery", [])) if on else 0}

    def two_step_begin(self, member_id):
        """Make a new key for the authenticator app and keep it (encrypted), not yet switched on.
        Returns the key, or None when two-step sign-in is already on."""
        with self._lock:
            m = self._member_rec(member_id)
            if not m or (m.get("totp") or {}).get("enabled"):
                return None
            secret = totp.new_secret()
            m["totp"] = {"secret": self._enc(secret), "enabled": False}
            self._save("members")
            return secret

    def two_step_confirm(self, member_id, code):
        """Switch two-step sign-in on once the app shows a right code. Returns the one-time
        recovery codes (shown once; only their hashes are kept), or None if the code is wrong."""
        with self._lock:
            m = self._member_rec(member_id)
            t = (m or {}).get("totp")
            if not t or t.get("enabled"):
                return None
            secret = self._totp_secret(t)
            step = totp.match(secret, code) if secret else None
            if step is None:
                return None
            codes = [f"{secrets.token_hex(3)[:5]}-{secrets.token_hex(3)[:5]}" for _ in range(8)]
            t.update(enabled=True, last_step=step, enabled_at=_now(),
                     recovery=[_sha(self._recovery_key(c)) for c in codes])
            self._save("members")
            return codes

    @staticmethod
    def _recovery_key(code):
        return "".join(ch for ch in str(code or "").lower() if ch.isalnum())

    def two_step_check(self, member_id, code):
        """True for the current authenticator code (each code works once) or an unused recovery code."""
        with self._lock:
            t = (self._member_rec(member_id) or {}).get("totp") or {}
            if not t.get("enabled"):
                return False
            secret = self._totp_secret(t)
            step = totp.match(secret, code) if secret else None
            if step is not None:
                if step <= t.get("last_step", 0):
                    return False
                t["last_step"] = step
                self._save("members")
                return True
            h = _sha(self._recovery_key(code))
            if h in t.get("recovery", []):
                t["recovery"].remove(h)
                self._save("members")
                return True
            return False

    def two_step_disable(self, member_id):
        with self._lock:
            m = self._member_rec(member_id)
            if m and m.pop("totp", None) is not None:
                self._save("members")

    # ---------- saved agent chats ----------
    @staticmethod
    def _chat_summary(c):
        return {"id": c["id"], "title": c["title"], "user_id": c["user_id"], "created_at": c["created_at"],
                "updated_at": c["updated_at"], "messages": len(c["items"])}

    @staticmethod
    def _public_chat(c):
        return {k: v for k, v in c.items() if k != "member_id"}

    @staticmethod
    def _chat_title(items):
        first = next((i.get("text") for i in items if isinstance(i, dict) and i.get("role") == "user" and i.get("text")), "")
        text = " ".join(str(first).split())
        return (text[:60].rstrip() + "…") if len(text) > 60 else text or "New chat"

    @staticmethod
    def _chat_content(history, items):
        if not isinstance(history, list) or not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise ValueError("A chat needs a list of messages")
        if not items:
            raise ValueError("There is nothing to save yet")
        if len(json.dumps([history, items])) > MAX_CHAT_BYTES:
            raise ChatTooLarge("This chat is too long to save. Start a new chat to carry on.")
        return history, items

    def list_chats(self, member_id):
        """A member's saved chats, most recently used first, without the messages."""
        return [self._chat_summary(c) for c in self.db["chats"] if c["member_id"] == member_id]

    def get_chat(self, member_id, chat_id):
        c = next((c for c in self.db["chats"] if c["id"] == chat_id and c["member_id"] == member_id), None)
        return self._public_chat(c) if c else None

    def create_chat(self, member_id, user_id, history, items, title=None):
        history, items = self._chat_content(history, items)
        with self._lock:
            now = _now()
            c = {"id": "chat_" + secrets.token_hex(8), "member_id": member_id, "user_id": str(user_id or "")[:200],
                 "title": " ".join(str(title or "").split())[:80] or self._chat_title(items),
                 "history": history, "items": items, "created_at": now, "updated_at": now}
            mine = [c] + [x for x in self.db["chats"] if x["member_id"] == member_id]
            keep = {x["id"] for x in mine[:MAX_CHATS]}
            self.db["chats"] = [c] + [x for x in self.db["chats"] if x["member_id"] != member_id or x["id"] in keep]
            self._save("chats")
            return self._public_chat(c)

    def update_chat(self, member_id, chat_id, values):
        """Change a saved chat's messages and/or title. Returns it, or None if it isn't this member's."""
        with self._lock:
            c = next((c for c in self.db["chats"] if c["id"] == chat_id and c["member_id"] == member_id), None)
            if not c:
                return None
            if "items" in values or "history" in values:
                c["history"], c["items"] = self._chat_content(values.get("history", c["history"]),
                                                              values.get("items", c["items"]))
                self.db["chats"].remove(c)     # most recently used first
                self.db["chats"].insert(0, c)
            if "title" in values:
                c["title"] = " ".join(str(values["title"] or "").split())[:80] or self._chat_title(c["items"])
            c["updated_at"] = _now()
            self._save("chats")
            return self._public_chat(c)

    def delete_chat(self, member_id, chat_id):
        with self._lock:
            before = len(self.db["chats"])
            self.db["chats"] = [c for c in self.db["chats"] if not (c["id"] == chat_id and c["member_id"] == member_id)]
            if len(self.db["chats"]) == before:
                return False
            self._save("chats")
            return True

    # ---------- sessions ----------
    def create_session(self, member_id, days=7):
        token = "ses_" + secrets.token_urlsafe(32)
        with self._lock:
            now = _now()
            self.db["sessions"] = {k: v for k, v in self.db["sessions"].items() if v["exp"] > now}
            self.db["sessions"][_sha(token)] = {"member_id": member_id, "exp": now + days * 86400, "created_at": now}
            for m in self.db["members"]:
                if m["id"] == member_id:
                    m["last_login"] = now
            self._save("sessions")
            self._save("members")
        return token

    def session_member(self, token):
        if not token:
            return None
        s = self.db["sessions"].get(_sha(token))
        if not s or s["exp"] < _now():
            return None
        m = next((m for m in self.db["members"] if m["id"] == s["member_id"]), None)
        return self._public_member(m) if m else None

    def delete_session(self, token):
        with self._lock:
            if self.db["sessions"].pop(_sha(token or ""), None):
                self._save("sessions")

    # ---------- API keys ----------
    def create_api_key(self, name, toolkits=None, expires_at=None, rate_limit=None):
        """toolkits: None for a full-access key, or a list of app slugs the key is limited to.
        expires_at: unix time after which the key stops working. rate_limit: requests per minute."""
        with self._lock:
            key = {"id": "key_" + secrets.token_hex(6), "name": name,
                   "key": "ab_" + secrets.token_urlsafe(24), "created_at": _now(),
                   "toolkits": sorted(set(toolkits)) if toolkits else None,
                   "expires_at": expires_at, "rate_limit": rate_limit}
            self.db["api_keys"].append(key)
            self._save("api_keys")
            return key

    def list_api_keys(self):
        usage = self.key_usage()
        return [dict(k, usage=usage.get(k["id"], {"count": 0, "last_used": None})) for k in self.db["api_keys"]]

    def delete_api_key(self, key_id):
        with self._lock:
            before = len(self.db["api_keys"])
            self.db["api_keys"] = [k for k in self.db["api_keys"] if k["id"] != key_id]
            self._save("api_keys")
            return len(self.db["api_keys"]) != before

    def valid_api_key(self, value):
        return self.get_api_key(value) is not None

    def get_api_key(self, value):
        found = None
        for k in self.db["api_keys"]:
            if secrets.compare_digest(k["key"], value or ""):
                found = k
        if found and found.get("expires_at") and found["expires_at"] < _now():
            return None
        return found

    def touch_key(self, key_id):
        """Count a request made with this key and remember when it was last used."""
        now = _now()
        if self._supa:
            self._supa.touch_key(key_id, now)
            return
        if self._redis:
            self._redis.pipeline(["HINCRBY", PREFIX + "key_usage", key_id + ":count", 1],
                                 ["HSET", PREFIX + "key_usage", key_id + ":last", now])
            return
        with self._lock:
            u = self.db["key_usage"].setdefault(key_id, {"count": 0, "last_used": None})
            u["count"] += 1
            u["last_used"] = now
            # usage is persisted with the next regular save; avoid a disk write per request

    def key_usage(self):
        if self._supa:
            return {r["key_id"]: {"count": r["calls"], "last_used": r["last_used"]}
                    for r in self._supa.select("key_usage", select="key_id,calls,last_used")}
        if not self._redis:
            return dict(self.db.get("key_usage", {}))
        flat = self._redis.cmd("HGETALL", PREFIX + "key_usage") or []
        out = {}
        for field, val in zip(flat[::2], flat[1::2]):
            kid, _, kind = field.rpartition(":")
            u = out.setdefault(kid, {"count": 0, "last_used": None})
            u["count" if kind == "count" else "last_used"] = int(val)
        return out

    def rate_ok(self, key_id, limit):
        """Fixed one-minute window. Returns (allowed, seconds_until_reset)."""
        now = _now()
        window = now // 60
        reset = 60 - now % 60
        if self._supa:
            return self._supa.rate_hit(key_id, window) <= limit, reset
        if self._redis:
            name = f"{PREFIX}rl:{key_id}:{window}"
            count, _ = self._redis.pipeline(["INCR", name], ["EXPIRE", name, 120])
            return int(count) <= limit, reset
        with self._lock:
            self._rate = {k: v for k, v in self._rate.items() if k[1] >= window}
            self._rate[(key_id, window)] = self._rate.get((key_id, window), 0) + 1
            return self._rate[(key_id, window)] <= limit, reset

    # ---------- auth configs (e.g. OAuth client id/secret per toolkit) ----------
    def set_auth_config(self, toolkit, config):
        with self._lock:
            self.db["auth_configs"][toolkit] = self._enc(config)
            self._save("auth_configs")

    def get_auth_config(self, toolkit):
        blob = self.db["auth_configs"].get(toolkit)
        return self._dec(blob) if blob else None

    def auth_config_status(self):
        return {tk: True for tk in self.db["auth_configs"]}

    # ---------- connected accounts ----------
    def add_connection(self, toolkit, user_id, credentials, label=None):
        with self._lock:
            # one active connection per (user, toolkit): replace the old one
            self.db["connections"] = [c for c in self.db["connections"]
                                      if not (c["toolkit"] == toolkit and c["user_id"] == user_id)]
            conn = {"id": "ca_" + secrets.token_hex(6), "toolkit": toolkit, "user_id": user_id,
                    "label": label or "", "status": "ACTIVE", "created_at": _now(),
                    "secret": self._enc(credentials)}
            self.db["connections"].append(conn)
            self._save("connections")
        self._emit("account.connected", self._public(conn))
        return self._public(conn)

    def update_credentials(self, conn_id, credentials):
        with self._lock:
            for c in self.db["connections"]:
                if c["id"] == conn_id:
                    c["secret"] = self._enc(credentials)
            self._save("connections")

    def find_connection(self, toolkit, user_id):
        for c in self.db["connections"]:
            if c["toolkit"] == toolkit and c["user_id"] == user_id:
                return c["id"], self._dec(c["secret"])
        return None, None

    def list_connections(self, user_id=None):
        return [self._public(c) for c in self.db["connections"]
                if user_id is None or c["user_id"] == user_id]

    def delete_connection(self, conn_id):
        with self._lock:
            gone = [c for c in self.db["connections"] if c["id"] == conn_id]
            self.db["connections"] = [c for c in self.db["connections"] if c["id"] != conn_id]
            self._save("connections")
        for c in gone:
            self._emit("account.disconnected", self._public(c))
        return bool(gone)

    def delete_user(self, user_id):
        """Remove every connected account of one end user. Returns how many were removed."""
        ids = [c["id"] for c in self.db["connections"] if c["user_id"] == user_id]
        for cid in ids:
            self.delete_connection(cid)
        return len(ids)

    @staticmethod
    def _public(conn):
        return {k: v for k, v in conn.items() if k != "secret"}

    # ---------- OAuth state ----------
    def put_oauth_state(self, state, data):
        with self._lock:
            # drop states older than 15 minutes
            cutoff = _now() - 900
            self.db["oauth_states"] = {s: d for s, d in self.db["oauth_states"].items() if d["ts"] > cutoff}
            self.db["oauth_states"][state] = dict(data, ts=_now())
            self._save("oauth_states")

    def pop_oauth_state(self, state):
        with self._lock:
            data = self.db["oauth_states"].pop(state, None)
            self._save("oauth_states")
            return data

    # ---------- execution logs ----------
    def add_log(self, entry):
        with self._lock:
            entry = dict(entry, id="log_" + secrets.token_hex(5), ts=_now())
            if self._supa:  # one row per log; the database trims to the newest MAX_LOGS
                self._supa.push("logs", json.loads(json.dumps(entry, default=str)), MAX_LOGS)
            elif self._redis:  # a Redis list: no read-modify-write races between instances
                self._redis.pipeline(["LPUSH", PREFIX + "logs", json.dumps(entry, default=str)],
                                     ["LTRIM", PREFIX + "logs", 0, MAX_LOGS - 1])
            else:
                self.db["logs"].insert(0, entry)
                del self.db["logs"][MAX_LOGS:]
                self._save("logs")
        self._emit("tool.succeeded" if entry.get("successful") else "tool.failed", entry)
        return entry

    def list_logs(self, limit=100):
        if self._supa:
            return self._supa.newest("logs", limit)
        if self._redis:
            return [json.loads(x) for x in self._redis.cmd("LRANGE", PREFIX + "logs", 0, max(0, limit - 1))]
        return self.db["logs"][:limit]

    def clear_logs(self):
        with self._lock:
            if self._supa:
                self._supa.delete_all("logs", "seq")
            elif self._redis:
                self._redis.cmd("DEL", PREFIX + "logs")
            else:
                self.db["logs"] = []
                self._save("logs")

    # ---------- webhooks ----------
    def add_webhook(self, url, events, description=""):
        with self._lock:
            secret = "whsec_" + secrets.token_urlsafe(24)
            hook = {"id": "wh_" + secrets.token_hex(6), "url": url, "events": sorted(set(events)),
                    "description": description[:120], "active": True, "created_at": _now(),
                    "secret": self._enc(secret)}
            hooks = self.db["settings"].setdefault("webhooks", [])
            hooks.append(hook)
            self._save("settings")
            return dict(hook, secret=secret)

    def list_webhooks(self):
        return [dict(h, secret=self._dec(h["secret"])) for h in self.db["settings"].get("webhooks", [])]

    def update_webhook(self, hook_id, values):
        with self._lock:
            for h in self.db["settings"].get("webhooks", []):
                if h["id"] == hook_id:
                    h.update({k: v for k, v in values.items() if k in ("active", "events", "url", "description")})
                    self._save("settings")
                    return dict(h, secret=self._dec(h["secret"]))
        return None

    def delete_webhook(self, hook_id):
        with self._lock:
            hooks = self.db["settings"].get("webhooks", [])
            keep = [h for h in hooks if h["id"] != hook_id]
            self.db["settings"]["webhooks"] = keep
            self._save("settings")
            return len(keep) != len(hooks)

    def add_delivery(self, rec):
        with self._lock:
            if self._supa:
                self._supa.push("deliveries", json.loads(json.dumps(rec, default=str)), MAX_DELIVERIES)
            elif self._redis:
                self._redis.pipeline(["LPUSH", PREFIX + "deliveries", json.dumps(rec, default=str)],
                                     ["LTRIM", PREFIX + "deliveries", 0, MAX_DELIVERIES - 1])
            else:
                self.db["deliveries"].insert(0, rec)
                del self.db["deliveries"][MAX_DELIVERIES:]
                self._save("deliveries")

    def list_deliveries(self, limit=50):
        if self._supa:
            return self._supa.newest("deliveries", limit)
        if self._redis:
            return [json.loads(x) for x in self._redis.cmd("LRANGE", PREFIX + "deliveries", 0, max(0, limit - 1))]
        return self.db["deliveries"][:limit]

    def _emit(self, event, data):
        if not self.db["settings"].get("webhooks"):
            return
        import webhooks  # local import: webhooks uses this store for delivery records
        webhooks.emit(self, event, data)
