"""Co-op Radar Canada on Azure Functions (ADR 0011): a read-only API over the warehouse, and email alerts.

Triggers stay thin; the logic lives in cooprad/ and is unit-tested in tests/cloud/.

Settings (Function App application settings, set by cloud/infra/main.bicep):
    SITE_URL            the public board, for links in emails and redirects
    API_URL             this app's public base, ending in /api, for confirm and unsubscribe links
    SQL_SERVER, SQL_DATABASE        the warehouse
    TABLES_ACCOUNT_URL  the storage account's table endpoint (subscribers)
    ACS_ENDPOINT, EMAIL_SENDER      Azure Communication Services email
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
from functools import cache
from typing import Any

import azure.functions as func

from cooprad import db
from cooprad.alerts import Filters, InvalidRequest, Links, normalize_filters
from cooprad.mailer import AcsMailer
from cooprad.pages import Action, action_page, valid_token
from cooprad.queries import COMPANIES_SQL, STATS_SQL, postings_query
from cooprad.service import confirm, purge_expired, send_digests, subscribe, unsubscribe
from cooprad.store import TableStore

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


@cache
def links() -> Links:
    return Links(site=os.environ["SITE_URL"], api=os.environ["API_URL"])


@cache
def store() -> TableStore:
    return TableStore(os.environ["TABLES_ACCOUNT_URL"])


@cache
def mailer() -> AcsMailer:
    return AcsMailer(os.environ["ACS_ENDPOINT"], os.environ["EMAIL_SENDER"])


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def as_json(body: Any, status: int = 200, max_age: int = 0) -> func.HttpResponse:
    headers = {"Cache-Control": f"public, max-age={max_age}" if max_age else "no-store"}
    return func.HttpResponse(json.dumps(body, ensure_ascii=False), status_code=status, mimetype="application/json",
                             headers=headers)  # fmt: skip


def redirect(path: str) -> func.HttpResponse:
    return func.HttpResponse(status_code=302, headers={"Location": f"{links().site.rstrip('/')}{path}"})


# --- Public API (read-only) -----------------------------------------------------------------------


@app.route(route="postings", methods=["GET"])
def api_postings(req: func.HttpRequest) -> func.HttpResponse:
    try:
        filters = normalize_filters(dict(req.params))
        limit = int(req.params.get("limit") or 50)
    except (InvalidRequest, ValueError) as err:
        return as_json({"error": str(err)}, 400)
    sql, params = postings_query(filters, limit)
    return as_json({"postings": db.query(sql, params)}, max_age=600)


@app.route(route="companies", methods=["GET"])
def api_companies(req: func.HttpRequest) -> func.HttpResponse:
    return as_json({"companies": db.query(COMPANIES_SQL)}, max_age=3600)


@app.route(route="stats", methods=["GET"])
def api_stats(req: func.HttpRequest) -> func.HttpResponse:
    return as_json({name: db.query(sql) for name, sql in STATS_SQL.items()}, max_age=3600)


# --- Alerts ---------------------------------------------------------------------------------------


@app.route(route="subscribe", methods=["POST"])
def api_subscribe(req: func.HttpRequest) -> func.HttpResponse:
    try:
        body = req.get_json()
    except ValueError:
        body = None
    outcome = subscribe(store(), mailer(), body, links(), now())
    return as_json({"message": outcome.message}, outcome.status)


def token_of(req: func.HttpRequest) -> str:
    """From the query (links, one-click unsubscribe) or the form body (the page's button)."""
    token = req.params.get("token") or ""
    if not token and req.method == "POST":
        try:
            token = (req.form or {}).get("token") or ""
        except ValueError:
            token = ""
    return token if valid_token(token) else ""


def page(action: Action, req: func.HttpRequest) -> func.HttpResponse:
    body = action_page(action, req.params.get("token", ""), links().api, links().site)
    return func.HttpResponse(body, mimetype="text/html", headers={"Cache-Control": "no-store"})


@app.route(route="confirm", methods=["GET", "POST"])
def api_confirm(req: func.HttpRequest) -> func.HttpResponse:
    if req.method == "GET":  # mail scanners open links: opening only shows the button
        return page("confirm", req)
    ok = confirm(store(), token_of(req), now())
    return redirect("/alerts/confirmed/" if ok else "/alerts/expired/")


@app.route(route="unsubscribe", methods=["GET", "POST"])
def api_unsubscribe(req: func.HttpRequest) -> func.HttpResponse:
    if req.method == "GET":
        return page("unsubscribe", req)
    unsubscribe(store(), token_of(req))  # POST from the page's button or a mail app's one-click button
    return redirect("/alerts/unsubscribed/")  # same page whether or not the token existed


def fetch_new(filters: Filters, since: dt.date) -> list[dict[str, Any]]:
    sql, params = postings_query(filters, limit=200, since=since)
    return db.query(sql, params)


@app.timer_trigger(schedule="0 5 14-23 * * *", arg_name="timer", run_on_startup=False)
def daily_digest(timer: func.TimerRequest) -> None:
    """Hourly from 14:05 to 23:05 UTC, after the daily data run (10:17 UTC) has loaded the warehouse.
    Each run sends a small batch (the sending domain's hourly limit is low); a subscriber gets at most
    one email a day."""
    purged = purge_expired(store(), now())
    sent = send_digests(store(), mailer(), fetch_new, links(), now())
    logging.info("digest run: %d emails sent, %d expired requests purged", sent, purged)
