"""GitHub toolkit (authenticates with a personal access token)."""
from .base import Toolkit, http, s, i

github = Toolkit(
    "github", "GitHub", "Repos, issues and stars on GitHub.", "#24292f",
    {"type": "api_key", "fields": [{
        "name": "token", "label": "Personal access token",
        "help": "Create one at github.com/settings/tokens (fine-grained, with repo + issues access)."}]},
    "https://docs.github.com/rest")

API = "https://api.github.com"


def _h(creds):
    return {"Authorization": f"Bearer {creds['token']}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}


def _repo(r):
    return {k: r.get(k) for k in ("full_name", "description", "html_url", "private",
                                  "stargazers_count", "forks_count", "language", "updated_at")}


@github.tool("GITHUB_GET_AUTHENTICATED_USER", "Get the profile of the connected GitHub user.")
def gh_me(args, creds):
    u = http("GET", f"{API}/user", _h(creds))
    return {k: u.get(k) for k in ("login", "name", "bio", "public_repos", "followers", "html_url")}


@github.tool("GITHUB_LIST_MY_REPOS", "List repositories of the connected user, most recently updated first.",
             {"limit": i("Max repos (1-100)", default=20)})
def gh_repos(args, creds):
    n = max(1, min(int(args.get("limit", 20)), 100))
    return [_repo(r) for r in http("GET", f"{API}/user/repos", _h(creds), {"sort": "updated", "per_page": n})]


@github.tool("GITHUB_GET_REPO", "Get details of a repository.",
             {"owner": s("Repo owner"), "repo": s("Repo name")}, ["owner", "repo"])
def gh_repo(args, creds):
    return _repo(http("GET", f"{API}/repos/{args['owner']}/{args['repo']}", _h(creds)))


@github.tool("GITHUB_LIST_ISSUES", "List issues in a repository.",
             {"owner": s("Repo owner"), "repo": s("Repo name"),
              "state": s("open, closed or all", enum=["open", "closed", "all"], default="open")},
             ["owner", "repo"])
def gh_issues(args, creds):
    data = http("GET", f"{API}/repos/{args['owner']}/{args['repo']}/issues", _h(creds),
                {"state": args.get("state", "open"), "per_page": 30})
    return [{"number": x["number"], "title": x["title"], "state": x["state"], "user": x["user"]["login"],
             "url": x["html_url"]} for x in data if "pull_request" not in x]


@github.tool("GITHUB_CREATE_ISSUE", "Create an issue in a repository.",
             {"owner": s("Repo owner"), "repo": s("Repo name"), "title": s("Issue title"),
              "body": s("Issue body (Markdown)")}, ["owner", "repo", "title"])
def gh_create_issue(args, creds):
    x = http("POST", f"{API}/repos/{args['owner']}/{args['repo']}/issues", _h(creds),
             body={"title": args["title"], "body": args.get("body", "")})
    return {"number": x["number"], "url": x["html_url"]}


@github.tool("GITHUB_STAR_REPO", "Star a repository for the connected user.",
             {"owner": s("Repo owner"), "repo": s("Repo name")}, ["owner", "repo"])
def gh_star(args, creds):
    http("PUT", f"{API}/user/starred/{args['owner']}/{args['repo']}", dict(_h(creds), **{"Content-Length": "0"}))
    return {"starred": f"{args['owner']}/{args['repo']}"}
