"""Toolkit registry. To add an app: create a module with a Toolkit and list it here."""
from .base import Toolkit, Tool, ToolError  # noqa: F401
from .public_apps import hackernews, weather
from .github import github
from .workspace_apps import slack, notion, gmail
from .google_apps import googlecalendar, googledrive
from .team_apps import linear, jira, trello, todoist, airtable, discord, telegram, stripe
from .knowledge_apps import wikipedia, web, currency, crypto, holidays, dictionary, arxiv
from .more_apps import (utilities, openlibrary, nasa, qrcode, iplookup, worldtime,
                        hubspot, asana, sendgrid, twilio, shopify, zendesk, mailchimp)

TOOLKITS = {tk.slug: tk for tk in (
    github, slack, gmail, googlecalendar, googledrive, notion, linear, jira, asana, trello, todoist, airtable,
    discord, telegram, sendgrid, twilio, stripe, hubspot, shopify, zendesk, mailchimp,
    web, wikipedia, hackernews, weather, currency, crypto, holidays, dictionary, arxiv,
    openlibrary, nasa, worldtime, iplookup, qrcode, utilities)}
TOOLS = {t.slug: t for tk in TOOLKITS.values() for t in tk.tools}
