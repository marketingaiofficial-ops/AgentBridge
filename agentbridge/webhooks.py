"""Outgoing webhooks: tell your own systems when tools run and accounts connect.

Each delivery is a POST with a JSON body {id, type, created, data} and these headers:
  X-AgentBridge-Event:      the event type
  X-AgentBridge-Delivery:   unique delivery id
  X-AgentBridge-Signature:  t=<unix time>,v1=<hex HMAC-SHA256 of "<t>.<raw body>" with the webhook secret>

Verify the signature and reject deliveries whose t is more than 5 minutes old.
"""
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

EVENTS = {
    "tool.succeeded": "A tool call finished successfully",
    "tool.failed": "A tool call returned an error",
    "account.connected": "An end user connected an app",
    "account.disconnected": "A connected account was removed",
}
TIMEOUT = 5
ON_SERVERLESS = bool(os.environ.get("VERCEL"))


class WebhookError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def check_url(url):
    """On a public server, only public https endpoints. Locally, http and private addresses are fine,
    so you can point a webhook at a test receiver on your own machine."""
    p = urllib.parse.urlparse(url or "")
    if p.scheme not in ("https", "http") or not p.hostname:
        raise WebhookError("Enter a full URL starting with https://")
    if ON_SERVERLESS and p.scheme != "https":
        raise WebhookError("Webhook URLs must use https://")
    if not ON_SERVERLESS:
        return url
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or 443)
    except socket.gaierror:
        raise WebhookError(f"Can't resolve {p.hostname}")
    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise WebhookError("Webhook URLs must point to the public internet")
    return url


def sign(secret, ts, body):
    return hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()


def deliver(store, hook, event, data):
    ts = int(time.time())
    delivery_id = "dlv_" + secrets.token_hex(8)
    body = json.dumps({"id": "evt_" + secrets.token_hex(8), "type": event, "created": ts, "data": data},
                      default=str).encode()
    rec = {"id": delivery_id, "webhook_id": hook["id"], "url": hook["url"], "event": event, "ts": ts,
           "status": None, "ok": False, "error": None, "duration_ms": 0}
    started = time.time()
    try:
        check_url(hook["url"])
        req = urllib.request.Request(hook["url"], data=body, method="POST", headers={
            "Content-Type": "application/json", "User-Agent": "AgentBridge-Webhooks/1.0",
            "X-AgentBridge-Event": event, "X-AgentBridge-Delivery": delivery_id,
            "X-AgentBridge-Signature": f"t={ts},v1={sign(hook['secret'], ts, body)}"})
        with _opener.open(req, timeout=TIMEOUT) as r:
            rec["status"] = r.status
            rec["ok"] = 200 <= r.status < 300
    except urllib.error.HTTPError as e:
        rec["status"] = e.code
        rec["error"] = f"Endpoint answered HTTP {e.code}"
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
        rec["error"] = f"Couldn't reach the endpoint: {getattr(e, 'reason', e)}"
    except WebhookError as e:
        rec["error"] = str(e)
    rec["duration_ms"] = int((time.time() - started) * 1000)
    try:
        store.add_delivery(rec)
    except Exception:  # never let delivery bookkeeping break the request that triggered it
        pass
    return rec


def emit(store, event, data):
    hooks = [h for h in store.list_webhooks() if h.get("active") and event in h.get("events", [])]
    for hook in hooks:
        if ON_SERVERLESS:
            # The function may be frozen once it responds, so deliver before responding.
            deliver(store, hook, event, data)
        else:
            threading.Thread(target=deliver, args=(store, hook, event, data), daemon=True).start()


def send_test(store, hook_id):
    hook = next((h for h in store.list_webhooks() if h["id"] == hook_id), None)
    if not hook:
        raise WebhookError("Webhook not found")
    return deliver(store, hook, "webhook.test", {"message": "This is a test event from AgentBridge."})
