"""Sending email (invites and password resets) through any SMTP server, such as Gmail,
Microsoft 365, Amazon SES, SendGrid, Mailgun or Resend.

Settings come from the host's environment first (SMTP_HOST, SMTP_PORT, SMTP_SECURITY,
SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM), else from Settings > Email in the dashboard, where the
password is stored encrypted like other secrets.
"""
import email.message
import email.utils
import os
import smtplib
import ssl

SECURITY = ("starttls", "ssl", "none")


class MailError(Exception):
    pass


def config(store):
    """The SMTP settings in use, with the password. Never send this to a browser: use public()."""
    if os.environ.get("SMTP_HOST"):
        port = int(os.environ.get("SMTP_PORT") or 587)
        return {"source": "env", "host": os.environ["SMTP_HOST"], "port": port,
                "security": os.environ.get("SMTP_SECURITY") or ("ssl" if port == 465 else "starttls"),
                "username": os.environ.get("SMTP_USERNAME", ""), "password": os.environ.get("SMTP_PASSWORD", ""),
                "from": os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USERNAME", "")}
    saved = store.get_setting("email_smtp") or {}
    if saved.get("host"):
        return dict(saved, source="settings", password=store.get_secret("smtp_password") or "")
    return {"source": "none"}


def public(cfg):
    """What the dashboard may show: no password, only whether one is set."""
    on = cfg.get("source") != "none"
    return {"configured": on, "source": cfg.get("source", "none"), "host": cfg.get("host", ""),
            "port": cfg.get("port", 587), "security": cfg.get("security", "starttls"),
            "username": cfg.get("username", ""), "from": cfg.get("from", ""), "has_password": bool(cfg.get("password"))}


def configured(store):
    return config(store)["source"] != "none"


def send(store, to, subject, text):
    """Send one plain-text email. Raises MailError with a readable reason."""
    cfg = config(store)
    if cfg["source"] == "none":
        raise MailError("Email isn't set up yet. An owner or admin can set it up in Settings > Email.")
    msg = email.message.EmailMessage()
    msg["From"] = cfg["from"] or cfg["username"]
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=(cfg["from"] or "agentbridge").split("@")[-1].strip("> "))
    msg.set_content(text)
    try:
        if cfg["security"] == "ssl":
            conn = smtplib.SMTP_SSL(cfg["host"], int(cfg["port"]), timeout=15, context=ssl.create_default_context())
        else:
            conn = smtplib.SMTP(cfg["host"], int(cfg["port"]), timeout=15)
            conn.ehlo()
            if cfg["security"] == "starttls":
                conn.starttls(context=ssl.create_default_context())
                conn.ehlo()
        with conn:
            if cfg.get("username"):
                conn.login(cfg["username"], cfg.get("password") or "")
            conn.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise MailError("The mail server refused the username or password.")
    except (smtplib.SMTPException, OSError) as e:
        raise MailError(f"The email couldn't be sent: {e}")
