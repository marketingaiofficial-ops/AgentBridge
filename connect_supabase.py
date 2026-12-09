"""Connect AgentBridge to a Supabase database, step by step.

    Windows:    double-click connect-supabase.bat
    Anywhere:   python connect_supabase.py

It opens the .env file for your project URL and secret key, checks them, helps you create
the tables (supabase/schema.sql), and confirms everything works. You type the key yourself;
it is only ever written to the .env file on this computer.

    python connect_supabase.py --check     only report the current state, change nothing
"""
import base64
import os
import re
import subprocess
import sys
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(ROOT, ".env")
SCHEMA_PATH = os.path.join(ROOT, "supabase", "schema.sql")
KEY_FILE = os.path.join(ROOT, "agentbridge", "data", "secret.key")
LOCAL_DB = os.path.join(ROOT, "agentbridge", "data", "db.json")

sys.path.insert(0, os.path.join(ROOT, "agentbridge"))
import supabase_client  # noqa: E402  (standard library only)

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

ENV_TEMPLATE = """# AgentBridge settings for this computer. Keep this file private: never share or upload it.

# --- Supabase database ---
# 1. Project URL: Supabase dashboard > Project Settings > Data API (looks like https://abcd1234.supabase.co)
SUPABASE_URL=
# 2. Secret key: Project Settings > API keys > "secret" (older projects: "service_role").
#    Not the publishable/anon key.
SUPABASE_SERVICE_ROLE_KEY=
"""


def say(text=""):
    print(text, flush=True)


def wait(prompt):
    """Wait for Enter. False when there is nobody to press it (a script, a closed window)."""
    try:
        input(prompt)
        return True
    except (EOFError, KeyboardInterrupt):
        say("")
        return False


def read_env():
    values = {}
    if os.path.isfile(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    values[k.strip()] = v.strip().strip("\"'")
    return values


def prepare_env_file():
    """Create .env, or add the lines it is missing, without touching what is already there."""
    have = read_env()
    text = ""
    if os.path.isfile(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8-sig") as f:
            text = f.read()
    if "SUPABASE_URL" not in have and "SUPABASE_SERVICE_ROLE_KEY" not in have and "SUPABASE_SECRET_KEY" not in have:
        text = (text.rstrip("\n") + "\n\n" if text.strip() else "") + ENV_TEMPLATE
    if "AGENTBRIDGE_SECRET_KEY" not in have:
        # The key that encrypts saved app tokens. Reuse this computer's key so existing data
        # stays readable; with it in .env the same data also works from another computer.
        if os.path.isfile(KEY_FILE):
            with open(KEY_FILE, "r", encoding="utf-8") as f:
                secret = f.read().strip()
        else:
            secret = base64.urlsafe_b64encode(os.urandom(32)).decode()
        text = text.rstrip("\n") + ("\n\n# --- Encryption key for saved app tokens. Don't change it once you have data. ---\n"
                                    f"AGENTBRIDGE_SECRET_KEY={secret}\n")
    with open(ENV_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def open_in_editor(path):
    try:
        if os.name == "nt":
            subprocess.Popen(["notepad.exe", path])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-t", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except OSError:
        return False


def copy_to_clipboard(text):
    try:
        if os.name == "nt":
            subprocess.run(["clip"], input=text.encode("utf-16-le"), check=True, timeout=10)
        elif sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=text.encode(), check=True, timeout=10)
        else:
            subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode(), check=True, timeout=10)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def project_ref(url):
    m = re.match(r"https://([a-z0-9]+)\.supabase\.co/?$", url or "")
    return m.group(1) if m else None


def check():
    """Look at .env and the database. Returns (status, message, client).
    status: "no_settings" | "bad_url" | "public_key" | "bad_key" | "unreachable" | "missing_tables" | "error" | "ok"."""
    env = read_env()
    url = env.get("SUPABASE_URL", "").rstrip("/")
    key = env.get("SUPABASE_SERVICE_ROLE_KEY") or env.get("SUPABASE_SECRET_KEY") or ""
    if not url or not key:
        missing = " and ".join(n for n, v in (("the project URL", url), ("the secret key", key)) if not v)
        return "no_settings", f"The .env file doesn't have {missing} yet.", None
    if not re.match(r"https?://[^\s/]+\.[^\s/]+/?$|https?://(localhost|127\.0\.0\.1)(:\d+)?/?$", url):
        return "bad_url", "SUPABASE_URL should look like https://abcd1234.supabase.co (no extra path after it).", None
    if supabase_client.key_role(key) == "public":
        return "public_key", ("That is the public (publishable/anon) key. AgentBridge needs the secret one: "
                              "Project Settings > API keys > secret (or service_role)."), None
    client = supabase_client.Supabase(url, key)
    try:
        data = client.load()
        hits = client.rate_hit("connect-check", 0)  # exercises a write; cleaned up by the next real request
    except supabase_client.SupabaseError as e:
        return (e.kind if e.kind != "error" else "error"), str(e), client
    if not isinstance(data, dict) or "members" not in data or not isinstance(hits, int):
        return "error", "Supabase answered, but not in the shape AgentBridge expects. Run supabase/schema.sql again.", client
    return "ok", (f"Connected. In the database now: {len(data['members'])} account(s), "
                  f"{len(data['api_keys'])} API key(s), {len(data['connections'])} connected app(s)."), client


def main():
    say("")
    say("  Connect AgentBridge to Supabase")
    say("  -------------------------------")
    if "--check" in sys.argv:
        status, message, _ = check()
        say(f"  {message}")
        return 0 if status == "ok" else 1

    prepare_env_file()
    status, message, _ = check()
    if status == "no_settings":
        say("  Step 1. Create a project (skip if you have one):")
        say("          https://supabase.com/dashboard  >  New project  (the free plan is enough)")
        say("  Step 2. I'm opening the settings file (.env). Paste two things into it and save:")
        say("          SUPABASE_URL=               your project URL")
        say("          SUPABASE_SERVICE_ROLE_KEY=  the secret key (Project Settings > API keys)")
        if not open_in_editor(ENV_PATH):
            say(f"          Open this file yourself: {ENV_PATH}")
        if not wait("\n  Saved the file? Press Enter to continue... "):
            return 1

    told_sql = False
    for _ in range(20):
        status, message, _ = check()
        say("")
        if status == "ok":
            break
        say(f"  {message}")
        if status == "missing_tables":
            with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
                sql = f.read()
            copied = copy_to_clipboard(sql)
            ref = project_ref(read_env().get("SUPABASE_URL", "").rstrip("/"))
            link = f"https://supabase.com/dashboard/project/{ref}/sql/new" if ref else "your project's SQL Editor"
            say("  Step 3. Create the tables:")
            say(f"          1. Open the SQL Editor: {link}")
            say("          2. " + ("Paste (Ctrl+V): the setup script is already copied for you." if copied
                                  else "Copy everything from supabase/schema.sql and paste it."))
            say("          3. Press Run. You should see \"Success. No rows returned\".")
            if ref and not told_sql:
                webbrowser.open(link)
            told_sql = True
        elif status in ("bad_url", "public_key", "bad_key", "no_settings"):
            prepare_env_file()  # puts the two lines back if they were deleted
            say("  Fix it in the .env file (opening it again), save, and come back here.")
            open_in_editor(ENV_PATH)
        if not wait("\n  Done? Press Enter to check again... "):
            return 1
    else:
        return 1

    say(f"  {message}")
    env = read_env()
    client = supabase_client.Supabase(env["SUPABASE_URL"].rstrip("/"),
                                      env.get("SUPABASE_SERVICE_ROLE_KEY") or env.get("SUPABASE_SECRET_KEY"))
    empty = not client.load().get("members")
    say("")
    if empty and os.path.isfile(LOCAL_DB):
        say("  Next start copies the accounts, keys, connected apps and logs from this computer")
        say("  into Supabase automatically. Your sign-in stays the same.")
    say("  Now start AgentBridge as usual (start.bat or: python start.py).")
    say("  In the dashboard, Settings > System shows \"Storage: Supabase\" when it's in use.")
    say("")
    return 0


if __name__ == "__main__":
    code = main()
    if os.name == "nt" and "--check" not in sys.argv and sys.stdin and sys.stdin.isatty():
        wait("  Press Enter to close this window... ")
    sys.exit(code)
