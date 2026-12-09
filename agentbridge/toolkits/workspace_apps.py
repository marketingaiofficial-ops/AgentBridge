"""Slack, Notion (API tokens) and Gmail (OAuth2) toolkits."""
import base64
from email.mime.text import MIMEText

from .base import Toolkit, ToolError, http, s, i

# ---------------- Slack ----------------
slack = Toolkit(
    "slack", "Slack", "Send messages and read channels in a Slack workspace.", "#4a154b",
    {"type": "api_key", "fields": [{
        "name": "token", "label": "Bot token (xoxb-...)",
        "help": "api.slack.com/apps → your app → OAuth & Permissions. Scopes: channels:read, channels:history, chat:write."}]},
    "https://api.slack.com/methods")


def _slack(method, creds, params=None, body=None):
    hdrs = {"Authorization": f"Bearer {creds['token']}"}
    if body is not None:
        data = http("POST", f"https://slack.com/api/{method}", hdrs, body=body)
    else:
        data = http("GET", f"https://slack.com/api/{method}", hdrs, params=params)
    if not data.get("ok"):
        raise ToolError(f"Slack error: {data.get('error')}")
    return data


@slack.tool("SLACK_LIST_CHANNELS", "List public channels in the workspace.")
def slack_channels(args, creds):
    data = _slack("conversations.list", creds, {"limit": 200, "exclude_archived": "true"})
    return [{"id": c["id"], "name": c["name"], "members": c.get("num_members")} for c in data["channels"]]


@slack.tool("SLACK_SEND_MESSAGE", "Post a message to a channel.",
            {"channel": s("Channel id or name, e.g. C0123 or #general"), "text": s("Message text")},
            ["channel", "text"])
def slack_send(args, creds):
    data = _slack("chat.postMessage", creds, body={"channel": args["channel"], "text": args["text"]})
    return {"channel": data["channel"], "ts": data["ts"]}


@slack.tool("SLACK_GET_CHANNEL_HISTORY", "Read recent messages from a channel.",
            {"channel": s("Channel id"), "limit": i("Max messages (1-100)", default=20)}, ["channel"])
def slack_history(args, creds):
    data = _slack("conversations.history", creds,
                  {"channel": args["channel"], "limit": max(1, min(int(args.get("limit", 20)), 100))})
    return [{"user": m.get("user"), "text": m.get("text"), "ts": m.get("ts")} for m in data["messages"]]


# ---------------- Notion ----------------
notion = Toolkit(
    "notion", "Notion", "Search, read and create pages in Notion.", "#000000",
    {"type": "api_key", "fields": [{
        "name": "token", "label": "Internal integration secret",
        "help": "notion.so/my-integrations → new integration. Then share pages with it."}]},
    "https://developers.notion.com/reference")


def _nh(creds):
    return {"Authorization": f"Bearer {creds['token']}", "Notion-Version": "2022-06-28"}


def _title(page):
    for prop in page.get("properties", {}).values():
        if prop.get("type") == "title":
            return "".join(t.get("plain_text", "") for t in prop["title"])
    return ""


@notion.tool("NOTION_SEARCH", "Search pages shared with the integration.",
             {"query": s("Search text")})
def notion_search(args, creds):
    data = http("POST", "https://api.notion.com/v1/search", _nh(creds),
                body={"query": args.get("query", ""), "page_size": 20})
    return [{"id": r["id"], "type": r["object"], "title": _title(r), "url": r.get("url")}
            for r in data.get("results", [])]


@notion.tool("NOTION_GET_PAGE_TEXT", "Get the title and plain text of a page.",
             {"page_id": s("Page id")}, ["page_id"])
def notion_page(args, creds):
    pid = args["page_id"]
    page = http("GET", f"https://api.notion.com/v1/pages/{pid}", _nh(creds))
    blocks = http("GET", f"https://api.notion.com/v1/blocks/{pid}/children", _nh(creds), {"page_size": 100})
    lines = []
    for b in blocks.get("results", []):
        rich = b.get(b["type"], {}).get("rich_text", [])
        if rich:
            lines.append("".join(t.get("plain_text", "") for t in rich))
    return {"id": pid, "title": _title(page), "url": page.get("url"), "text": "\n".join(lines)}


@notion.tool("NOTION_CREATE_PAGE", "Create a page under a parent page.",
             {"parent_page_id": s("Parent page id"), "title": s("Page title"),
              "content": s("Plain text body; blank lines separate paragraphs")},
             ["parent_page_id", "title"])
def notion_create(args, creds):
    paras = [p for p in args.get("content", "").split("\n\n") if p.strip()]
    children = [{"object": "block", "type": "paragraph",
                 "paragraph": {"rich_text": [{"type": "text", "text": {"content": p[:2000]}}]}} for p in paras]
    page = http("POST", "https://api.notion.com/v1/pages", _nh(creds), body={
        "parent": {"page_id": args["parent_page_id"]},
        "properties": {"title": {"title": [{"text": {"content": args["title"]}}]}},
        "children": children})
    return {"id": page["id"], "url": page.get("url")}


# ---------------- Gmail (OAuth2) ----------------
gmail = Toolkit(
    "gmail", "Gmail", "Read and send email with Gmail.", "#ea4335",
    {"type": "oauth2",
     "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
     "token_url": "https://oauth2.googleapis.com/token",
     "scopes": ["https://www.googleapis.com/auth/gmail.modify"],
     "extra_params": {"access_type": "offline", "prompt": "consent"},
     "setup_help": "Google Cloud Console → APIs & Services → Credentials → OAuth client (Web). "
                   "Enable the Gmail API and add the redirect URI shown in the dashboard."},
    "https://developers.google.com/gmail/api")

GM = "https://gmail.googleapis.com/gmail/v1/users/me"


def _gh(creds):
    return {"Authorization": f"Bearer {creds['access_token']}"}


@gmail.tool("GMAIL_LIST_MESSAGES", "List emails matching a Gmail search query.",
            {"query": s("Gmail search, e.g. 'is:unread from:boss'"), "max_results": i("1-25", default=10)})
def gmail_list(args, creds):
    data = http("GET", f"{GM}/messages", _gh(creds),
                {"q": args.get("query", ""), "maxResults": max(1, min(int(args.get("max_results", 10)), 25))})
    out = []
    for m in data.get("messages", []):
        full = http("GET", f"{GM}/messages/{m['id']}", _gh(creds),
                    {"format": "metadata", "metadataHeaders": "Subject"})
        hdr = {h["name"]: h["value"] for h in full.get("payload", {}).get("headers", [])}
        out.append({"id": m["id"], "subject": hdr.get("Subject"), "snippet": full.get("snippet")})
    return out


@gmail.tool("GMAIL_SEND_EMAIL", "Send an email.",
            {"to": s("Recipient email"), "subject": s("Subject"), "body": s("Plain text body")},
            ["to", "subject", "body"])
def gmail_send(args, creds):
    msg = MIMEText(args["body"])
    msg["to"], msg["subject"] = args["to"], args["subject"]
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    sent = http("POST", f"{GM}/messages/send", _gh(creds), body={"raw": raw})
    return {"id": sent.get("id"), "thread_id": sent.get("threadId")}
