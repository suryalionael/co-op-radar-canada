"""The alert flows: subscribe, confirm, unsubscribe and the daily digest.

Each takes its storage, mailer and clock as arguments, so tests run them end to end in memory.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from cooprad.alerts import (
    PENDING_TTL,
    RESEND_AFTER,
    Filters,
    InvalidRequest,
    Links,
    confirmation_email,
    digest_email,
    new_token,
    normalize_email,
    normalize_filters,
)
from cooprad.mailer import Mailer
from cooprad.store import Subscriber, SubscriberStore

MAX_SUBSCRIPTIONS_PER_EMAIL = 5

# Postings first seen after `since` that match `filters`, newest first.
FetchNew = Callable[[Filters, dt.date], list[dict[str, Any]]]


@dataclass(frozen=True)
class Outcome:
    status: int  # HTTP status for the trigger to return
    message: str  # safe to show the visitor


def subscribe(store: SubscriberStore, mailer: Mailer, body: Any, links: Links, now: dt.datetime) -> Outcome:
    """Store a pending subscription and send its confirmation email. Never reveals whether an
    address is already subscribed: the reply is the same either way."""
    if not isinstance(body, dict):
        return Outcome(400, "Send a JSON object.")
    if body.get("website"):  # honeypot: a field people never see, bots fill in
        return Outcome(202, "Check your inbox to confirm.")
    if body.get("consent") is not True:
        return Outcome(400, "Tick the box to agree to receive these emails.")
    try:
        email = normalize_email(body.get("email"))
        filters = normalize_filters(body.get("filters"))
    except InvalidRequest as err:
        return Outcome(400, str(err))

    existing = store.by_email(email)
    for sub in existing:  # drop pending requests nobody confirmed in time
        if sub.status == "pending" and now - sub.created_at > PENDING_TTL:
            store.delete(sub.token)
    existing = store.by_email(email)
    same = next((s for s in existing if s.filters == filters), None)
    if same and same.status == "active":
        return Outcome(202, "Check your inbox to confirm.")
    if same:  # pending: resend at most once an hour
        if same.confirm_sent_at and now - same.confirm_sent_at < RESEND_AFTER:
            return Outcome(202, "Check your inbox to confirm.")
        sub = same.with_(confirm_sent_at=now)
    else:
        if len(existing) >= MAX_SUBSCRIPTIONS_PER_EMAIL:
            return Outcome(400, f"An address can have at most {MAX_SUBSCRIPTIONS_PER_EMAIL} alerts.")
        sub = Subscriber(
            token=new_token(), email=email, filters=filters, status="pending", created_at=now, confirm_sent_at=now
        )
    store.put(sub)
    mailer.send(email, *confirmation_email(filters, links, sub.token))
    return Outcome(202, "Check your inbox to confirm.")


def confirm(store: SubscriberStore, token: str, now: dt.datetime) -> bool:
    sub = store.get(token) if token else None
    if sub is None:
        return False
    if sub.status == "pending":
        if now - sub.created_at > PENDING_TTL:
            store.delete(token)
            return False
        # Start the digest clock now, so the first email holds only postings that are new from here on.
        store.put(sub.with_(status="active", confirmed_at=now, last_sent_at=now))
    return True


def unsubscribe(store: SubscriberStore, token: str) -> bool:
    if not token or store.get(token) is None:
        return False
    store.delete(token)
    return True


def send_digests(store: SubscriberStore, mailer: Mailer, fetch_new: FetchNew, links: Links, now: dt.datetime) -> int:
    """Email each active subscriber the postings first seen since their last email. Returns emails sent.

    `first_seen` is a date, so "since" is the day of the last email: a posting first seen on the day
    of the last email was already in it (the digest runs after the daily data lands).
    """
    sent = 0
    for sub in store.all():
        if sub.status != "active":
            continue
        since = (sub.last_sent_at or sub.confirmed_at or sub.created_at).date()
        postings = fetch_new(sub.filters, since)
        if not postings:
            continue
        mailer.send(sub.email, *digest_email(postings, sub.filters, links, sub.token))
        store.put(sub.with_(last_sent_at=now))
        sent += 1
    return sent
