"""The alert flows end to end, in memory: subscribe, confirm, digest, unsubscribe."""

from __future__ import annotations

import datetime as dt
from typing import Any

from cooprad.alerts import Filters, Links
from cooprad.mailer import FakeMailer
from cooprad.service import MAX_SUBSCRIPTIONS_PER_EMAIL, confirm, send_digests, subscribe, unsubscribe
from cooprad.store import MemoryStore, from_entity, to_entity

LINKS = Links(site="https://radar.example", api="https://api.example/api")
T0 = dt.datetime(2026, 12, 6, 15, 0, tzinfo=dt.UTC)
BODY = {"email": "Student@Uni.ca", "filters": {"term": "Summer 2027"}, "consent": True}


def token_from(mailer: FakeMailer) -> str:
    text = mailer.sent[-1][2]
    return text.split("confirm?token=")[1].split()[0]


def test_subscribe_confirm_digest_unsubscribe() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    assert subscribe(store, mailer, BODY, LINKS, T0).status == 202
    assert [m[0] for m in mailer.sent] == ["student@uni.ca"]
    token = token_from(mailer)
    assert store.get(token) is not None and store.get(token).status == "pending"  # type: ignore[union-attr]

    seen: list[tuple[Filters, dt.date]] = []

    def fetch(f: Filters, since: dt.date) -> list[dict[str, Any]]:
        seen.append((f, since))
        return [{"id": "p1", "title": "Data Co-op", "employer": "Acme", "term": "Summer 2027", "duration_months": "4"}]

    assert send_digests(store, mailer, fetch, LINKS, T0) == 0  # nothing before confirmation
    assert confirm(store, token, T0 + dt.timedelta(minutes=5))
    day2 = T0 + dt.timedelta(days=1)
    assert send_digests(store, mailer, fetch, LINKS, day2) == 1
    assert seen[-1] == (Filters(term="Summer 2027"), T0.date())  # since the day they confirmed
    assert "1 new posting" in mailer.sent[-1][1]
    assert store.get(token).last_sent_at == day2  # type: ignore[union-attr]

    assert unsubscribe(store, token) and store.get(token) is None  # deleted, not flagged
    assert not unsubscribe(store, token)
    assert send_digests(store, mailer, fetch, LINKS, day2 + dt.timedelta(days=1)) == 0


def test_no_email_without_consent_or_with_bad_input() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    assert subscribe(store, mailer, BODY | {"consent": False}, LINKS, T0).status == 400
    assert subscribe(store, mailer, BODY | {"email": "nope"}, LINKS, T0).status == 400
    assert subscribe(store, mailer, BODY | {"filters": {"province": "XX"}}, LINKS, T0).status == 400
    assert subscribe(store, mailer, "not json", LINKS, T0).status == 400
    assert mailer.sent == [] and store.rows == {}


def test_honeypot_looks_accepted_but_does_nothing() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    assert subscribe(store, mailer, BODY | {"website": "spam.example"}, LINKS, T0).status == 202
    assert mailer.sent == [] and store.rows == {}


def test_repeat_requests_resend_at_most_hourly_and_never_reveal_status() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    subscribe(store, mailer, BODY, LINKS, T0)
    assert (
        subscribe(store, mailer, BODY, LINKS, T0 + dt.timedelta(minutes=10)).message == "Check your inbox to confirm."
    )
    assert len(mailer.sent) == 1  # no second email within the hour
    subscribe(store, mailer, BODY, LINKS, T0 + dt.timedelta(hours=2))
    assert len(mailer.sent) == 2 and len(store.rows) == 1  # resent, same subscription
    confirm(store, token_from(mailer), T0 + dt.timedelta(hours=2))
    out = subscribe(store, mailer, BODY, LINKS, T0 + dt.timedelta(hours=3))
    assert out.status == 202 and len(mailer.sent) == 2  # already active: same reply, no email


def test_expired_pending_requests_cannot_be_confirmed() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    subscribe(store, mailer, BODY, LINKS, T0)
    token = token_from(mailer)
    assert not confirm(store, token, T0 + dt.timedelta(days=8))
    assert store.get(token) is None
    assert not confirm(store, "", T0) and not confirm(store, "unknown", T0)


def test_an_address_can_hold_only_a_few_alerts() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    for i in range(MAX_SUBSCRIPTIONS_PER_EMAIL):
        assert subscribe(store, mailer, BODY | {"filters": {"months": i + 1}}, LINKS, T0).status == 202
    assert subscribe(store, mailer, BODY | {"filters": {"months": 12}}, LINKS, T0).status == 400


def test_table_entities_round_trip() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    subscribe(store, mailer, BODY, LINKS, T0)
    sub = store.all()[0]
    assert from_entity(to_entity(sub)) == sub
