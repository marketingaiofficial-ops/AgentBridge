"""Google Calendar and Google Drive (OAuth2, same Google OAuth client as Gmail works)."""
import urllib.parse
from datetime import datetime, timedelta, timezone

from .base import Toolkit, ToolError, http, s, i

_GOOGLE = {"type": "oauth2",
           "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
           "token_url": "https://oauth2.googleapis.com/token",
           "extra_params": {"access_type": "offline", "prompt": "consent"}}


def _h(creds):
    return {"Authorization": f"Bearer {creds['access_token']}"}


# ---------------- Google Calendar ----------------
googlecalendar = Toolkit(
    "googlecalendar", "Google Calendar", "See upcoming events and schedule new ones.", "#1a73e8",
    dict(_GOOGLE, scopes=["https://www.googleapis.com/auth/calendar.events"],
         setup_help="Google Cloud Console → APIs & Services: enable the Google Calendar API, then create an "
                    "OAuth client (Web) and add the redirect URI below. You can reuse Gmail's client."),
    "https://developers.google.com/calendar/api")

CAL = "https://www.googleapis.com/calendar/v3/calendars"


@googlecalendar.tool("GOOGLECALENDAR_LIST_EVENTS", "List upcoming events on the primary calendar.",
                     {"days": i("Look ahead this many days (1-60)", default=7), "query": s("Optional text filter")})
def cal_list(args, creds):
    now = datetime.now(timezone.utc)
    days = max(1, min(int(args.get("days") or 7), 60))
    d = http("GET", f"{CAL}/primary/events", _h(creds), {
        "timeMin": now.isoformat(), "timeMax": (now + timedelta(days=days)).isoformat(),
        "singleEvents": "true", "orderBy": "startTime", "maxResults": 50, "q": args.get("query") or None})
    return [{"id": e["id"], "title": e.get("summary"), "start": e["start"].get("dateTime", e["start"].get("date")),
             "end": e["end"].get("dateTime", e["end"].get("date")), "location": e.get("location"),
             "link": e.get("htmlLink")} for e in d.get("items", [])]


@googlecalendar.tool("GOOGLECALENDAR_CREATE_EVENT", "Create an event on the primary calendar.",
                     {"title": s("Event title"), "start": s("Start, ISO 8601 with offset, e.g. 2026-12-08T15:00:00+05:30"),
                      "end": s("End, ISO 8601 with offset"), "description": s("Details"),
                      "attendees": s("Emails, comma separated (optional; they get an invite)")},
                     ["title", "start", "end"])
def cal_create(args, creds):
    body = {"summary": args["title"], "description": args.get("description", ""),
            "start": {"dateTime": args["start"]}, "end": {"dateTime": args["end"]}}
    if args.get("attendees"):
        body["attendees"] = [{"email": a.strip()} for a in args["attendees"].split(",") if a.strip()]
    e = http("POST", f"{CAL}/primary/events", _h(creds), {"sendUpdates": "all"}, body=body)
    return {"id": e["id"], "link": e.get("htmlLink")}


@googlecalendar.tool("GOOGLECALENDAR_DELETE_EVENT", "Delete an event.", {"event_id": s("Event id")}, ["event_id"])
def cal_delete(args, creds):
    http("DELETE", f"{CAL}/primary/events/{urllib.parse.quote(args['event_id'], safe='')}", _h(creds))
    return {"deleted": args["event_id"]}


# ---------------- Google Drive ----------------
googledrive = Toolkit(
    "googledrive", "Google Drive", "Search Drive and read Google Docs, Sheets and text files.", "#0f9d58",
    dict(_GOOGLE, scopes=["https://www.googleapis.com/auth/drive.readonly"],
         setup_help="Google Cloud Console → APIs & Services: enable the Google Drive API, then create an "
                    "OAuth client (Web) and add the redirect URI below. You can reuse Gmail's client."),
    "https://developers.google.com/drive/api")

DRIVE = "https://www.googleapis.com/drive/v3/files"
EXPORT = {"application/vnd.google-apps.document": "text/plain",
          "application/vnd.google-apps.spreadsheet": "text/csv",
          "application/vnd.google-apps.presentation": "text/plain"}


@googledrive.tool("GOOGLEDRIVE_SEARCH_FILES", "Search files by name or content.",
                  {"query": s("Text to look for"), "limit": i("1-50", default=20)}, ["query"])
def drive_search(args, creds):
    q = args["query"].replace("\\", "\\\\").replace("'", "\\'")
    d = http("GET", DRIVE, _h(creds), {"q": f"fullText contains '{q}' and trashed = false",
                                       "pageSize": max(1, min(int(args.get("limit") or 20), 50)),
                                       "fields": "files(id,name,mimeType,modifiedTime,webViewLink)"})
    return d.get("files", [])


@googledrive.tool("GOOGLEDRIVE_LIST_RECENT", "Recently modified files.", {"limit": i("1-50", default=20)})
def drive_recent(args, creds):
    d = http("GET", DRIVE, _h(creds), {"q": "trashed = false", "orderBy": "modifiedTime desc",
                                       "pageSize": max(1, min(int(args.get("limit") or 20), 50)),
                                       "fields": "files(id,name,mimeType,modifiedTime,webViewLink)"})
    return d.get("files", [])


@googledrive.tool("GOOGLEDRIVE_READ_FILE", "Read the text of a Google Doc, Sheet (as CSV), Slides or text file.",
                  {"file_id": s("File id"), "max_chars": i("Max characters", default=20000)}, ["file_id"])
def drive_read(args, creds):
    fid = urllib.parse.quote(args["file_id"], safe="")
    meta = http("GET", f"{DRIVE}/{fid}", _h(creds), {"fields": "id,name,mimeType"})
    mt = meta["mimeType"]
    if mt in EXPORT:
        text = http("GET", f"{DRIVE}/{fid}/export", _h(creds), {"mimeType": EXPORT[mt]})
    elif mt.startswith("text/") or mt in ("application/json", "text/csv"):
        text = http("GET", f"{DRIVE}/{fid}", _h(creds), {"alt": "media"})
    else:
        raise ToolError(f"Can't read {mt} files as text")
    text = text if isinstance(text, str) else str(text)
    limit = max(200, min(int(args.get("max_chars") or 20000), 100000))
    return {"name": meta["name"], "type": mt, "text": text[:limit], "truncated": len(text) > limit}
