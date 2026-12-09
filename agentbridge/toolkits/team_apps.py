"""Apps that connect with an API token: Linear, Jira, Trello, Todoist, Airtable, Discord, Telegram, Stripe."""
import base64
import json
import re
import urllib.parse

from .base import Toolkit, ToolError, http, s, i


def _clamp(v, lo, hi, default):
    try:
        return max(lo, min(int(v), hi))
    except (TypeError, ValueError):
        return default


def _token(label, help_text, name="token"):
    return {"name": name, "label": label, "help": help_text}


# ---------------- Linear ----------------
linear = Toolkit(
    "linear", "Linear", "Track issues and projects in Linear.", "#5e6ad2",
    {"type": "api_key", "fields": [_token("Personal API key (lin_api_...)",
                                          "Linear → Settings → Security & access → Personal API keys.")]},
    "https://developers.linear.app/docs/graphql/working-with-the-graphql-api")


def _gql(creds, query, variables=None):
    d = http("POST", "https://api.linear.app/graphql", {"Authorization": creds["token"]},
             body={"query": query, "variables": variables or {}})
    if d.get("errors"):
        raise ToolError("Linear error: " + "; ".join(e.get("message", "") for e in d["errors"]))
    return d["data"]


@linear.tool("LINEAR_LIST_TEAMS", "List teams in the Linear workspace (you need a team id to create issues).")
def linear_teams(args, creds):
    return _gql(creds, "{ teams { nodes { id key name } } }")["teams"]["nodes"]


@linear.tool("LINEAR_LIST_MY_ISSUES", "List open issues assigned to the connected user.",
             {"limit": i("1-50", default=20)})
def linear_my_issues(args, creds):
    q = """query($n:Int){ viewer { assignedIssues(first:$n, filter:{state:{type:{nin:["completed","canceled"]}}})
           { nodes { identifier title url priority state { name } team { key } } } } }"""
    nodes = _gql(creds, q, {"n": _clamp(args.get("limit"), 1, 50, 20)})["viewer"]["assignedIssues"]["nodes"]
    return [{"id": n["identifier"], "title": n["title"], "state": n["state"]["name"], "team": n["team"]["key"],
             "priority": n["priority"], "url": n["url"]} for n in nodes]


@linear.tool("LINEAR_CREATE_ISSUE", "Create an issue in a Linear team.",
             {"team_id": s("Team id from LINEAR_LIST_TEAMS"), "title": s("Issue title"),
              "description": s("Markdown description")}, ["team_id", "title"])
def linear_create(args, creds):
    q = """mutation($in: IssueCreateInput!){ issueCreate(input:$in){ success issue { identifier url } } }"""
    d = _gql(creds, q, {"in": {"teamId": args["team_id"], "title": args["title"],
                               "description": args.get("description", "")}})["issueCreate"]
    return {"id": d["issue"]["identifier"], "url": d["issue"]["url"]}


# ---------------- Jira ----------------
jira = Toolkit(
    "jira", "Jira", "Search and create Jira Cloud issues.", "#0052cc",
    {"type": "api_key", "fields": [
        _token("Site", "Your Jira Cloud site, e.g. yourcompany.atlassian.net", "site"),
        _token("Account email", "The email you sign in to Atlassian with.", "email"),
        _token("API token", "id.atlassian.com/manage-profile/security/api-tokens → Create API token.")]},
    "https://developer.atlassian.com/cloud/jira/platform/rest/v3/")


def _jira(creds, method, path, params=None, body=None):
    site = re.sub(r"^https?://", "", creds.get("site", "").strip()).rstrip("/")
    if not re.fullmatch(r"[a-z0-9-]+\.atlassian\.net", site):
        raise ToolError("Site must look like yourcompany.atlassian.net")
    auth = base64.b64encode(f"{creds['email']}:{creds['token']}".encode()).decode()
    return http(method, f"https://{site}/rest/api/3/{path}", {"Authorization": f"Basic {auth}"},
                params=params, body=body)


def _adf(text):
    return {"type": "doc", "version": 1, "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": p}]} for p in text.split("\n\n") if p.strip()]}


@jira.tool("JIRA_SEARCH_ISSUES", "Search issues with JQL.",
           {"jql": s("JQL, e.g. 'assignee = currentUser() AND statusCategory != Done'"),
            "limit": i("1-50", default=20)}, ["jql"])
def jira_search(args, creds):
    d = _jira(creds, "GET", "search/jql", {"jql": args["jql"], "maxResults": _clamp(args.get("limit"), 1, 50, 20),
                                           "fields": "summary,status,assignee,priority"})
    return [{"key": x["key"], "summary": x["fields"].get("summary"),
             "status": (x["fields"].get("status") or {}).get("name"),
             "assignee": (x["fields"].get("assignee") or {}).get("displayName")} for x in d.get("issues", [])]


@jira.tool("JIRA_CREATE_ISSUE", "Create a Jira issue.",
           {"project_key": s("Project key, e.g. ENG"), "summary": s("Title"), "description": s("Plain text"),
            "issue_type": s("Issue type name", default="Task")}, ["project_key", "summary"])
def jira_create(args, creds):
    fields = {"project": {"key": args["project_key"]}, "summary": args["summary"],
              "issuetype": {"name": args.get("issue_type") or "Task"}}
    if args.get("description"):
        fields["description"] = _adf(args["description"])
    d = _jira(creds, "POST", "issue", body={"fields": fields})
    return {"key": d["key"], "id": d["id"]}


@jira.tool("JIRA_ADD_COMMENT", "Comment on an issue.", {"issue_key": s("e.g. ENG-12"), "text": s("Comment")},
           ["issue_key", "text"])
def jira_comment(args, creds):
    d = _jira(creds, "POST", f"issue/{urllib.parse.quote(args['issue_key'])}/comment",
              body={"body": _adf(args["text"])})
    return {"id": d.get("id")}


# ---------------- Trello ----------------
trello = Toolkit(
    "trello", "Trello", "Boards, lists and cards in Trello.", "#0079bf",
    {"type": "api_key", "fields": [
        _token("API key", "trello.com/power-ups/admin → your Power-Up → API key.", "key"),
        _token("Token", "On the same page, click the Token link and allow access.")]},
    "https://developer.atlassian.com/cloud/trello/rest/")


def _trello(creds, method, path, params=None):
    return http(method, f"https://api.trello.com/1/{path}",
                params=dict(params or {}, key=creds["key"], token=creds["token"]))


@trello.tool("TRELLO_LIST_BOARDS", "List the connected user's open boards.")
def trello_boards(args, creds):
    return [{"id": b["id"], "name": b["name"], "url": b["url"]}
            for b in _trello(creds, "GET", "members/me/boards", {"filter": "open", "fields": "name,url"})]


@trello.tool("TRELLO_LIST_CARDS", "List the lists and cards on a board.", {"board_id": s("Board id")}, ["board_id"])
def trello_cards(args, creds):
    lists = _trello(creds, "GET", f"boards/{args['board_id']}/lists", {"cards": "open", "card_fields": "name,url,due"})
    return [{"list_id": l["id"], "list": l["name"],
             "cards": [{"id": c["id"], "name": c["name"], "due": c.get("due"), "url": c["url"]}
                       for c in l.get("cards", [])]} for l in lists]


@trello.tool("TRELLO_CREATE_CARD", "Add a card to a list.",
             {"list_id": s("List id from TRELLO_LIST_CARDS"), "name": s("Card title"), "desc": s("Description"),
              "due": s("Due date (ISO 8601), optional")}, ["list_id", "name"])
def trello_create(args, creds):
    c = _trello(creds, "POST", "cards", {"idList": args["list_id"], "name": args["name"],
                                          "desc": args.get("desc", ""), "due": args.get("due")})
    return {"id": c["id"], "url": c["url"]}


# ---------------- Todoist ----------------
todoist = Toolkit(
    "todoist", "Todoist", "Manage tasks and to-dos in Todoist.", "#e44332",
    {"type": "api_key", "fields": [_token("API token", "Todoist → Settings → Integrations → Developer → API token.")]},
    "https://developer.todoist.com/api/v1/")

TD = "https://api.todoist.com/api/v1"


def _th(creds):
    return {"Authorization": f"Bearer {creds['token']}"}


def _results(d):
    return d.get("results", []) if isinstance(d, dict) else (d or [])


@todoist.tool("TODOIST_LIST_TASKS", "List open tasks, optionally filtered.",
              {"filter": s("Todoist filter, e.g. 'today | overdue' (optional)")})
def todoist_list(args, creds):
    if args.get("filter"):
        d = http("GET", f"{TD}/tasks/filter", _th(creds), {"query": args["filter"]})
    else:
        d = http("GET", f"{TD}/tasks", _th(creds), {"limit": 100})
    return [{"id": t["id"], "content": t["content"], "due": (t.get("due") or {}).get("string"),
             "priority": t.get("priority"), "project_id": t.get("project_id")} for t in _results(d)]


@todoist.tool("TODOIST_CREATE_TASK", "Create a task.",
              {"content": s("Task text"), "due_string": s("Natural language due date, e.g. 'tomorrow 5pm'"),
               "priority": i("1 (normal) to 4 (urgent)", default=1)}, ["content"])
def todoist_create(args, creds):
    body = {"content": args["content"], "priority": _clamp(args.get("priority"), 1, 4, 1)}
    if args.get("due_string"):
        body["due_string"] = args["due_string"]
    t = http("POST", f"{TD}/tasks", _th(creds), body=body)
    return {"id": t["id"], "content": t["content"], "due": (t.get("due") or {}).get("string")}


@todoist.tool("TODOIST_COMPLETE_TASK", "Mark a task as done.", {"task_id": s("Task id")}, ["task_id"])
def todoist_close(args, creds):
    http("POST", f"{TD}/tasks/{urllib.parse.quote(args['task_id'])}/close", _th(creds), body={})
    return {"completed": args["task_id"]}


# ---------------- Airtable ----------------
airtable = Toolkit(
    "airtable", "Airtable", "Read and add records in Airtable bases.", "#fcb400",
    {"type": "api_key", "fields": [_token("Personal access token",
                                          "airtable.com/create/tokens. Scopes: data.records:read, "
                                          "data.records:write, schema.bases:read. Add the bases to use.")]},
    "https://airtable.com/developers/web/api/introduction")

AT = "https://api.airtable.com/v0"


def _ah(creds):
    return {"Authorization": f"Bearer {creds['token']}"}


@airtable.tool("AIRTABLE_LIST_BASES", "List bases and their tables.")
def at_bases(args, creds):
    out = []
    for b in http("GET", f"{AT}/meta/bases", _ah(creds)).get("bases", []):
        tables = http("GET", f"{AT}/meta/bases/{b['id']}/tables", _ah(creds)).get("tables", [])
        out.append({"base_id": b["id"], "name": b["name"],
                    "tables": [{"id": t["id"], "name": t["name"], "fields": [f["name"] for f in t["fields"]]}
                               for t in tables]})
    return out


@airtable.tool("AIRTABLE_LIST_RECORDS", "List records in a table.",
               {"base_id": s("Base id (app...)"), "table": s("Table name or id"),
                "filter_formula": s("Optional Airtable formula, e.g. {Status}='Done'"),
                "limit": i("1-100", default=20)}, ["base_id", "table"])
def at_records(args, creds):
    d = http("GET", f"{AT}/{args['base_id']}/{urllib.parse.quote(args['table'], safe='')}", _ah(creds),
             {"maxRecords": _clamp(args.get("limit"), 1, 100, 20), "filterByFormula": args.get("filter_formula")})
    return [{"id": r["id"], **r["fields"]} for r in d.get("records", [])]


@airtable.tool("AIRTABLE_CREATE_RECORD", "Add a record to a table.",
               {"base_id": s("Base id"), "table": s("Table name or id"),
                "fields": s('JSON object of field values, e.g. {"Name": "Asha", "Status": "New"}')},
               ["base_id", "table", "fields"])
def at_create(args, creds):
    fields = args["fields"]
    if isinstance(fields, str):
        try:
            fields = json.loads(fields)
        except json.JSONDecodeError:
            raise ToolError("fields must be a JSON object")
    d = http("POST", f"{AT}/{args['base_id']}/{urllib.parse.quote(args['table'], safe='')}", _ah(creds),
             body={"records": [{"fields": fields}], "typecast": True})
    return {"id": d["records"][0]["id"]}


# ---------------- Discord ----------------
discord = Toolkit(
    "discord", "Discord", "Post messages to a Discord channel through a webhook.", "#5865f2",
    {"type": "api_key", "fields": [_token("Webhook URL", "Channel settings → Integrations → Webhooks → "
                                                        "New Webhook → Copy Webhook URL.", "webhook_url")]},
    "https://discord.com/developers/docs/resources/webhook")


def _hook(creds):
    url = creds.get("webhook_url", "").strip()
    if not re.fullmatch(r"https://(discord|discordapp)\.com/api/webhooks/\d+/[\w-]+", url):
        raise ToolError("That isn't a Discord webhook URL")
    return url


@discord.tool("DISCORD_SEND_MESSAGE", "Send a message to the channel.",
              {"content": s("Message text (max 2000 chars)"), "username": s("Optional display name")}, ["content"])
def discord_send(args, creds):
    d = http("POST", _hook(creds) + "?wait=true",
             body={"content": args["content"][:2000], "username": args.get("username") or None,
                   "allowed_mentions": {"parse": []}})
    return {"id": d.get("id"), "channel_id": d.get("channel_id")}


@discord.tool("DISCORD_SEND_EMBED", "Send a rich card (embed) to the channel.",
              {"title": s("Title"), "description": s("Body text"), "url": s("Optional link"),
               "color": s("Hex color, e.g. #5865f2", default="#5865f2")}, ["title"])
def discord_embed(args, creds):
    color = int((args.get("color") or "#5865f2").lstrip("#")[:6] or "5865f2", 16)
    embed = {"title": args["title"][:256], "description": (args.get("description") or "")[:4000], "color": color}
    if args.get("url"):
        embed["url"] = args["url"]
    d = http("POST", _hook(creds) + "?wait=true", body={"embeds": [embed], "allowed_mentions": {"parse": []}})
    return {"id": d.get("id")}


# ---------------- Telegram ----------------
telegram = Toolkit(
    "telegram", "Telegram", "Send and read messages with a Telegram bot.", "#229ed9",
    {"type": "api_key", "fields": [_token("Bot token", "Message @BotFather on Telegram, send /newbot "
                                                       "and copy the token it gives you.")]},
    "https://core.telegram.org/bots/api")


def _tg(creds, method, body=None):
    tok = creds.get("token", "").strip()
    if not re.fullmatch(r"\d+:[\w-]+", tok):
        raise ToolError("That doesn't look like a bot token")
    d = http("POST", f"https://api.telegram.org/bot{tok}/{method}", body=body or {})
    if not d.get("ok"):
        raise ToolError(f"Telegram error: {d.get('description')}")
    return d["result"]


@telegram.tool("TELEGRAM_GET_ME", "Check which bot is connected.")
def tg_me(args, creds):
    r = _tg(creds, "getMe")
    return {"id": r["id"], "username": r.get("username"), "name": r.get("first_name")}


@telegram.tool("TELEGRAM_GET_UPDATES", "Recent messages sent to the bot (use this to find chat ids).",
               {"limit": i("1-50", default=20)})
def tg_updates(args, creds):
    out = []
    for u in _tg(creds, "getUpdates", {"limit": _clamp(args.get("limit"), 1, 50, 20)}):
        m = u.get("message") or u.get("channel_post") or {}
        if m:
            out.append({"chat_id": m["chat"]["id"], "chat": m["chat"].get("title") or m["chat"].get("username")
                        or m["chat"].get("first_name"), "from": (m.get("from") or {}).get("username"),
                        "text": m.get("text"), "date": m.get("date")})
    return out


@telegram.tool("TELEGRAM_SEND_MESSAGE", "Send a message to a chat.",
               {"chat_id": s("Chat id or @channelusername"), "text": s("Message text")}, ["chat_id", "text"])
def tg_send(args, creds):
    r = _tg(creds, "sendMessage", {"chat_id": args["chat_id"], "text": args["text"][:4096]})
    return {"message_id": r["message_id"], "chat_id": r["chat"]["id"]}


# ---------------- Stripe ----------------
stripe = Toolkit(
    "stripe", "Stripe", "Look up customers, payments and balance in Stripe.", "#635bff",
    {"type": "api_key", "fields": [_token("Restricted or secret key",
                                          "dashboard.stripe.com/apikeys. A restricted key with read access "
                                          "(plus Customers write) is safest. Test-mode keys work too.")]},
    "https://docs.stripe.com/api")


def _stripe(creds, method, path, params=None, form=None):
    auth = base64.b64encode(f"{creds['token']}:".encode()).decode()
    return http(method, f"https://api.stripe.com/v1/{path}", {"Authorization": f"Basic {auth}"},
                params=params, form=form)


def _money(amount, cur):
    return f"{(amount or 0) / 100:,.2f} {(cur or '').upper()}"


@stripe.tool("STRIPE_GET_BALANCE", "Available and pending balance.")
def stripe_balance(args, creds):
    b = _stripe(creds, "GET", "balance")
    return {"available": [_money(x["amount"], x["currency"]) for x in b.get("available", [])],
            "pending": [_money(x["amount"], x["currency"]) for x in b.get("pending", [])],
            "test_mode": not b.get("livemode")}


@stripe.tool("STRIPE_LIST_CUSTOMERS", "List or find customers.",
             {"email": s("Filter by exact email (optional)"), "limit": i("1-100", default=20)})
def stripe_customers(args, creds):
    d = _stripe(creds, "GET", "customers", {"email": args.get("email") or None,
                                            "limit": _clamp(args.get("limit"), 1, 100, 20)})
    return [{"id": c["id"], "name": c.get("name"), "email": c.get("email"), "created": c["created"]}
            for c in d["data"]]


@stripe.tool("STRIPE_LIST_PAYMENTS", "Recent payments (payment intents).", {"limit": i("1-100", default=20)})
def stripe_payments(args, creds):
    d = _stripe(creds, "GET", "payment_intents", {"limit": _clamp(args.get("limit"), 1, 100, 20)})
    return [{"id": p["id"], "amount": _money(p["amount"], p["currency"]), "status": p["status"],
             "customer": p.get("customer"), "description": p.get("description"), "created": p["created"]}
            for p in d["data"]]


@stripe.tool("STRIPE_CREATE_CUSTOMER", "Create a customer record.",
             {"email": s("Email"), "name": s("Full name"), "description": s("Note")}, ["email"])
def stripe_create_customer(args, creds):
    c = _stripe(creds, "POST", "customers", form={k: v for k, v in {
        "email": args["email"], "name": args.get("name"), "description": args.get("description")}.items() if v})
    return {"id": c["id"], "email": c.get("email")}
