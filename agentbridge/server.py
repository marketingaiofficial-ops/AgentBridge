"""AgentBridge server: dashboard, REST API, MCP endpoint and hosted connect pages.

Run:  python server.py            (then open http://localhost:8787)
Env:  PORT (default 8787), HOST (default 127.0.0.1), PUBLIC_URL (default http://localhost:PORT)
"""
import html
import ipaddress
import json
import mimetypes
import os
import re
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import supabase_client  # noqa: E402

supabase_client.load_env_file()  # .env beside start.py; real environment variables win

import agent  # noqa: E402
import engine  # noqa: E402
import mailer  # noqa: E402
import qr  # noqa: E402
import totp  # noqa: E402
import webhooks  # noqa: E402
from engine import EngineError  # noqa: E402
from webhooks import WebhookError  # noqa: E402
from store import RANK, ChatTooLarge, Store  # noqa: E402
from toolkits import TOOLKITS, TOOLS  # noqa: E402

PORT = int(os.environ.get("PORT", 8787))
HOST = os.environ.get("HOST", "127.0.0.1")
PUBLIC_URL = os.environ.get("PUBLIC_URL", f"http://localhost:{PORT}").rstrip("/")
OAUTH_REDIRECT = f"{PUBLIC_URL}/oauth/callback"
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
VERSION = "0.2.0"
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
SUPABASE_URL_RE = re.compile(r"https://[a-z0-9]{8,40}\.supabase\.co")
_login_failures = {}  # email -> recent failure times (per server instance)
_reset_emails = {}    # email -> times a reset email was sent (per server instance)
ROLE_NAMES = {"owner": "Owner", "admin": "Admin", "developer": "Developer", "viewer": "Viewer"}

store = Store()
agent.STORE = store


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentBridge/" + VERSION

    # ---------- plumbing ----------
    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))

    def _send(self, status, body, ctype="application/json", headers=None):
        try:
            self._read_raw()
        except (OSError, ValueError):
            pass
        if isinstance(body, (dict, list)):
            body = json.dumps(body, indent=2, default=str)
        data = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text", "application/json")) else ""))
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _json(self, status, obj):
        self._send(status, obj)

    def _error(self, status, message):
        self._json(status, {"error": message})

    def _redirect(self, url):
        self.send_response(302)
        self.send_header("Location", url)
        self.end_headers()

    def _read_raw(self):
        """The request body, read once. Read even when the request is refused early, because Windows
        drops the connection if an answer goes out while the body is still unread."""
        if getattr(self, "_raw", None) is None:
            n = int(self.headers.get("Content-Length") or 0)
            self._raw = self.rfile.read(min(n, 20_000_000)) if n > 0 else b""
        return self._raw

    def _body(self):
        raw = self._read_raw()
        ctype = self.headers.get("Content-Type", "")
        if "application/x-www-form-urlencoded" in ctype:
            return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()}
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            raise EngineError("Request body must be valid JSON")

    def _is_local(self):
        try:
            return ipaddress.ip_address(self.client_address[0]).is_loopback
        except ValueError:
            return False

    def _authorized(self, query):
        key = self.headers.get("x-api-key") or (query.get("api_key") or [None])[0]
        auth = self.headers.get("Authorization", "")
        if not key and auth.lower().startswith("bearer "):
            key = auth[7:].strip()
        self._key = store.get_api_key(key)
        if self._key is None:
            return False
        if self._key.get("rate_limit"):
            allowed, reset = store.rate_ok(self._key["id"], int(self._key["rate_limit"]))
            if not allowed:
                raise EngineError(f"Rate limit reached for this API key ({self._key['rate_limit']} requests "
                                  f"per minute). Try again in {reset}s.", 429)
        store.touch_key(self._key["id"])
        return True

    # ---------- who is asking (for the audit log) ----------
    def _ip(self):
        fwd = self.headers.get("x-forwarded-for")
        return fwd.split(",")[0].strip() if fwd else self.client_address[0]

    def _who(self):
        me = getattr(self, "_actor", None)
        if me:
            return me["email"]
        key = getattr(self, "_key", None)
        return f"API key: {key['name']}" if key else "unknown"

    def _audit(self, action, target="", detail="", actor=None):
        store.add_audit({"action": action, "target": str(target or ""), "detail": str(detail or ""),
                         "actor": actor or self._who(), "ip": self._ip()})

    # ---------- roles ----------
    @staticmethod
    def _rank(member):
        return RANK.get(member["role"], 1)

    def _need(self, member, rank, what="do this"):
        if self._rank(member) < rank:
            who = ROLE_NAMES.get(member["role"], member["role"])
            if member["role"] == "viewer":
                raise EngineError("You have view-only access (Viewer), so you can look around but not change "
                                  "anything. Ask an owner or admin if you need more.", 403)
            need = "an owner or admin" if rank >= 2 else "a developer, admin or owner"
            raise EngineError(f"Only {need} can {what}. Your role is {who}.", 403)

    def _check_role(self, member, method, route):
        """What a signed-in teammate may do through the REST API. API keys without a session are
        limited by their own app scope instead."""
        if method in ("GET", "HEAD"):
            return
        self._need(member, 1, "make changes")
        if method == "DELETE" or route == "settings" or route.startswith("auth_configs/"):
            self._need(member, 2, "delete things or change workspace settings")

    # ---------- API key scopes ----------
    def _scope(self):
        """None for a full-access key, else the set of app slugs this key may use."""
        k = getattr(self, "_key", None)
        return set(k["toolkits"]) if k and k.get("toolkits") else None

    def _limit(self, toolkits):
        """Intersect a requested app list with the key's scope. Returns None (=all) or a list."""
        scope = self._scope()
        if scope is None:
            return toolkits
        return sorted(scope & set(toolkits)) if toolkits else sorted(scope)

    def _check_app(self, slug):
        scope = self._scope()
        if scope is not None and slug not in scope:
            raise EngineError(f"This API key can't use the '{slug}' app", 403)

    def _require_full(self):
        if self._scope() is not None:
            raise EngineError("This API key is limited to certain apps and can't manage the workspace", 403)

    # ---------- dispatch ----------
    def do_GET(self):
        self._dispatch("GET")

    def do_HEAD(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def _dispatch(self, method):
        self._raw = None
        url = urllib.parse.urlparse(self.path)
        path, query = url.path.rstrip("/") or "/", urllib.parse.parse_qs(url.query)
        try:
            if path.startswith("/api/v1/"):
                self._actor = None
                if self.headers.get("x-session") is not None:
                    # the dashboard: the signed-in teammate's role decides what they may do
                    me = self._member()
                    if not me:
                        return self._error(401, "Your session ended. Sign in again.")
                    self._actor, self._key = me, None
                    self._check_role(me, method, path[len("/api/v1/"):])
                elif not self._authorized(query):
                    return self._error(401, "Missing or invalid API key (send header x-api-key)")
                return self._api(method, path[len("/api/v1/"):], query)
            if path == "/mcp":
                return self._mcp(method, query)
            if path.startswith("/api/auth/"):
                return self._auth(method, path[len("/api/auth/"):], query)
            if path == "/api/dashboard/bootstrap":
                member = self._member()
                if not member:
                    return self._error(401, "Sign in to use the dashboard")
                key = None
                if member["role"] != "viewer":  # viewers only look, so their browser never holds a key
                    full = [k for k in store.db["api_keys"] if not k.get("toolkits") and not k.get("expires_at")]
                    key = (full[0] if full else store.create_api_key("Dashboard key"))["key"]
                return self._json(200, {"api_key": key, "user": member,
                                        "workspace_name": store.get_setting("workspace_name", "AgentBridge"),
                                        "agent_configured": agent.configured(),
                                        "public_url": PUBLIC_URL, "oauth_redirect": OAUTH_REDIRECT,
                                        "version": VERSION})
            m = re.fullmatch(r"/connect/([\w-]+)(/oauth)?", path)
            if m:
                return self._connect_page(method, m.group(1), bool(m.group(2)))
            if path == "/oauth/callback":
                return self._oauth_callback(query)
            m = re.fullmatch(r"/portal/([\w-]+)(/disconnect)?", path)
            if m:
                return self._portal(method, m.group(1), bool(m.group(2)), query)
            if method == "GET":
                return self._static(path)
            return self._error(404, "Not found")
        except WebhookError as e:
            return self._error(400, str(e))
        except EngineError as e:
            if path.startswith(("/connect", "/oauth", "/portal")):
                return self._page(e.status, "Something went wrong", f"<p>{html.escape(str(e))}</p>")
            return self._error(e.status, str(e))

    # ---------- accounts: sign-up, sign-in, team ----------
    def _member(self):
        return store.session_member(self.headers.get("x-session", ""))

    def _auth(self, method, route, query=None):
        query = query or {}
        self._actor = None
        if route == "status" and method == "GET":
            # Public, no secrets: what the sign-in page needs.
            return self._json(200, {
                "workspace_name": store.get_setting("workspace_name", "AgentBridge"),
                "has_members": store.has_members(),
                "needs_code": not self._is_local(),
                "apps": len(TOOLKITS), "tools": len(TOOLS), "version": VERSION,
                "app_list": [{"name": t.name, "color": t.color} for t in TOOLKITS.values()]})

        # ---------- invites, forgot password: used before signing in ----------
        m = re.fullmatch(r"invite/([\w-]+)", route)
        if m and method == "GET":
            inv = store.find_invite(m.group(1))
            if not inv:
                raise EngineError("This invite link has expired or was already used. Ask for a new one.", 404)
            return self._json(200, {"email": inv["email"], "role": inv["role"], "expires_at": inv["expires_at"],
                                    "workspace_name": store.get_setting("workspace_name", "AgentBridge")})
        if route == "forgot" and method == "POST":
            return self._forgot(self._body())
        m = re.fullmatch(r"reset/([\w-]+)", route)
        if m and method == "GET":
            who = store.reset_member(m.group(1))
            if not who:
                raise EngineError("This reset link has expired or was already used. Ask for a new one.", 404)
            return self._json(200, {"email": who["email"]})
        if route == "reset" and method == "POST":
            b = self._body()
            if len(b.get("password") or "") < 8:
                raise EngineError("Use a password with at least 8 characters")
            who = store.use_reset(b.get("token"), b["password"])
            if not who:
                raise EngineError("This reset link has expired or was already used. Ask for a new one.")
            _login_failures.pop(who["email"], None)
            self._audit("password.reset", who["email"], "New password chosen with a reset link; signed out everywhere",
                        actor=who["email"])
            return self._json(200, {"ok": True, "email": who["email"]})

        if route == "signup" and method == "POST":
            b = self._body()
            email, password = (b.get("email") or "").strip().lower(), b.get("password") or ""
            invite = store.find_invite(b.get("invite")) if b.get("invite") else None
            if b.get("invite") and not invite:
                raise EngineError("This invite link has expired or was already used. Ask for a new one.")
            if invite and email != invite["email"]:
                raise EngineError(f"This invite is for {invite['email']}. Create the account with that email.")
            if not invite and not self._is_local():
                raise EngineError("You need an invite to join this workspace. Ask the workspace owner or an "
                                  "admin to invite you by email.", 403)
            if not EMAIL_RE.fullmatch(email):
                raise EngineError("Enter a valid email address")
            if len(password) < 8:
                raise EngineError("Use a password with at least 8 characters")
            role = invite["role"] if invite else "developer" if store.has_members() else "owner"
            try:
                member = store.create_member(email, b.get("name") or "", password, role)
            except ValueError as e:
                raise EngineError(str(e), 409)
            if invite:
                store.use_invite(b["invite"])
                self._audit("invite.accepted", email, f"Joined as {ROLE_NAMES[role]}", actor=email)
            self._audit("account.created", email, f"Role: {ROLE_NAMES[role]}", actor=email)
            token = store.create_session(member["id"], 30 if b.get("remember") else 1)
            return self._json(201, {"token": token, "user": member})

        if route == "login" and method == "POST":
            b = self._body()
            email = (b.get("email") or "").strip().lower()
            now = time.time()
            recent = [t for t in _login_failures.get(email, []) if t > now - 600]
            if len(recent) >= 8:
                raise EngineError("Too many failed attempts. Wait 10 minutes and try again.", 429)
            member = store.check_password(email, b.get("password"))
            if not member:
                _login_failures[email] = recent + [now]
                self._audit("signin.failed", email, "Wrong email or password")
                time.sleep(0.4)
                raise EngineError("Email or password is incorrect", 401)
            if member.get("two_step"):
                code = str(b.get("code") or "").strip()
                if not code:  # the password is right: the sign-in page now asks for the code
                    return self._json(200, {"two_step": True})
                if not store.two_step_check(member["id"], code):
                    _login_failures[email] = recent + [now]
                    self._audit("signin.failed", email, "Wrong two-step code")
                    time.sleep(0.4)
                    raise EngineError("That code isn't right. Enter the newest 6-digit code from your "
                                      "authenticator app, or one of your recovery codes.", 401)
            _login_failures.pop(email, None)
            token = store.create_session(member["id"], 30 if b.get("remember") else 1)
            self._audit("signin", email, "With two-step code" if member.get("two_step") else "", actor=email)
            return self._json(200, {"token": token, "user": member})

        if route == "logout" and method == "POST":
            who = self._member()
            store.delete_session(self.headers.get("x-session", ""))
            if who:
                self._audit("signout", who["email"], actor=who["email"])
            return self._json(200, {"ok": True})

        me = self._member()
        if not me:
            raise EngineError("Sign in first", 401)
        self._actor = me
        if route == "me" and method == "GET":
            return self._json(200, me)
        if route == "password" and method == "POST":
            b = self._body()
            if not store.check_password(me["email"], b.get("current_password")):
                raise EngineError("Your current password isn't right", 403)
            if len(b.get("new_password") or "") < 8:
                raise EngineError("Use a new password with at least 8 characters")
            store.set_password(me["id"], b["new_password"])
            self._audit("password.changed", me["email"])
            return self._json(200, {"ok": True})
        if route == "members" and method == "GET":
            return self._json(200, {"items": store.list_members()})

        # two-step sign-in: a code from an authenticator app, asked for after the password
        if route == "two-step" and method == "GET":
            return self._json(200, store.two_step_status(me["id"]))
        if route == "two-step/setup" and method == "POST":
            if not store.check_password(me["email"], self._body().get("password")):
                raise EngineError("Your password isn't right", 403)
            secret = store.two_step_begin(me["id"])
            if not secret:
                raise EngineError("Two-step sign-in is already on for your account", 409)
            link, grid = None, None
            for issuer in (store.get_setting("workspace_name", "AgentBridge"), "AgentBridge"):
                link = totp.uri(secret, me["email"], issuer)
                try:
                    grid = qr.matrix(link)
                    break
                except ValueError:  # a very long workspace name: use the short one in the QR code
                    continue
            return self._json(200, {"secret": secret, "uri": link, "qr": grid})
        if route == "two-step/enable" and method == "POST":
            codes = store.two_step_confirm(me["id"], self._body().get("code"))
            if codes is None:
                raise EngineError("That code isn't right. Type the newest 6-digit code your authenticator app "
                                  "shows for this account.", 400)
            self._audit("two_step.enabled", me["email"])
            return self._json(200, {"enabled": True, "recovery_codes": codes})
        if route == "two-step/disable" and method == "POST":
            b, now = self._body(), time.time()
            recent = [t for t in _login_failures.get(me["email"], []) if t > now - 600]
            if len(recent) >= 8:
                raise EngineError("Too many failed attempts. Wait 10 minutes and try again.", 429)
            if not store.check_password(me["email"], b.get("password")) or \
                    not store.two_step_check(me["id"], str(b.get("code") or "")):
                _login_failures[me["email"]] = recent + [now]
                raise EngineError("Your password or the code isn't right", 403)
            store.two_step_disable(me["id"])
            self._audit("two_step.disabled", me["email"])
            return self._json(200, store.two_step_status(me["id"]))

        # saved agent chats: each member's own conversations, kept so they can be reopened
        m = re.fullmatch(r"chats(?:/(\w+))?", route)
        if m:
            chat_id = m.group(1)
            try:
                if not chat_id and method == "GET":
                    return self._json(200, {"items": store.list_chats(me["id"])})
                if not chat_id and method == "POST":
                    b = self._body()
                    return self._json(201, store.create_chat(me["id"], b.get("user_id"), b.get("history"),
                                                             b.get("items"), b.get("title")))
                if chat_id and method == "GET":
                    chat = store.get_chat(me["id"], chat_id)
                elif chat_id and method == "POST":
                    b = self._body()
                    chat = store.update_chat(me["id"], chat_id, {k: b[k] for k in ("title", "history", "items") if k in b})
                elif chat_id and method == "DELETE":
                    chat = {"deleted": True} if store.delete_chat(me["id"], chat_id) else None
                else:
                    return self._error(404, f"No route: {method} /api/auth/{route}")
            except ChatTooLarge as e:
                raise EngineError(str(e), 413)
            except ValueError as e:
                raise EngineError(str(e), 400)
            if chat is None:
                raise EngineError("That saved chat doesn't exist any more", 404)
            return self._json(200, chat)
        if route == "database" and method == "GET":
            # can_connect: only a server on your own computer can switch itself; a hosted one is
            # pointed at its database with the host's environment variables.
            hosted = bool(os.environ.get("VERCEL")) or not self._is_local()
            return self._json(200, dict(store.database_info(), hosted=hosted,
                                        can_connect=store.backend == "file" and not hosted and me["role"] == "owner",
                                        suggested_url=os.environ.get("SUPABASE_URL", "")))
        if route == "database" and method == "POST":
            if me["role"] != "owner":
                raise EngineError("Only the workspace owner can change where data is saved", 403)
            if os.environ.get("VERCEL") or not self._is_local():
                raise EngineError("On a hosted server, set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the "
                                  "host's settings instead.", 400)
            if store.backend != "file":
                raise EngineError("This workspace is already saved in a database.", 409)
            b = self._body()
            url, key = (b.get("url") or "").strip().rstrip("/"), (b.get("key") or "").strip()
            if not SUPABASE_URL_RE.fullmatch(url):
                raise EngineError("The project URL should look like https://abcd1234.supabase.co")
            if supabase_client.key_role(key) == "public":
                raise EngineError("That is the public key. Paste the secret key (it starts with sb_secret_, "
                                  "or is called service_role on older projects).")
            if not 20 <= len(key) <= 2000 or any(c.isspace() for c in key):
                raise EngineError("That doesn't look like a Supabase secret key.")
            try:
                copied = store.connect_supabase(url, key, me["email"])
            except (supabase_client.SupabaseError, ValueError) as e:
                raise EngineError(str(e), 400)
            values = {"SUPABASE_URL": url, "SUPABASE_SERVICE_ROLE_KEY": key}
            if not os.environ.get("AGENTBRIDGE_SECRET_KEY") and store.secret_key_text():
                values["AGENTBRIDGE_SECRET_KEY"] = store.secret_key_text()
            supabase_client.write_env_values(values)  # so the next start uses Supabase too
            os.environ.update(SUPABASE_URL=url, SUPABASE_SERVICE_ROLE_KEY=key)
            self._audit("database.moved", supabase_client.project_ref(url) or url, "Data moved from this computer to Supabase")
            return self._json(200, dict(store.database_info(), copied=copied, hosted=False, can_connect=False))
        m = re.fullmatch(r"members/(\w+)(/reset-link)?", route)
        if m:
            target = next((x for x in store.list_members() if x["id"] == m.group(1)), None)
            if method == "DELETE" and not m.group(2):
                if m.group(1) == me["id"]:
                    raise EngineError("You can't remove yourself")
                self._need(me, 2, "remove teammates")
                if not target:
                    return self._json(404, {"deleted": False})
                if self._rank(target) >= self._rank(me):
                    raise EngineError("You can only remove teammates whose role is below yours", 403)
                store.delete_member(target["id"])
                self._audit("member.removed", target["email"], f"Was {ROLE_NAMES[target['role']]}")
                return self._json(200, {"deleted": True})
            if method == "POST" and not m.group(2):
                role = self._body().get("role")
                if role == "owner":
                    raise EngineError("A workspace has one owner. Choose Admin, Developer or Viewer.")
                if role not in ("admin", "developer", "viewer"):
                    raise EngineError("Role must be admin, developer or viewer")
                if m.group(1) == me["id"]:
                    raise EngineError("You can't change your own role")
                self._need(me, 2, "change roles")
                if not target:
                    raise EngineError("That teammate doesn't exist any more", 404)
                if self._rank(target) >= self._rank(me) or RANK[role] >= self._rank(me):
                    raise EngineError("You can only change teammates, and give roles, below your own role", 403)
                old = target["role"]
                updated = store.set_role(target["id"], role)
                if old != role:
                    self._audit("member.role_changed", target["email"], f"{ROLE_NAMES[old]} → {ROLE_NAMES[role]}")
                return self._json(200, updated)
            if method == "POST" and m.group(2):
                self._need(me, 2, "make reset links")
                if not target:
                    raise EngineError("That teammate doesn't exist any more", 404)
                if self._rank(target) >= self._rank(me):
                    raise EngineError("You can only make reset links for teammates whose role is below yours", 403)
                token, exp = store.create_reset(target["id"], 86400, "admin")
                self._audit("password.reset_link_created", target["email"], "Link valid for 24 hours")
                return self._json(200, {"link": f"{PUBLIC_URL}/?reset={token}", "expires_at": exp})

        if route == "invites" and method == "GET":
            self._need(me, 2, "see invites")
            return self._json(200, {"items": store.list_invites()})
        if route == "invites" and method == "POST":
            self._need(me, 2, "invite teammates")
            b = self._body()
            email, role = (b.get("email") or "").strip().lower(), b.get("role") or "developer"
            if role not in ("admin", "developer", "viewer"):
                raise EngineError("Role must be admin, developer or viewer")
            if RANK[role] >= self._rank(me):
                raise EngineError("You can only invite people with a role below yours", 403)
            if not EMAIL_RE.fullmatch(email):
                raise EngineError("Enter a valid email address")
            if store.member_by_email(email):
                raise EngineError("That person is already in this workspace", 409)
            inv, token = store.create_invite(email, role, me["email"])
            link = f"{PUBLIC_URL}/?invite={token}"
            out = {"invite": inv, "link": link, "email_sent": False}
            if mailer.configured(store):
                ws = store.get_setting("workspace_name", "AgentBridge")
                try:
                    mailer.send(store, email, f"{me['name']} invited you to {ws}",
                                f"Hi,\n\n{me['name']} ({me['email']}) invited you to join the {ws} workspace "
                                f"as {ROLE_NAMES[role]}.\n\nAccept the invite and create your account:\n{link}\n\n"
                                "This link works once and expires in 7 days. If you weren't expecting it, you can "
                                "ignore this email.\n")
                    out["email_sent"] = True
                except mailer.MailError as e:
                    out["email_error"] = str(e)
            self._audit("invite.created", email, f"As {ROLE_NAMES[role]}" + ("; emailed" if out["email_sent"] else "; link copied"))
            return self._json(201, out)
        m = re.fullmatch(r"invites/(\w+)", route)
        if m and method == "DELETE":
            self._need(me, 2, "cancel invites")
            inv = next((i for i in store.list_invites() if i["id"] == m.group(1)), None)
            ok = store.revoke_invite(m.group(1))
            if ok:
                self._audit("invite.revoked", inv["email"] if inv else m.group(1))
            return self._json(200 if ok else 404, {"deleted": ok})

        # ---------- email (for invites and password resets) ----------
        if route == "email" and method == "GET":
            self._need(me, 2, "see email settings")
            return self._json(200, mailer.public(mailer.config(store)))
        if route == "email" and method == "POST":
            self._need(me, 2, "change email settings")
            b = self._body()
            cfg = dict(store.get_setting("email_smtp") or {})
            for k in ("host", "username", "from"):
                if k in b:
                    cfg[k] = str(b.get(k) or "").strip()[:200]
            if "port" in b:
                try:
                    cfg["port"] = int(b["port"])
                    assert 1 <= cfg["port"] <= 65535
                except (TypeError, ValueError, AssertionError):
                    raise EngineError("Port must be a number such as 587 or 465")
            if "security" in b:
                if b["security"] not in mailer.SECURITY:
                    raise EngineError("Security must be starttls, ssl or none")
                cfg["security"] = b["security"]
            if cfg.get("host") and "@" not in cfg.get("from", "") and "@" not in cfg.get("username", ""):
                raise EngineError("Enter the address emails come from, such as no-reply@yourcompany.com")
            cfg.setdefault("port", 587)
            cfg.setdefault("security", "starttls")
            store.update_settings({"email_smtp": cfg if cfg.get("host") else None})
            if b.get("password"):
                store.set_secret("smtp_password", str(b["password"]))
            if not cfg.get("host"):
                store.set_secret("smtp_password", "")
            self._audit("email.settings_changed", cfg.get("host") or "turned off",
                        "Mail server settings saved" + (" with a new password" if b.get("password") else ""))
            return self._json(200, mailer.public(mailer.config(store)))
        if route == "email/test" and method == "POST":
            self._need(me, 2, "send test emails")
            ws = store.get_setting("workspace_name", "AgentBridge")
            try:
                mailer.send(store, me["email"], f"Test email from {ws}",
                            f"Hi {me['name']},\n\nThis is a test email from {ws}. Email is set up correctly, "
                            "so invites and password-reset links will now be emailed.\n")
            except mailer.MailError as e:
                raise EngineError(str(e))
            return self._json(200, {"ok": True, "to": me["email"]})

        # ---------- audit log ----------
        if route == "audit" and method == "GET":
            self._need(me, 2, "read the audit log")
            first = lambda k, d=None: (query.get(k) or [d])[0]  # noqa: E731
            try:
                limit = int(first("limit", 200))
            except ValueError:
                limit = 200
            return self._json(200, {"items": store.list_audit(limit, first("action"))})
        return self._error(404, f"No route: {method} /api/auth/{route}")

    def _forgot(self, b):
        """Email a reset link. The answer is the same whether or not the account exists."""
        email, on = (b.get("email") or "").strip().lower(), mailer.configured(store)
        member = store.member_by_email(email) if EMAIL_RE.fullmatch(email) else None
        if on and member:
            now = time.time()
            sent = [t for t in _reset_emails.get(email, []) if t > now - 900]
            if len(sent) < 3:
                _reset_emails[email] = sent + [now]
                token, _ = store.create_reset(member["id"], 3600, "email")
                ws = store.get_setting("workspace_name", "AgentBridge")
                try:
                    mailer.send(store, email, f"Reset your {ws} password",
                                f"Hi {member['name']},\n\nSomeone asked to reset the password for your {ws} account "
                                f"({email}). To choose a new password, open this link:\n{PUBLIC_URL}/?reset={token}\n\n"
                                "The link works once and expires in 1 hour. If you didn't ask for this, ignore this "
                                "email; your password stays the same.\n")
                    self._audit("password.reset_requested", email, "Reset link emailed", actor="Not signed in")
                except mailer.MailError as e:
                    print(f"[mail] Reset email to {email} failed: {e}", flush=True)
        msg = ("If an account uses that email, a link to reset the password is on its way. Check your inbox." if on else
               "Email isn't set up on this workspace yet, so no email was sent. Ask the workspace owner or an "
               "admin for a reset link.")
        return self._json(200, {"ok": True, "email_configured": on, "message": msg})

    # ---------- REST API ----------
    def _api(self, method, route, q):
        first = lambda k, d=None: (q.get(k) or [d])[0]  # noqa: E731
        csv = lambda k: [x for x in (first(k) or "").split(",") if x] or None  # noqa: E731

        if route == "toolkits" and method == "GET":
            configured = store.auth_config_status()
            out = []
            scope = self._scope()
            for tk in TOOLKITS.values():
                if scope is not None and tk.slug not in scope:
                    continue
                d = tk.to_dict()
                if tk.auth["type"] == "oauth2":
                    d["auth"]["configured"] = configured.get(tk.slug, False)
                    d["auth"]["redirect_uri"] = OAUTH_REDIRECT
                out.append(d)
            return self._json(200, {"items": out})

        m = re.fullmatch(r"auth_configs/(\w+)", route)
        if m and method == "POST":
            self._require_full()
            tk = TOOLKITS.get(m.group(1))
            if not tk or tk.auth["type"] != "oauth2":
                raise EngineError("Only OAuth toolkits take an auth config", 404)
            b = self._body()
            if not b.get("client_id") or not b.get("client_secret"):
                raise EngineError("client_id and client_secret are required")
            store.set_auth_config(tk.slug, {"client_id": b["client_id"].strip(),
                                            "client_secret": b["client_secret"].strip()})
            self._audit("oauth_app.configured", tk.name, "Sign-in app (OAuth client) saved")
            return self._json(200, {"ok": True})

        if route == "tools" and method == "GET":
            apps = self._limit(csv("toolkits"))
            items = [] if apps == [] else engine.list_tools(apps, first("format", "raw"), first("search"), csv("tools"))
            return self._json(200, {"items": items})

        m = re.fullmatch(r"tools/(\w+)", route)
        if m and method == "GET":
            t = TOOLS.get(m.group(1))
            if not t:
                raise EngineError("Unknown tool", 404)
            self._check_app(t.toolkit.slug)
            return self._json(200, engine.format_tool(t, first("format", "raw")))

        if route == "tools/execute" and method == "POST":
            b = self._body()
            if b.get("tool") in TOOLS:
                self._check_app(TOOLS[b["tool"]].toolkit.slug)
            res = engine.execute(store, b.get("tool"), b.get("user_id"), b.get("arguments") or {},
                                 source=b.get("source", "api"))
            return self._json(200, res)

        if route.startswith(("connected_accounts", "logs", "api_keys", "users", "settings", "webhooks", "portal_links")):
            self._require_full()

        if route == "users" and method == "GET":
            return self._json(200, {"items": self._users_summary()})
        m = re.fullmatch(r"users/([^/]+)", route)
        if m and method == "DELETE":
            removed = store.delete_user(urllib.parse.unquote(m.group(1)))
            self._audit("end_user.removed", urllib.parse.unquote(m.group(1)), f"{removed} connected app(s) removed")
            return self._json(200, {"removed_connections": removed})

        if route == "settings" and method == "GET":
            return self._json(200, {"workspace_name": store.get_setting("workspace_name", "AgentBridge"),
                                    "storage": store.backend, "encrypted": store.encrypted,
                                    "agent_configured": agent.configured(), "agent_model": agent.model(),
                                    "agent_models": agent.MODELS, "agent_key_source": agent.key_source(),
                                    "agent_key_hint": agent.key_hint(),
                                    "version": VERSION, "public_url": PUBLIC_URL,
                                    "apps": len(TOOLKITS), "tools": len(TOOLS)})
        if route == "settings" and method == "POST":
            b = self._body()
            out, changed = {"ok": True}, []
            if "workspace_name" in b:
                name = (b.get("workspace_name") or "").strip()
                if not name or len(name) > 60:
                    raise EngineError("Workspace name must be 1-60 characters")
                store.update_settings({"workspace_name": name})
                changed.append("workspace name")
            if "agent_model" in b:
                if b["agent_model"] not in agent.MODELS:
                    raise EngineError("Pick one of: " + ", ".join(agent.MODELS))
                store.update_settings({"agent_model": b["agent_model"]})
                changed.append("agent model")
            if "anthropic_api_key" in b:
                key = (b.get("anthropic_api_key") or "").strip()
                if key:
                    if not key.startswith("sk-ant-") or len(key) < 30 or len(key) > 400:
                        raise EngineError("That doesn't look like a Claude API key. Keys start with sk-ant-")
                    ok, msg = agent.check_key(key)
                    if not ok:
                        raise EngineError(msg)
                    out["message"] = msg
                store.set_secret("anthropic_api_key", key)
                changed.append("Claude API key " + ("added" if key else "removed"))
            if changed:
                self._audit("settings.changed", "Workspace", "Changed: " + ", ".join(changed))
            out.update({"agent_configured": agent.configured(), "agent_key_source": agent.key_source(),
                        "agent_key_hint": agent.key_hint(), "agent_model": agent.model()})
            return self._json(200, out)

        if route == "webhooks" and method == "GET":
            return self._json(200, {"items": store.list_webhooks(), "events": webhooks.EVENTS})
        if route == "webhooks" and method == "POST":
            b = self._body()
            events = b.get("events") or []
            if not events or any(e not in webhooks.EVENTS for e in events):
                raise EngineError("Pick at least one event: " + ", ".join(webhooks.EVENTS))
            webhooks.check_url((b.get("url") or "").strip())
            hook = store.add_webhook(b["url"].strip(), events, b.get("description") or "")
            self._audit("webhook.created", hook["url"], ", ".join(events))
            return self._json(201, hook)
        if route == "webhooks/deliveries" and method == "GET":
            return self._json(200, {"items": store.list_deliveries(int(first("limit", 50)))})
        m = re.fullmatch(r"webhooks/(\w+)/test", route)
        if m and method == "POST":
            return self._json(200, webhooks.send_test(store, m.group(1)))
        m = re.fullmatch(r"webhooks/(\w+)", route)
        if m and method == "POST":
            hook = store.update_webhook(m.group(1), self._body())
            if hook:
                self._audit("webhook.updated", hook["url"])
            return self._json(200 if hook else 404, hook or {"error": "Webhook not found"})
        if m and method == "DELETE":
            hook = next((h for h in store.list_webhooks() if h["id"] == m.group(1)), None)
            ok = store.delete_webhook(m.group(1))
            if ok:
                self._audit("webhook.deleted", hook["url"] if hook else m.group(1))
            return self._json(200 if ok else 404, {"deleted": ok})

        if route == "logs" and method == "DELETE":
            store.clear_logs()
            self._audit("logs.cleared", "Logs")
            return self._json(200, {"ok": True})

        if route == "connected_accounts" and method == "GET":
            return self._json(200, {"items": store.list_connections(first("user_id"))})

        if route == "connected_accounts" and method == "POST":
            # Direct connection with an API key (server-to-server).
            b = self._body()
            tk = TOOLKITS.get(b.get("toolkit"))
            if not tk or tk.auth["type"] != "api_key":
                raise EngineError("toolkit must be an API-key toolkit; use connect_links for OAuth apps")
            creds = b.get("credentials") or {}
            for f in tk.auth["fields"]:
                if not creds.get(f["name"]):
                    raise EngineError(f"credentials.{f['name']} is required")
            if not b.get("user_id"):
                raise EngineError("user_id is required")
            if b.get("validate", True):
                engine.validate_api_key_connection(tk, creds)
            conn = store.add_connection(tk.slug, b["user_id"], creds)
            self._audit("app.connected", f"{tk.name} for {b['user_id']}")
            return self._json(201, conn)

        m = re.fullmatch(r"connected_accounts/(\w+)", route)
        if m and method == "DELETE":
            conn = next((c for c in store.list_connections() if c["id"] == m.group(1)), None)
            ok = store.delete_connection(m.group(1))
            if ok:
                tk = TOOLKITS.get(conn["toolkit"]) if conn else None
                self._audit("app.disconnected", f"{tk.name if tk else conn['toolkit']} for {conn['user_id']}" if conn else m.group(1))
            return self._json(200 if ok else 404, {"deleted": ok})

        if route == "portal_links" and method == "POST":
            b = self._body()
            uid = str(b.get("user_id") or "").strip()
            if not uid:
                raise EngineError("user_id is required")
            days = int(b.get("days") or 30)
            if not 1 <= days <= 365:
                raise EngineError("days must be between 1 and 365")
            token, exp = store.create_portal(uid, days, self._who())
            self._audit("portal_link.created", uid, f"Works for {days} day{'s' if days != 1 else ''}")
            return self._json(201, {"url": f"{PUBLIC_URL}/portal/{token}", "user_id": uid, "expires_at": exp})
        m = re.fullmatch(r"portal_links/([^/]+)", route)
        if m and method == "DELETE":
            uid = urllib.parse.unquote(m.group(1))
            gone = store.revoke_portals(uid)
            if gone:
                self._audit("portal_link.revoked", uid)
            return self._json(200, {"revoked": gone})

        if route == "connect_links" and method == "POST":
            b = self._body()
            self._check_app(b.get("toolkit") or "")
            return self._json(201, engine.create_connect_link(store, b.get("toolkit"), b.get("user_id"),
                                                              PUBLIC_URL, b.get("return_to")))

        if route == "logs" and method == "GET":
            return self._json(200, {"items": store.list_logs(int(first("limit", 100)))})

        if route == "api_keys" and method == "GET":
            items = store.list_api_keys()
            if self._actor and self._actor["role"] == "viewer":  # viewers see that keys exist, not their values
                items = [dict(k, key=k["key"][:5] + "••••••" + k["key"][-4:]) for k in items]
            return self._json(200, {"items": items})
        if route == "api_keys" and method == "POST":
            b = self._body()
            apps = b.get("toolkits") or None
            if apps is not None:
                if not isinstance(apps, list) or any(a not in TOOLKITS for a in apps):
                    raise EngineError("toolkits must be a list of app slugs")
            expires_at = rate = None
            if b.get("expires_in_days"):
                days = int(b["expires_in_days"])
                if not 1 <= days <= 3650:
                    raise EngineError("expires_in_days must be between 1 and 3650")
                expires_at = int(time.time()) + days * 86400
            if b.get("rate_limit"):
                rate = int(b["rate_limit"])
                if not 1 <= rate <= 100000:
                    raise EngineError("rate_limit must be between 1 and 100000 requests per minute")
            key = store.create_api_key((b.get("name") or "Untitled key")[:60], apps, expires_at, rate)
            self._audit("api_key.created", key["name"], ("Limited to " + ", ".join(apps)) if apps else "Full access")
            return self._json(201, key)
        m = re.fullmatch(r"api_keys/(\w+)", route)
        if m and method == "DELETE":
            full = [k for k in store.list_api_keys() if not k.get("toolkits") and not k.get("expires_at")]
            if len(full) <= 1 and any(k["id"] == m.group(1) for k in full):
                raise EngineError("You can't delete your last full-access API key")
            gone = next((k for k in store.list_api_keys() if k["id"] == m.group(1)), None)
            ok = store.delete_api_key(m.group(1))
            if ok:
                self._audit("api_key.deleted", gone["name"] if gone else m.group(1))
            return self._json(200 if ok else 404, {"deleted": ok})

        if route == "agent/status" and method == "GET":
            return self._json(200, {"configured": agent.configured(), "model": agent.model()})
        if route == "agent/chat" and method == "POST":
            b = self._body()
            return self._json(200, agent.chat(store, b.get("user_id"), b.get("messages") or [], b.get("message"),
                                              b.get("toolkits") or None, self._scope()))

        return self._error(404, f"No route: {method} /api/v1/{route}")

    def _users_summary(self):
        users = {}

        def u(uid):
            return users.setdefault(uid, {"user_id": uid, "apps": [], "calls": 0, "errors": 0,
                                          "last_active": None, "first_seen": None})
        for c in store.list_connections():
            x = u(c["user_id"])
            x["apps"].append(c["toolkit"])
            x["first_seen"] = min(filter(None, [x["first_seen"], c["created_at"]]))
            x["last_active"] = max(filter(None, [x["last_active"], c["created_at"]]))
        for log in store.list_logs(300):
            if not log.get("user_id"):
                continue
            x = u(log["user_id"])
            x["calls"] += 1
            x["errors"] += 0 if log.get("successful") else 1
            x["last_active"] = max(filter(None, [x["last_active"], log["ts"]]))
            x["first_seen"] = min(filter(None, [x["first_seen"], log["ts"]]))
        return sorted(users.values(), key=lambda x: -(x["last_active"] or 0))

    # ---------- MCP (Streamable HTTP, JSON responses) ----------
    def _mcp(self, method, q):
        if method != "POST":
            return self._send(405, {"error": "Use POST for MCP JSON-RPC"}, headers={"Allow": "POST"})
        if not self._authorized(q):
            return self._error(401, "Missing or invalid API key (header x-api-key or ?api_key=)")
        user_id = (q.get("user_id") or ["default"])[0]
        toolkits = self._limit([x for x in ((q.get("toolkits") or [""])[0]).split(",") if x] or None)
        msg = self._body()
        batch = msg if isinstance(msg, list) else [msg]
        replies = [r for r in (self._mcp_one(m, user_id, toolkits) for m in batch) if r is not None]
        if not replies:
            return self._send(202, b"", "application/json")
        return self._json(200, replies if isinstance(msg, list) else replies[0])

    def _mcp_one(self, m, user_id, toolkits):
        rid, meth, params = m.get("id"), m.get("method", ""), m.get("params") or {}
        if rid is None:  # notification
            return None
        ok = lambda result: {"jsonrpc": "2.0", "id": rid, "result": result}  # noqa: E731
        if meth == "initialize":
            return ok({"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                       "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": "agentbridge", "version": VERSION}})
        if meth == "ping":
            return ok({})
        if meth == "tools/list":
            return ok({"tools": [] if toolkits == [] else engine.list_tools(toolkits, "mcp")})
        if meth == "tools/call":
            name = params.get("name")
            if toolkits is not None and TOOLS.get(name) and TOOLS[name].toolkit.slug not in toolkits:
                res = {"successful": False, "error": f"Tool {name} is not enabled on this MCP server"}
            else:
                res = engine.execute(store, name, user_id, params.get("arguments") or {}, source="mcp")
            text = json.dumps(res["data"] if res["successful"] else {"error": res["error"]}, indent=2, default=str)
            return ok({"content": [{"type": "text", "text": text}], "isError": not res["successful"]})
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {meth}"}}

    # ---------- hosted connect page ----------
    def _page(self, status, title, body, headers=None):
        doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)} · AgentBridge</title>
<link rel="stylesheet" href="/static/connect.css"></head><body><main class="card">
<div class="brand"><span class="logo">⌁</span> AgentBridge</div><h1>{html.escape(title)}</h1>{body}</main></body></html>"""
        self._send(status, doc, "text/html", headers)

    def _connect_page(self, method, link_id, oauth):
        link = store.db["oauth_states"].get(link_id)
        if not link or link.get("kind") != "link":
            raise EngineError("This connect link has expired or was already used. Ask for a new one.", 410)
        tk = TOOLKITS[link["toolkit"]]
        user = html.escape(link["user_id"])
        if tk.auth["type"] == "oauth2":
            if oauth:
                url = engine.oauth_start(store, tk, link["user_id"], OAUTH_REDIRECT, link.get("return_to"))
                store.pop_oauth_state(link_id)
                return self._redirect(url)
            return self._page(200, f"Connect {tk.name}", f"""
<p>An app wants to act on your <b>{html.escape(tk.name)}</b> account for user <code>{user}</code>.</p>
<p class="muted">You'll sign in on {html.escape(tk.name)}'s own page. AgentBridge never sees your password.</p>
<a class="btn" style="background:{tk.color}" href="/connect/{link_id}/oauth">Continue with {html.escape(tk.name)}</a>""")

        # API-key toolkit
        error = ""
        if method == "POST":
            form = self._body()
            creds = {f["name"]: (form.get(f["name"]) or "").strip() for f in tk.auth["fields"]}
            try:
                if not all(creds.values()):
                    raise EngineError("Please fill in every field.")
                engine.validate_api_key_connection(tk, creds)
                store.add_connection(tk.slug, link["user_id"], creds)
                store.pop_oauth_state(link_id)
                self._audit("app.connected", f"{tk.name} for {link['user_id']}", "Through a connect link",
                            actor=f"End user {link['user_id']}")
                return self._connected(tk, link.get("return_to"))
            except EngineError as e:
                error = f'<p class="error">{html.escape(str(e))}</p>'
        fields = "".join(f"""<label>{html.escape(f['label'])}
<input type="password" name="{f['name']}" autocomplete="off" required></label>
<p class="muted small">{html.escape(f.get('help', ''))}</p>""" for f in tk.auth["fields"])
        self._page(200, f"Connect {tk.name}", f"""
<p>Connect your <b>{html.escape(tk.name)}</b> account for user <code>{user}</code>.</p>{error}
<form method="post">{fields}<button class="btn" style="background:{tk.color}">Connect</button></form>""")

    # ---------- client portal: one end user's own page ----------
    PORTAL_HEADERS = {"Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"}

    @staticmethod
    def _ago(ts):
        d = max(0, int(time.time() - ts))
        for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
            if d >= size:
                n = d // size
                return f"{n} {unit}{'s' if n != 1 else ''} ago"
        return "just now"

    def _portal(self, method, token, disconnect, query):
        uid = store.portal_user(token)
        if not uid:
            return self._page(410, "This link no longer works",
                              "<p>It has expired or was replaced by a newer one. Ask the company that sent it for a new link.</p>",
                              self.PORTAL_HEADERS)
        if disconnect:
            if method != "POST":
                return self._redirect(f"/portal/{token}")
            cid = str(self._body().get("id") or "")
            conn = next((c for c in store.list_connections(uid) if c["id"] == cid), None)
            if conn:  # only this client's own apps
                store.delete_connection(cid)
                tk = TOOLKITS.get(conn["toolkit"])
                name = tk.name if tk else conn["toolkit"]
                self._audit("app.disconnected", f"{name} for {uid}", "By the client, from their portal",
                            actor=f"Client {uid}")
                return self._send(303, b"", "text/plain", {"Location": f"/portal/{token}?done=" + urllib.parse.quote(name),
                                                           **self.PORTAL_HEADERS})
            return self._send(303, b"", "text/plain", {"Location": f"/portal/{token}", **self.PORTAL_HEADERS})
        if method != "GET":
            return self._error(405, "Method not allowed")
        last = {}
        for log in store.list_logs(500):
            if log.get("user_id") == uid:
                app = (log.get("tool") or "").split("_")[0].lower()
                last.setdefault(app, log.get("ts", 0))
        done = (query.get("done") or [""])[0]
        flash = f'<p class="ok">✓ {html.escape(done)} was disconnected. AgentBridge deleted its saved sign-in.</p>' if done else ""
        rows = []
        for c in sorted(store.list_connections(uid), key=lambda c: c.get("created_at", 0), reverse=True):
            tk = TOOLKITS.get(c["toolkit"])
            name = tk.name if tk else c["toolkit"]
            used = last.get(c["toolkit"])
            meta = f"Connected {self._ago(c.get('created_at', 0))}" + (f" · Last used {self._ago(used)}" if used else " · Not used yet")
            ask = html.escape(json.dumps(f"Disconnect {name}? Apps and AI agents can no longer use your {name} account."))
            rows.append(f"""<li><span class="app-mark" style="background:{html.escape(tk.color if tk else '#555')}">{html.escape(name[:1])}</span>
<div class="app-text"><b>{html.escape(name)}</b><span class="muted small">{meta}</span></div>
<form method="post" action="/portal/{token}/disconnect" onsubmit='return confirm({ask})'>
<input type="hidden" name="id" value="{html.escape(c['id'])}"><button class="btn-line">Disconnect</button></form></li>""")
        ws = html.escape(store.get_setting("workspace_name", "AgentBridge"))
        listing = f'<ul class="app-list">{"".join(rows)}</ul>' if rows else \
            '<p class="empty">No apps connected. When you connect an app, it shows up here.</p>'
        self._page(200, "Your connected apps", f"""
<p class="muted">Apps you connected through <b>{ws}</b> as <code>{html.escape(uid)}</code>. Disconnect any of them at any time.</p>
{flash}{listing}
<p class="muted small">Keep this link private: anyone who has it can see and disconnect these apps.</p>""", self.PORTAL_HEADERS)

    def _connected(self, tk, return_to):
        nxt = ""
        if return_to and return_to.startswith(PUBLIC_URL):
            nxt = f'<a class="btn" href="{html.escape(return_to)}">Back to the app</a>'
        self._page(200, f"{tk.name} connected", f"""<p class="ok">✓ Your {html.escape(tk.name)} account is connected.</p>
<p class="muted">You can close this window.</p>{nxt}
<script>if (window.opener) {{ window.opener.postMessage('agentbridge:connected', '*'); setTimeout(() => window.close(), 1200); }}</script>""")

    def _oauth_callback(self, q):
        if q.get("error"):
            raise EngineError(f"Sign-in was cancelled or refused: {q['error'][0]}")
        state, code = (q.get("state") or [None])[0], (q.get("code") or [None])[0]
        if not state or not code:
            raise EngineError("Missing state or code from the provider")
        conn, return_to = engine.oauth_finish(store, state, code)
        self._audit("app.connected", f"{TOOLKITS[conn['toolkit']].name} for {conn['user_id']}", "Signed in with the app",
                    actor=f"End user {conn['user_id']}")
        self._connected(TOOLKITS[conn["toolkit"]], return_to)

    # ---------- static dashboard ----------
    def _static(self, path):
        rel = "index.html" if path == "/" else path.lstrip("/").removeprefix("static/")
        full = os.path.normpath(os.path.join(STATIC, rel))
        if not full.startswith(STATIC) or not os.path.isfile(full):
            return self._error(404, "Not found")
        with open(full, "rb") as f:
            data = f.read()
        self._send(200, data, mimetypes.guess_type(full)[0] or "application/octet-stream",
                   {"Cache-Control": "no-cache"})


def main():
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"AgentBridge {VERSION} running → {PUBLIC_URL}")
    print(f"  Dashboard:  {PUBLIC_URL}/")
    print(f"  REST API:   {PUBLIC_URL}/api/v1/   (header x-api-key)")
    print(f"  MCP:        {PUBLIC_URL}/mcp?user_id=<id>&toolkits=github,slack")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
