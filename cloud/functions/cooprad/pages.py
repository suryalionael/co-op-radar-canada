"""The small pages behind the links in emails.

Opening a link (GET) only shows a page with a button; the button (POST) does the change. Mail
security scanners open every link in an email, and must not confirm or cancel anyone's alert.
"""

from __future__ import annotations

import html
import re
from typing import Literal

TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{20,100}$")
Action = Literal["confirm", "unsubscribe"]

COPY: dict[Action, tuple[str, str, str]] = {
    "confirm": ("Turn on your alert", "One click and you'll get an email when new postings match.", "Turn it on"),
    "unsubscribe": ("Stop these emails", "We'll delete your email address and filters.", "Unsubscribe"),
}


def valid_token(token: str) -> bool:
    return bool(TOKEN_PATTERN.match(token or ""))


def action_page(action: Action, token: str, api_url: str, site_url: str) -> str:
    """A page with one button that POSTs the token back. Unknown tokens get a plain error page."""
    title, body, button = COPY[action]
    if not valid_token(token):
        title, body = "That link doesn't look right", "Open the newest email from us and use its link."
        form = ""
    else:
        form = (
            f'<form method="post" action="{html.escape(api_url.rstrip("/"))}/{action}">'
            f'<input type="hidden" name="token" value="{html.escape(token)}">'
            f'<button type="submit">{html.escape(button)}</button></form>'
        )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
        f"<title>{html.escape(title)} · Co-op Radar</title><style>"
        "body{font:17px/1.5 system-ui,sans-serif;max-width:34rem;margin:12vh auto;padding:0 1rem;color:#14201a;"
        "background:#f6f7f2}h1{font-size:1.75rem}button{font:700 1.05rem system-ui;min-height:3rem;padding:0 1.5rem;"
        "background:#00703c;color:#fff;border:0;cursor:pointer}button:focus-visible{outline:3px solid #14201a;"
        "outline-offset:3px}a{color:#00703c}</style></head><body>"
        f"<h1>{html.escape(title)}</h1><p>{html.escape(body)}</p>{form}"
        f'<p><a href="{html.escape(site_url)}">Co-op Radar Canada</a></p></body></html>'
    )
