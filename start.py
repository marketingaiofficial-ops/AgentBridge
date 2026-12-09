"""Start AgentBridge on this computer.

    Windows:    double-click start.bat
    Mac/Linux:  ./start.sh
    Anywhere:   python start.py

It installs what's missing (first run only), picks a free port, starts the server and
opens the dashboard in your browser. Options: --no-browser, --port 9000
"""
import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
PACKAGES = {  # import name -> why it's needed
    "cryptography": "encrypts the app tokens you save",
    "anthropic": "runs the built-in AI agent",
    "tzdata": "time zones for the World time app",
}

try:  # Windows consoles can't print every character; never crash because of that
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
except Exception:
    pass


def say(text=""):
    print(text, flush=True)


def missing_packages():
    return [name for name in PACKAGES if importlib.util.find_spec(name) is None]


def install_packages():
    """Install requirements.txt if anything is missing. The app still starts if this fails."""
    missing = missing_packages()
    if not missing:
        return
    say("First run: installing " + ", ".join(missing) + " (about a minute)...")
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q",
           "-r", os.path.join(ROOT, "requirements.txt")]
    try:
        if subprocess.run(cmd).returncode != 0:
            subprocess.run(cmd + ["--user"])
    except OSError:
        pass
    importlib.invalidate_caches()
    still = missing_packages()
    if still:
        say("")
        say("Couldn't install: " + ", ".join(still) + ". AgentBridge will still start, but:")
        for name in still:
            say(f"  - without {name}: nothing {PACKAGES[name]}")
        say(f'  To fix later, run:  "{sys.executable}" -m pip install -r requirements.txt')
        say("")
    else:
        say("Installed.")


def free_threaded():
    """True on the experimental "free-threaded" Python (python3.13t). It can't load every package."""
    import sysconfig
    return bool(sysconfig.get_config_var("Py_GIL_DISABLED"))


def regular_python():
    """The standard Python installed next to a free-threaded one, or None."""
    folder = os.path.dirname(sys.executable)
    check = "import sysconfig, sys; sys.exit(1 if sysconfig.get_config_var('Py_GIL_DISABLED') else 0)"
    for name in ("python.exe", "python3.exe", "python3", "python"):
        path = os.path.join(folder, name)
        if not os.path.isfile(path) or os.path.normcase(path) == os.path.normcase(sys.executable):
            continue
        try:
            if subprocess.run([path, "-c", check], timeout=20).returncode == 0:
                return path
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def packages_load():
    """Try the packages in a separate process, so a crash there can't take this window down silently."""
    try:
        return subprocess.run([sys.executable, "-c", "import cryptography.fernet"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def already_running(port):
    """True if an AgentBridge server is already answering on this port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/auth/status", timeout=2) as r:
            return "workspace_name" in json.load(r)
    except Exception:
        return False


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def open_when_ready(url, port):
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
            break
        except OSError:
            time.sleep(0.1)
    try:
        webbrowser.open(url)
    except Exception:
        pass


def arg_value(flag):
    if flag in sys.argv:
        i = sys.argv.index(flag)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


def main():
    if sys.version_info < (3, 9):
        say(f"AgentBridge needs Python 3.9 or newer. You have {sys.version.split()[0]}.")
        say("Get a newer one from https://www.python.org/downloads/")
        return 1
    if free_threaded():
        other = regular_python()
        if other:  # same folder, same packages, but the build they were made for
            try:
                return subprocess.call([other, os.path.abspath(__file__)] + sys.argv[1:])
            except KeyboardInterrupt:
                return 0
    sys.path.insert(0, os.path.join(ROOT, "agentbridge"))
    import supabase_client  # small, standard library only
    supabase_client.load_env_file()  # settings from .env (for example the Supabase keys)
    open_browser = "--no-browser" not in sys.argv
    wanted = arg_value("--port") or os.environ.get("PORT")
    try:
        first = int(wanted) if wanted else 8787
    except ValueError:
        say(f"--port needs a number, not {wanted!r}")
        return 1

    if already_running(first):
        url = f"http://localhost:{first}"
        say(f"AgentBridge is already running at {url}")
        if open_browser:
            say("Opening it in your browser.")
            webbrowser.open(url)
        return 0

    install_packages()
    if free_threaded() and "cryptography" not in missing_packages() and not packages_load():
        say("This is an experimental (free-threaded) Python and it can't load AgentBridge's packages.")
        say("Install the standard Python from https://www.python.org/downloads/ and start again.")
        return 1

    port = next((p for p in ([first] if wanted else range(first, first + 20)) if port_free(p)), None)
    if port is None:
        say(f"Port {first} is being used by another program. Try:  python start.py --port 9000")
        return 1
    url = f"http://localhost:{port}"
    os.environ["PORT"] = str(port)
    os.environ.setdefault("PUBLIC_URL", url)

    try:
        import server
    except supabase_client.SupabaseError as e:
        say("")
        say("AgentBridge couldn't use the Supabase database:")
        say("  " + str(e))
        say("  To set it up step by step, run:  python connect_supabase.py")
        say("  To go back to saving on this computer, remove the SUPABASE lines from the .env file.")
        return 1
    from http.server import ThreadingHTTPServer

    srv = ThreadingHTTPServer((server.HOST, port), server.Handler)
    new = not server.store.has_members()
    say("")
    say("  AgentBridge is running")
    say("  ----------------------")
    say(f"  Open:   {url}")
    say("  First:  create your account on the page that opens" if new else "  Sign in with the email and password you created")
    say("  Data:   saved in your Supabase database" if server.store.backend == "supabase"
        else "  Data:   saved in the agentbridge/data folder on this computer")
    say("  Stop:   press Ctrl+C in this window, or just close it")
    say("")
    if open_browser:
        threading.Thread(target=open_when_ready, args=(url, port), daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        say("\nStopped. Your data is saved. Run this again any time.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
