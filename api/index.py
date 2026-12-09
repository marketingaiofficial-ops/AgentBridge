"""Vercel entry point for AgentBridge.

Every request is rewritten here (see vercel.json) and handled by the same Handler the local
server uses. Two differences on Vercel:

- Storage is re-read at the start of each request, because several instances share one database.
- Creating a dashboard account needs the workspace access code: the ADMIN_PASSWORD environment
  variable, sent by the sign-up form in the x-admin-password header. People then sign in with
  their own email and password; the access code is never used to sign in.

Environment variables: ADMIN_PASSWORD, AGENTBRIDGE_SECRET_KEY, a database (SUPABASE_URL and
SUPABASE_SERVICE_ROLE_KEY, or the Upstash Redis variables), and optionally ANTHROPIC_API_KEY
(the agent's key can also be saved from Settings).
"""
import hmac
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agentbridge")
sys.path.insert(0, os.path.normpath(ROOT))
os.environ.setdefault("AGENTBRIDGE_DATA_DIR", "/tmp/agentbridge")  # only used without a database

import server  # noqa: E402


class handler(server.Handler):
    def _dispatch(self, method):
        server.store.reload()
        super()._dispatch(method)

    def _is_local(self):
        expected = os.environ.get("ADMIN_PASSWORD", "")
        given = self.headers.get("x-admin-password", "")
        return bool(expected) and hmac.compare_digest(given.encode(), expected.encode())
