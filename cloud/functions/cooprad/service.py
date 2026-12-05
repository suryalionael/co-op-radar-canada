"""The alert flows: subscribe, confirm, unsubscribe and the daily digest.

Each takes its storage, mailer and clock as arguments, so tests run them end to end in memory.
"""

from __future__ import annotations

import datetime as dt
import logging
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
# The Azure-managed sending domain allows very few emails an hour, and this endpoint is public:
# cap confirmation emails across everyone, so nobody can use the form to flood a stranger or the quota.
CONFIRMATIONS_PER_HOUR = 5
DIGEST_BUDGET = 8  # digests per timer run; the timer runs hourly through the afternoon

ACCEPTED = "Check your inbox to confirm."

# Postings first seen after `since` that match `filters`, newest first; each has `first_seen` (ISO date).
FetchNew = Callable[[Filters, dt.date], list[dict[str, Any]]]


@dataclass(frozen=True)
class Outcome:
    status: int  # HTTP status for the trigger to return
    message: str  # safe to show the visitor


def _confirmations_in_last_hour(store: SubscriberStore, now: dt.datetime) -> int:
    return sum(
        1 for s in store.all() if s.status == "pending" and s.confirm_sent_at and now - s.confirm_sent_at < RESEND_AFTER
    )


def subscribe(store: SubscriberStore, mailer: Mailer, body: Any, links: Links, now: dt.datetime) -> Outcome:
    """Send a confirmation email and store the pending subscription. The reply never reveals whether
    an address already has alerts: it is the same whatever the stored state."""
    if not isinstance(body, dict):
        return Outcome(400, "Send a JSON object.")
    if body.get("website"):  # honeypot: a field people never see, bots fill in
        return Outcome(202, ACCEPTED)
    if body.get("consent") is not True:
        return Outcome(400, "Tick the box to agree to receive these emails.")
    try:
        email = normalize_email(body.get("email"))
        filters = normalize_filters(body.get("filters"))
    except InvalidRequest as err:
        return Outcome(400, str(err))

    existing = [s for s in store.by_email(email) if not _expired(s, now)]
    same = next((s for s in existing if s.filters == filters), None)
    if same and same.status == "active":
        return Outcome(202, ACCEPTED)
    if same:
        if same.confirm_sent_at and now - same.confirm_sent_at < RESEND_AFTER:
            return Outcome(202, ACCEPTED)  # resend at most once an hour
        sub = same.with_(confirm_sent_at=now)
    else:
        if len(existing) >= MAX_SUBSCRIPTIONS_PER_EMAIL:
            return Outcome(202, ACCEPTED)
        sub = Subscriber(
            token=new_token(), email=email, filters=filters, status="pending", created_at=now, confirm_sent_at=now
        )
    if _confirmations_in_last_hour(store, now) >= CONFIRMATIONS_PER_HOUR:
        return Outcome(429, "Lots of sign-ups right now. Try again in an hour.")
    try:  # send first: a request whose email never went out must leave nothing behind
        mailer.send(email, *confirmation_email(filters, links, sub.token))
    except Exception:
        logging.exception("confirmation email failed")
        return Outcome(503, "We couldn't send the email just now. Try again later.")
    store.put(sub)
    return Outcome(202, ACCEPTED)


def _expired(sub: Subscriber, now: dt.datetime) -> bool:
    return sub.status == "pending" and now - sub.created_at > PENDING_TTL


def confirm(store: SubscriberStore, token: str, now: dt.datetime) -> bool:
    sub = store.get(token) if token else None
    if sub is None:
        return False
    if _expired(sub, now):
        store.delete(token)
        return False
    if sub.status == "pending":
        # The first digest starts from yesterday's postings, so a sign-up before the morning load
        # still gets that day's new postings.
        store.put(sub.with_(status="active", confirmed_at=now, sent_through=now.date() - dt.timedelta(days=1)))
    return True


def unsubscribe(store: SubscriberStore, token: str) -> bool:
    if not token or store.get(token) is None:
        return False
    store.delete(token)
    return True


def purge_expired(store: SubscriberStore, now: dt.datetime) -> int:
    """Delete pending requests nobody confirmed within PENDING_TTL. Returns how many."""
    stale = [s.token for s in store.all() if _expired(s, now)]
    for token in stale:
        store.delete(token)
    return len(stale)


def send_digests(
    store: SubscriberStore,
    mailer: Mailer,
    fetch_new: FetchNew,
    links: Links,
    now: dt.datetime,
    budget: int = DIGEST_BUDGET,
) -> int:
    """Email active subscribers the matching postings first seen after their `sent_through` day.

    At most `budget` emails per run and one per subscriber per day; the timer runs hourly, so a long
    list is worked through over the afternoon. `sent_through` moves to the newest first-seen day
    actually emailed, so a late daily load never skips a day. A failed send is logged and retried on
    a later run; it never stops the others. Returns emails sent.
    """
    sent = attempts = 0
    for sub in sorted(store.all(), key=lambda s: s.last_sent_at or dt.datetime.min.replace(tzinfo=dt.UTC)):
        if attempts >= budget:
            break
        if sub.status != "active" or (sub.last_sent_at and sub.last_sent_at.date() == now.date()):
            continue
        since = sub.sent_through or (sub.confirmed_at or sub.created_at).date() - dt.timedelta(days=1)
        postings = fetch_new(sub.filters, since)
        if not postings:
            continue
        attempts += 1
        try:
            mailer.send(
                sub.email,
                *digest_email(postings, sub.filters, links, sub.token),
                unsubscribe_url=links.unsubscribe(sub.token),
            )
        except Exception:
            logging.exception("digest email failed")
            continue
        newest = max(dt.date.fromisoformat(str(p["first_seen"])[:10]) for p in postings)
        store.put(sub.with_(last_sent_at=now, sent_through=max(newest, since)))
        sent += 1
    return sent
