# AgentBridge

An integration platform for AI agents, in the spirit of Composio. Connect apps
once per user. Then any agent (Claude, OpenAI, LangChain, or an MCP client) can
call real tools on those apps.

## What's in it

| Feature | Where |
|---|---|
| **Toolkits** (apps) with tools: 36 apps including GitHub, Slack, Gmail, Notion, Stripe, HubSpot and Shopify | `toolkits/` |
| **Per-user connected accounts**: API tokens or OAuth2, encrypted on disk | `store.py` |
| **Hosted connect page** you can send to your end users | `/connect/<link>` |
| **Tools in each provider's format**: `openai`, `anthropic`, `mcp`, `raw` | `GET /api/v1/tools` |
| **Tool execution** with argument checks, OAuth token refresh and logs | `POST /api/v1/tools/execute` |
| **MCP server** (Streamable HTTP) | `POST /mcp` |
| **Dashboard**: toolkits, accounts, playground, logs, MCP setup, API keys | `static/` |

The server uses only the Python standard library. Optional packages: `cryptography`
encrypts stored secrets, `anthropic` runs the built-in AI agent.

## Run it

From the project folder, double-click `start.bat` (Windows) or run `./start.sh` / `python start.py`.
See the README in the project folder for the full quick start.

## REST API

Send your key as `x-api-key` on every request.

| Method | Path | What it does |
|---|---|---|
| GET | `/api/v1/toolkits` | All apps, their tools and auth type |
| GET | `/api/v1/tools?toolkits=github,slack&format=anthropic` | Tool definitions ready to hand to an LLM |
| POST | `/api/v1/tools/execute` | `{"tool", "user_id", "arguments"}` → `{"successful", "data", "error"}` |
| POST | `/api/v1/connect_links` | `{"toolkit", "user_id"}` → a URL your user opens to connect their account |
| POST | `/api/v1/connected_accounts` | Connect an API-token app directly: `{"toolkit", "user_id", "credentials": {"token"}}` |
| GET / DELETE | `/api/v1/connected_accounts[/id]` | List or remove connections |
| POST | `/api/v1/auth_configs/<toolkit>` | Save an OAuth app's `client_id` / `client_secret` (Gmail) |
| GET | `/api/v1/logs` | Recent tool calls |
| GET / POST / DELETE | `/api/v1/api_keys[/id]` | Manage keys |

## MCP

```powershell
claude mcp add --transport http agentbridge "http://localhost:8787/mcp?user_id=default&toolkits=weather,hackernews" --header "x-api-key: ab_..."
```

## Add a new app

Create `toolkits/myapp.py`:

```python
from .base import Toolkit, http, s

myapp = Toolkit("myapp", "My App", "What it does", "#22c55e",
                {"type": "api_key", "fields": [{"name": "token", "label": "API token"}]})

@myapp.tool("MYAPP_GET_THING", "Get a thing by id.", {"id": s("Thing id")}, ["id"])
def get_thing(args, creds):
    return http("GET", f"https://api.myapp.com/things/{args['id']}",
                {"Authorization": f"Bearer {creds['token']}"})
```

Then add it to `TOOLKITS` in `toolkits/__init__.py`.

## Before you put it on the internet

This is a working single-machine version. Before real users rely on it:

- Serve it over HTTPS and set `PUBLIC_URL` and `HOST=0.0.0.0`.
- Move storage from `data/db.json` to a real database, and the encryption key to a secrets manager.
- Add accounts and login for developers. Today, the dashboard trusts anyone on this machine.
- Add rate limits, and triggers (webhooks such as "new email arrived").
