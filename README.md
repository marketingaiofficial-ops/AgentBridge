# AgentBridge

Connect apps once. Then any AI agent can use them for each of your users.
36 apps, 94 tools, a dashboard, a REST API, an MCP server and a built-in AI agent.

## Start it

You need [Python 3.9 or newer](https://www.python.org/downloads/). Nothing else.

| Your computer | What to do |
|---|---|
| Windows | Double-click **`start.bat`** |
| Mac or Linux | Run `./start.sh` in a terminal |
| Any | Run `python start.py` |

The first run installs three small packages (about a minute). Then the dashboard
opens in your browser at http://localhost:8787.

To stop it, close the window or press Ctrl+C. Your data stays in `agentbridge/data`.

## Your first five minutes

1. **Create your account.** The first person to sign up becomes the workspace owner.
2. **Run a tool.** Pick "Run your first tool" on the welcome screen. The weather tool needs no sign-in.
3. **Connect an app.** Open **Apps**, choose one, click **Connect** and paste its token. 15 apps need no sign-in at all.
4. **Turn on the AI agent** (optional). Open **AI agent** and paste a Claude API key from the [Claude Console](https://platform.claude.com/settings/keys). Usage is billed to your Anthropic account.
5. **Connect your own agent.** Open **Connect your agent** and copy the MCP URL or the REST code.

Press `?` in the dashboard for keyboard shortcuts, or `Ctrl+K` to search everything.

## If something goes wrong

| What you see | What to do |
|---|---|
| "Python is not installed" | Install Python from the link above. On Windows, tick "Add python.exe to PATH" in the installer. |
| "Port 8787 is being used" | AgentBridge picks the next free port by itself. To choose one: `python start.py --port 9000` |
| "Couldn't install …" | The app still starts. Run `python -m pip install -r requirements.txt` when you're online. |
| The browser didn't open | Open the address shown in the window yourself. |
| Forgot your password | Stop the app, delete `agentbridge/data/db.json`, start again and create a new account. This also removes connected apps and logs. |

## Use a Supabase database (optional)

By default your data is saved in a file on this computer. To keep it in [Supabase](https://supabase.com) instead:

1. Create a project at [supabase.com/dashboard](https://supabase.com/dashboard). The free plan is enough.
2. Create the tables: paste `supabase/schema.sql` into the Supabase SQL Editor and press Run.
3. In the dashboard, open **Settings > Database**, paste your project URL and secret key, and press **Move my data to Supabase**. Your accounts, keys, connected apps and logs are copied across and you stay signed in.

Prefer a guided setup outside the dashboard? Double-click **`connect-supabase.bat`** (or run `python connect_supabase.py`): it walks through the same steps.

The tables are in `supabase/schema.sql`. Only your secret key can read them: the public key gets no access. Your keys stay in the `.env` file on this computer, which is never uploaded.

## Put it online (optional)

The project is ready for [Vercel](https://vercel.com). Before deploying, set these in the Vercel project:

- A database, so data is kept between restarts: **Supabase** (`SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`, after running `supabase/schema.sql`) or **Upstash Redis** from the Vercel Marketplace.
- `AGENTBRIDGE_SECRET_KEY`: encrypts saved tokens.
- `ADMIN_PASSWORD`: the access code people need to create an account.
- `ANTHROPIC_API_KEY` (optional): for the AI agent. You can also paste the key in Settings instead.

## What's inside

| Path | What it is |
|---|---|
| `start.bat`, `start.sh`, `start.py` | One-step start |
| `connect-supabase.bat`, `connect_supabase.py` | Step-by-step Supabase setup |
| `supabase/schema.sql` | The Supabase tables and functions |
| `agentbridge/server.py` | The server: dashboard, REST API, MCP |
| `agentbridge/toolkits/` | The 36 apps and their tools |
| `agentbridge/static/` | The dashboard |
| `agentbridge/data/` | Your local data (never uploaded) |
| `api/index.py`, `vercel.json` | Vercel entry point and settings |

The full API reference is in the dashboard under **API reference**.
